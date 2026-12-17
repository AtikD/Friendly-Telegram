#    Friendly Telegram (telegram userbot)
#    Copyright (C) 2018-2022 The Authors

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.

#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.

#    Modded by GeekTG Team

import asyncio
import functools
import importlib
import inspect
import io
import logging
import os
import re
import shutil
import sys
import urllib
import uuid
import zipfile
from importlib.abc import SourceLoader
from importlib.machinery import ModuleSpec
import telethon
from telethon.tl.types import Message

import requests

from .. import loader, utils, main
from ..inline import handler_doc
from ..miniapp import ui

logger = logging.getLogger(__name__)

VALID_URL = r"[-[\]_.~:/?#@!$&'()*+,;%<=>a-zA-Z0-9]+"
VALID_PIP_PACKAGES = re.compile(
    r"^\s*# requires:(?: ?)((?:{url} )*(?:{url}))\s*$".format(url=VALID_URL),
    re.MULTILINE,
)
GIT_REGEX = re.compile(
    r"^https?://github\.com((?:/[a-z0-9-]+){2})(?:/tree/([a-z0-9-]+)((?:/[a-z0-9-]+)*))?/?$",
    flags=re.IGNORECASE,
)
# Seconds to wait for the module repo / GitHub API, so startup can't hang
HTTP_TIMEOUT = 30
# One `uv pip install` at a time: modules are loaded concurrently on start
_requirements_lock = asyncio.Lock()
# Limits of a module archive: a module is code, not a data dump
MAX_ARCHIVE_FILES = 1000
MAX_ARCHIVE_SIZE = 50 * 2**20


async def http_get(url: str) -> requests.Response:
    return await utils.run_sync(requests.get, url, timeout=HTTP_TIMEOUT)


async def gather_logged(*coros) -> list:
    """`asyncio.gather`, where one failure doesn't stop the others and
    doesn't propagate (e.g. from `client_ready` on start): it's logged"""
    results = await asyncio.gather(*coros, return_exceptions=True)
    for result in results:
        if isinstance(result, Exception):
            logger.error("Module loading failed", exc_info=result)

    return results


async def install_requirements(requirements: list) -> bool:
    """Install module requirements (`# requires:`) into the environment of
    the running interpreter. uv venvs don't contain pip, so uv is required.

    Only the requirements themselves may be upgraded (`--upgrade-package`):
    plain `--upgrade` also upgrades already installed dependencies of the
    userbot. URL requirements can't be passed to `--upgrade-package`"""
    uv = utils.get_uv()
    if uv is None:
        logger.error("uv is not installed, so module requirements can't be installed")
        return False

    upgrade = [arg for req in requirements if "://" not in req for arg in ("--upgrade-package", req)]

    async with _requirements_lock:
        try:
            proc = await asyncio.create_subprocess_exec(
                *uv, "pip", "install", "--python", sys.executable, "-q", *upgrade, *requirements
            )
            rc = await proc.wait()
        except OSError:
            logger.exception("Can't run uv")
            return False

    if rc != 0:
        logger.error(f"`uv pip install` failed with code {rc}")

    return rc == 0


class StringLoader(
    SourceLoader
):  # pylint: disable=W0223 # False positive, implemented in SourceLoader
    """Load a python module/file from a string"""

    def __init__(self, data, origin):
        self.data = data.encode("utf-8") if isinstance(data, str) else data
        self.origin = origin

    def get_code(self, fullname):
        source = self.get_source(fullname)
        if source is None:
            return None
        return compile(source, self.origin, "exec", dont_inherit=True)

    def get_filename(self, fullname):
        return self.origin

    def get_data(self, filename):  # pylint: disable=W0221,W0613
        # W0613 is not fixable, we are overriding
        # W0221 is a false positive assuming docs are correct
        return self.data


class ArchiveError(Exception):
    """A module archive that can't be loaded, the text is for the owner"""


def is_zip(data: bytes) -> bool:
    return data[:4] == b"PK\x03\x04"


def extract_package(data: bytes, dest: str) -> None:
    """Unpack a module archive (zip) into `dest`, which becomes the package.

    The archive holds the package itself: `__init__.py` at the top, or one
    folder with `__init__.py` (a zipped folder, a GitHub "Download ZIP")"""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ArchiveError("Broken zip archive") from e

    with archive:
        files = {}
        for info in archive.infolist():
            if info.is_dir():
                continue

            parts = info.filename.replace("\\", "/").split("/")
            # No absolute paths, drives or `..`: nothing may land outside `dest`
            if info.filename.startswith(("/", "\\")) or ":" in parts[0] or any(p in ("", ".", "..") for p in parts):
                raise ArchiveError(f"Unsafe path in the archive: {info.filename}")

            if "__pycache__" not in parts:
                files["/".join(parts)] = info

        if len(files) > MAX_ARCHIVE_FILES:
            raise ArchiveError(f"Too many files in the archive (over {MAX_ARCHIVE_FILES})")

        if sum(info.file_size for info in files.values()) > MAX_ARCHIVE_SIZE:
            raise ArchiveError(f"The archive unpacks to over {MAX_ARCHIVE_SIZE // 2**20} MB")

        root = ""
        if "__init__.py" not in files:
            tops = {name.split("/")[0] for name in files}
            if len(tops) != 1 or f"{next(iter(tops))}/__init__.py" not in files:
                raise ArchiveError("No __init__.py in the archive: a module archive holds one package")

            root = next(iter(tops)) + "/"

        for name, info in files.items():
            if not name.startswith(root):
                continue

            path = os.path.join(dest, *name[len(root):].split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            # Sizes were checked from the header, reading stops there too
            with archive.open(info) as src, open(path, "wb") as out:
                shutil.copyfileobj(src, out)


def unescape_percent(text):
    i = 0
    ln = len(text)
    is_handling_percent = False
    out = ""

    while i < ln:
        char = text[i]

        if char == "%" and not is_handling_percent:
            is_handling_percent = True
            i += 1
            continue

        if char == "d" and is_handling_percent:
            out += "."
            is_handling_percent = False
            i += 1
            continue

        out += char
        is_handling_percent = False
        i += 1

    return out


def get_git_api(url):
    m = GIT_REGEX.search(url)

    if m is None:
        return None

    branch = m.group(2)
    path_ = m.group(3)
    api_url = f"https://api.github.com/repos{m.group(1)}/contents"

    if path_ is not None and len(path_) > 0:
        api_url += path_

    if branch:
        api_url += f"?ref={branch}"

    return api_url


@loader.tds
class LoaderMod(loader.Module):
    """Loads modules"""

    strings = {
        "name": "Loader",
        "repo_config_doc": "Fully qualified URL to a module repo",
        "avail_header": "<b>📥 Available official modules from repo</b>",
        "select_preset": "<b>⚠️ Please select a preset</b>",
        "no_preset": "<b>🚫 Preset not found</b>",
        "preset_loaded": "<b>✅ Preset loaded</b>",
        "no_module": "<b>🚫 Module not available in repo.</b>",
        "no_file": "<b>🚫 File not found</b>",
        "no_init": "<b>🚫 This folder is not a module: it has no __init__.py</b>",
        "bad_archive": "Can't unpack the module archive, see the logs",
        "provide_module": "<b>⚠️ Provide a module to load</b>",
        "bad_unicode": "<b>🚫 Invalid Unicode formatting in module</b>",
        "load_failed": "<b>🚫 Loading failed. See logs for details</b>",
        "loaded": "<b>📥 Module </b><code>{}</code>{}<b> loaded.</b>{}",
        "no_class": "<b>What class needs to be unloaded?</b>",
        "unloaded": "<b>📤 Module unloaded.</b>",
        "not_unloaded": "<b>🚫 Module not unloaded.</b>",
        "requirements_failed": "<b>🚫 Requirements installation failed</b>",
        "requirements_installing": "<b>🔄 Installing requirements...</b>",
        "requirements_restart": "<b>🔄 Requirements installed, but a restart is required</b>",
        "all_modules_deleted": "<b>✅ All modules deleted</b>",
        "no_modules": "<b>⚠️ You have no custom modules!</b>",
        "searching": "<b>🔍 Searching...</b>",
        "file": "<b>📥 File of module {}:<b>",
        "module_link": '📥 <a href="{}">Link</a> for module {}: \n<code>{}</code>',
        "not_found_info": "🚫 Request to find module with name {} failed due to:",
        "not_found_c_info": "🚫 Request to find module with command {} failed due to:",
        "not_found": "<b>🚫 Module was not found</b>",
        "file_core": "<b>File of core module {}:</b>",
        "loading": "<b>🔄 Loading...</b>",
        "url_invalid": "<b>🚫 URL invalid</b>",
        "args_incorrect": "<b>🚫 Args incorrect</b>",
        "repo_loaded": "<b>✅ Repository loaded</b>",
        "repo_not_loaded": "<b>🚫 Repository not loaded</b>",
        "repo_unloaded": "<b>🔄 Repository unloaded, but restart is required to unload repository modules</b>",
        "repo_not_unloaded": "<b>🚫 Repository not unloaded</b>",
        "single_cmd": "\n📍 <code>{}{}</code> 👉🏻 ",
        "undoc_cmd": "👁‍🗨 No docs",
        "ihandler": "\n🎹 <i>Inline</i>: <code>{}</code> 👉🏻 ",
        "undoc_ihandler": "👁‍🗨 No docs",
        "chandler": "\n🖱 <i>Callback</i>: <code>{}</code> 👉🏻 ",
        "undoc_chandler": "👁‍🗨 No docs",
        "inline_init_failed": (
            "🚫 <b>This module requires GeekTG inline feature and initialization of InlineManager failed</b>\n"
            "<i>Please, remove one of your old bots from @BotFather and restart userbot to load this module</i>"
        ),
        "version_incompatible": "🚫 <b>This module requires GeekTG {}+\nPlease, update with </b><code>.update</code>",
        "ffmpeg_required": "🚫 <b>This module requires FFMPEG, which is not installed</b>",
        "developer": "\n🧑‍💻 <b>Developer: </b><code>{}</code>",
        "p_presets": "Preset",
        "p_presets_note": "A set of modules from the repository loaded on start, like .dlpreset. Your own modules are kept separately",
        "p_preset": "Current",
        "p_preset_use": "Switch to {}",
        "p_preset_confirm": "Switch to the preset {}? Your list of installed and unloaded modules is reset, restart the userbot after it",
        "p_preset_missing": "Preset {} not found in the repository",
        "p_restart": "Saved, restart the userbot on the Status tab",
        "p_repos": "Repositories",
        "p_repos_note": "GitHub folders with modules, all of them are loaded, like .dlrepo",
        "p_repo_new": "Repository link",
        "p_repo_confirm": "Load every module from this repository? Modules run code on your account",
        "p_repo_bad": "This is not a link to a GitHub repository or folder",
        "p_repo_failed": "Can't load the repository, see the logs",
        "p_repo_loaded": "Repository loaded",
        "p_repo_removed": "Removed, its modules are unloaded after a restart",
        "p_installed": "Installed modules",
        "p_clear": "Delete all installed modules",
        "p_clear_confirm": "Delete all installed modules and switch the preset off? Restart the userbot after it",
        "p_clear_note": "Like .clearmodules. Modules are installed and unloaded on the Modules tab",
        "p_add": "Add",
        "p_remove": "Remove",
    }

    strings_ru = {
        "repo_config_doc": "Полная ссылка на репозиторий модулей",
        "avail_header": "<b>📥 Официальные модули из репозитория</b>",
        "select_preset": "<b>⚠️ Выберите пресет</b>",
        "no_preset": "<b>🚫 Пресет не найден</b>",
        "preset_loaded": "<b>✅ Пресет загружен</b>",
        "no_module": "<b>🚫 Такого модуля нет в репозитории</b>",
        "no_file": "<b>🚫 Файл не найден</b>",
        "no_init": "<b>🚫 Эта папка не модуль: в ней нет __init__.py</b>",
        "bad_archive": "Не удалось распаковать архив модуля, смотрите логи",
        "provide_module": "<b>⚠️ Укажите модуль для загрузки</b>",
        "bad_unicode": "<b>🚫 Файл модуля не в кодировке UTF-8</b>",
        "load_failed": "<b>🚫 Не удалось загрузить модуль, подробности в логах</b>",
        "loaded": "<b>📥 Модуль </b><code>{}</code>{}<b> загружен.</b>{}",
        "no_class": "<b>Какой модуль выгрузить?</b>",
        "unloaded": "<b>📤 Модуль выгружен.</b>",
        "not_unloaded": "<b>🚫 Модуль не выгружен.</b>",
        "requirements_failed": "<b>🚫 Не удалось установить зависимости</b>",
        "requirements_installing": "<b>🔄 Устанавливаю зависимости...</b>",
        "requirements_restart": "<b>🔄 Зависимости установлены, нужен перезапуск</b>",
        "all_modules_deleted": "<b>✅ Все модули удалены</b>",
        "no_modules": "<b>⚠️ У вас нет сторонних модулей!</b>",
        "searching": "<b>🔍 Ищу...</b>",
        "file": "<b>📥 Файл модуля {}:<b>",
        "module_link": '📥 <a href="{}">Ссылка</a> на модуль {}: \n<code>{}</code>',
        "not_found_info": "🚫 Не удалось найти модуль с именем {}:",
        "not_found_c_info": "🚫 Не удалось найти модуль с командой {}:",
        "not_found": "<b>🚫 Модуль не найден</b>",
        "file_core": "<b>Файл встроенного модуля {}:</b>",
        "loading": "<b>🔄 Загружаю...</b>",
        "url_invalid": "<b>🚫 Неверная ссылка</b>",
        "args_incorrect": "<b>🚫 Неверные аргументы</b>",
        "repo_loaded": "<b>✅ Репозиторий загружен</b>",
        "repo_not_loaded": "<b>🚫 Репозиторий не загружен</b>",
        "repo_unloaded": "<b>🔄 Репозиторий убран, его модули выгрузятся после перезапуска</b>",
        "repo_not_unloaded": "<b>🚫 Репозиторий не убран</b>",
        "undoc_cmd": "👁‍🗨 Нет описания",
        "ihandler": "\n🎹 <i>Инлайн</i>: <code>{}</code> 👉🏻 ",
        "undoc_ihandler": "👁‍🗨 Нет описания",
        "chandler": "\n🖱 <i>Кнопка</i>: <code>{}</code> 👉🏻 ",
        "undoc_chandler": "👁‍🗨 Нет описания",
        "inline_init_failed": (
            "🚫 <b>Модулю нужен инлайн-бот GeekTG, а запустить его не удалось</b>\n"
            "<i>Удалите одного из старых ботов в @BotFather и перезапустите юзербот</i>"
        ),
        "version_incompatible": "🚫 <b>Модулю нужен GeekTG {}+\nОбновитесь командой </b><code>.update</code>",
        "ffmpeg_required": "🚫 <b>Модулю нужен FFMPEG, а он не установлен</b>",
        "developer": "\n🧑‍💻 <b>Разработчик: </b><code>{}</code>",
        "p_presets": "Пресет",
        "p_presets_note": "Набор модулей из репозитория, который загружается при запуске, как в .dlpreset. Ваши модули хранятся отдельно",
        "p_preset": "Сейчас",
        "p_preset_use": "Переключить на {}",
        "p_preset_confirm": "Переключить на пресет {}? Список установленных и выгруженных модулей сбросится, затем перезапустите юзербот",
        "p_preset_missing": "Пресет {} не найден в репозитории",
        "p_restart": "Сохранено, перезапустите юзербот на вкладке «Статус»",
        "p_repos": "Репозитории",
        "p_repos_note": "Папки GitHub с модулями, загружаются все модули, как в .dlrepo",
        "p_repo_new": "Ссылка на репозиторий",
        "p_repo_confirm": "Загрузить все модули из этого репозитория? Модули выполняют код на вашем аккаунте",
        "p_repo_bad": "Это не ссылка на репозиторий или папку GitHub",
        "p_repo_failed": "Не удалось загрузить репозиторий, смотрите логи",
        "p_repo_loaded": "Репозиторий загружен",
        "p_repo_removed": "Убрано, его модули выгрузятся после перезапуска",
        "p_installed": "Установлено модулей",
        "p_clear": "Удалить все установленные модули",
        "p_clear_confirm": "Удалить все установленные модули и отключить пресет? Затем перезапустите юзербот",
        "p_clear_note": "Как .clearmodules. Устанавливать и выгружать модули можно на вкладке «Модули»",
        "p_add": "Добавить",
        "p_remove": "Убрать",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "📦"

    def miniapp_page(self) -> list:
        """Preset, repositories and removing all modules"""
        s = self.strings
        chosen = self._db.get(__name__, "chosen_preset", None)
        current = "minimal" if chosen in (None, "none") else chosen  # see get_repo_list
        repos = sorted(self._db.get(__name__, "loaded_repositories", []))
        installed = self._db.get(__name__, "loaded_modules", [])

        return [
            ui.section(
                ui.row(s("p_preset"), current),
                *[
                    ui.button(f"preset:{preset}", s("p_preset_use").format(preset),
                              functools.partial(self._p_preset, preset), confirm=s("p_preset_confirm").format(preset))
                    for preset in ("minimal", "full")
                    if preset != current
                ],
                title=s("p_presets"),
                note=s("p_presets_note"),
            ),
            ui.section(
                *[
                    ui.item(f"repo:{url}", url, action=s("p_remove"), on_action=functools.partial(self._p_repo_remove, url))
                    for url in repos
                ],
                ui.input("repo_add", s("p_repo_new"), "", self._p_repo_add, placeholder="https://github.com/user/repo",
                         submit=s("p_add"), confirm=s("p_repo_confirm")),
                title=s("p_repos"),
                note=s("p_repos_note"),
            ),
            ui.section(
                ui.row(s("p_installed"), len(installed)),
                ui.button("clear", s("p_clear"), self._p_clear, style="danger", confirm=s("p_clear_confirm")),
                note=s("p_clear_note"),
            ),
        ]

    async def _p_preset(self, preset: str) -> str:
        try:
            found = await self._set_preset(preset)
        except requests.exceptions.RequestException:
            found = False

        if not found:
            raise ui.UIError(self.strings("p_preset_missing").format(preset))

        # Same as .dlpreset, but the restart is left to the Status tab
        return self.strings("p_restart")

    async def _p_repo_add(self, value: str) -> str:
        url = value.strip()
        git_api = get_git_api(url)
        if git_api is None:
            raise ui.UIError(self.strings("p_repo_bad"))

        if not await self._add_repo(url, git_api):
            raise ui.UIError(self.strings("p_repo_failed"))

        return self.strings("p_repo_loaded")

    def _p_repo_remove(self, url: str) -> str:
        self._remove_repo(url)
        return self.strings("p_repo_removed")

    def _p_clear(self) -> str:
        self._clear_modules()
        return self.strings("p_restart")

    # ------------------------------------- shared by commands and the page

    async def _set_preset(self, preset: str) -> bool:
        """Choose preset and reset the module lists. `False` if the repo has
        no such preset, other network errors are raised"""
        try:
            await self.get_repo_list(preset)
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return False

            raise

        self._db.set(__name__, "chosen_preset", preset)
        self._db.set(__name__, "loaded_modules", [])
        self._db.set(__name__, "unloaded_modules", [])
        return True

    def _clear_modules(self) -> None:
        self._db.set(__name__, "loaded_modules", [])
        self._db.set(__name__, "unloaded_modules", [])
        self._db.set(__name__, "chosen_preset", "none")

    async def _add_repo(self, url: str, git_api: str) -> bool:
        """Load every module of the repo and remember it"""
        if not await self.load_repo(git_api):
            return False

        repos = set(self._db.get(__name__, "loaded_repositories", []))
        self._db.set(__name__, "loaded_repositories", list(repos | {url}))
        return True

    def _remove_repo(self, url: str) -> bool:
        """Forget the repo. `False` if it wasn't loaded"""
        repos = set(self._db.get(__name__, "loaded_repositories", []))
        if url not in repos:
            return False

        self._db.set(__name__, "loaded_repositories", list(repos - {url}))
        return True

    def __init__(self):
        super().__init__()
        self.config = loader.ModuleConfig(
            "MODULES_REPO",
            "https://raw.githubusercontent.com/GeekTG/FTG-Modules/main/",
            lambda m: self.strings("repo_config_doc", m),
        )

    @loader.owner
    async def dlmodcmd(self, message: Message) -> None:
        """Downloads and installs a module from the official module repo"""
        if args := utils.get_args(message):
            await self.install(args[0], await self._show_loading(message))
        else:
            text = utils.escape_html("\n".join(await self.get_repo_list("full")))
            await utils.answer(
                message,
                (
                    "<b>"
                    + self.strings("avail_header", message)
                    + "</b>\n"
                    + "\n".join(f"<code>{i}</code>" for i in sorted(text.split("\n")))
                ),
            )

    @loader.owner
    async def dlpresetcmd(self, message: Message) -> None:
        """Set preset. Defaults to full"""
        args = utils.get_args(message)

        if not args:
            await utils.answer(message, self.strings("select_preset", message))
            return

        if not await self._set_preset(args[0]):
            await utils.answer(message, self.strings("no_preset", message))
            return

        await utils.answer(message, self.strings("preset_loaded", message))
        await self.allmodules.commands["restart"](await message.reply("_"))

    async def _get_modules_to_load(self):
        try:
            todo = await self.get_repo_list(
                self._db.get(__name__, "chosen_preset", None)
            )
        except Exception:
            # Without the network the preset is unknown, but own modules
            # still have to be tried
            logger.exception("Can't get the preset from the module repo")
            todo = set()

        todo = todo.difference(self._db.get(__name__, "unloaded_modules", []))
        todo.update(self._db.get(__name__, "loaded_modules", []))
        return todo

    async def get_repo_list(self, preset=None):
        if preset is None or preset == "none":
            preset = "minimal"

        r = await http_get(self.config["MODULES_REPO"] + "/" + preset + ".txt")
        r.raise_for_status()
        return set(filter(lambda x: x, r.text.split("\n")))

    async def install(self, source: str, message=None) -> bool:
        """Install module by name from modules repo or by url and remember it,
        so it is loaded again after restart"""
        source = source if urllib.parse.urlparse(source).netloc else source.lower()

        if not await self.download_and_install(source, message):
            return False

        self._db.set(
            __name__,
            "loaded_modules",
            list(set(self._db.get(__name__, "loaded_modules", [])).union([source])),
        )
        return True

    def unload(self, name: str) -> bool:
        """Unload module by name or class name and don't load it after restart"""
        before = list(self.allmodules.modules)
        worked = self.allmodules.unload_module(
            name.capitalize()
        ) + self.allmodules.unload_module(name)

        # Buttons of its forms would call code of the unloaded module
        removed = [mod for mod in before if mod not in self.allmodules.modules]
        if removed:
            self.inline.unload_forms_of(removed)

        without_prefix = []

        for mod in worked:
            if not mod.startswith("friendly-telegram.modules.") or not mod:
                raise Exception("Assertion error")

            without_prefix += [
                unescape_percent(mod[len("friendly-telegram.modules.") :])
            ]

        it = set(self._db.get(__name__, "loaded_modules", [])).difference(
            without_prefix
        )
        self._db.set(__name__, "loaded_modules", list(it))
        it = set(self._db.get(__name__, "unloaded_modules", [])).union(without_prefix)
        self._db.set(__name__, "unloaded_modules", list(it))

        return bool(worked)

    async def download_and_install(self, module_name, message=None):
        try:
            if urllib.parse.urlparse(module_name).netloc:
                url = module_name
            else:
                url = self.config["MODULES_REPO"] + module_name + ".py"

            r = await http_get(url)

            if r.status_code == 404 and not urllib.parse.urlparse(module_name).netloc:
                # A module of several files is a zip archive in the repo
                url = self.config["MODULES_REPO"] + module_name + ".zip"
                r = await http_get(url)

            if r.status_code == 404:
                if message is not None:
                    await utils.answer(message, self.strings("no_module", message))

                return False

            r.raise_for_status()
            if is_zip(r.content):
                return await self.load_package(r.content, message, module_name, url)

            return await self.load_module(
                r.content.decode("utf-8"), message, module_name, url
            )
        except Exception:
            logger.exception(f"Failed to load {module_name}")
            if message is not None:
                await utils.answer(message, self.strings("load_failed", message))

    async def _show_loading(self, message: Message) -> Message:
        """Tell that the command works: a big file or requirements take a while.
        Returns the message to edit with the result"""
        sent = await utils.answer(message, self.strings("loading", message))
        return message if message.out else sent[0]

    @loader.owner
    async def loadmodcmd(self, message: Message) -> None:
        """Loads the module file"""
        msg = message if message.file else (await message.get_reply_message())

        if msg is None or msg.media is None:
            if args := utils.get_args(message):
                path_ = os.path.abspath(os.path.expanduser(args[0]))
                if os.path.isdir(path_):
                    # A package on disk is loaded in place: edit, .loadmod again
                    if not loader.is_package(path_):
                        await utils.answer(message, self.strings("no_init", message))
                        return

                    message = await self._show_loading(message)
                    await self.load_package_dir(path_, message, origin=path_)
                    return

                try:
                    with open(path_, "rb") as f:
                        doc = f.read()
                except FileNotFoundError:
                    await utils.answer(message, self.strings("no_file", message))
                    return

                message = await self._show_loading(message)
            else:
                await utils.answer(message, self.strings("provide_module", message))
                return
        else:
            path_ = None
            message = await self._show_loading(message)
            try:
                doc = await msg.download_media(bytes)
            except Exception:
                logger.exception("Can't download the module file")
                doc = None

            if doc is None:  # the media isn't a file, e.g. a link preview
                await utils.answer(message, self.strings("load_failed", message))
                return

        logger.debug("Loading external module...")

        if is_zip(doc):
            await self.load_package(doc, message, origin=path_ or "<string>")
            return

        try:
            doc = doc.decode("utf-8")
        except UnicodeDecodeError:
            await utils.answer(message, self.strings("bad_unicode", message))
            return

        if path_ is not None:
            await self.load_module(doc, message, origin=path_)
        else:
            await self.load_module(doc, message)

    async def load_package(self, data: bytes, message, name=None, origin="<string>"):
        """Load a module of several files from a zip archive"""
        dest = os.path.join(loader.PACKAGES_DIR, uuid.uuid4().hex)
        try:
            await utils.run_sync(extract_package, data, dest)
        except Exception as e:
            shutil.rmtree(dest, ignore_errors=True)
            if not isinstance(e, ArchiveError):
                logger.exception("Can't unpack the module archive")
                e = ArchiveError(self.strings("bad_archive", message))

            logger.error(f"Module archive {name or origin} not loaded: {e}")
            if message is not None:
                await utils.answer(message, f"🚫 <b>{utils.escape_html(str(e))}</b>")

            return False

        ok = await self.load_package_dir(dest, message, name, origin)
        if not ok:
            shutil.rmtree(dest, ignore_errors=True)

        return ok

    async def load_package_dir(self, path: str, message, name=None, origin="<string>"):
        """Load a package folder. Scopes, `# requires:` and `# meta` are read
        from its `__init__.py`"""
        try:
            with open(os.path.join(path, "__init__.py"), encoding="utf-8") as f:
                doc = f.read()
        except UnicodeDecodeError:
            if message is not None:
                await utils.answer(message, self.strings("bad_unicode", message))

            return False

        return await self.load_module(doc, message, name, origin, package=path)

    async def load_module(
        self, doc, message, name=None, origin="<string>", did_requirements=False, package=None
    ):
        """Load a module from its source. With `package` (a folder with
        `__init__.py`) the module is that package and `doc` is the source of
        its `__init__.py`"""
        if re.search(r"# ?scope: ?ffmpeg", doc) and not shutil.which("ffmpeg"):
            if isinstance(message, Message):
                await utils.answer(message, self.strings("ffmpeg_required"))
            return

        if re.search(r"# ?scope: ?inline", doc) and not self.inline.init_complete:
            if isinstance(message, Message):
                await utils.answer(message, self.strings("inline_init_failed"))
            return

        if re.search(r"# ?scope: ?geektg_min", doc):
            ver = re.search(
                r"# ?scope: ?geektg_min ([0-9]+\.[0-9]+\.[0-9]+)", doc
            ).group(1)
            ver_ = tuple(map(int, ver.split(".")))
            if main.__version__ < ver_:
                if isinstance(message, Message):
                    await utils.answer(
                        message, self.strings("version_incompatible").format(ver)
                    )
                return

        developer = re.search(r"# ?meta developer: ?(.+)", doc)
        developer = developer.group(1) if developer else False
        developer = self.strings("developer").format(developer) if developer else ""

        if name is None:
            uid = "__extmod_" + str(uuid.uuid4())
        else:
            uid = name.replace("%", "%%").replace(".", "%d")

        module_name = "friendly-telegram.modules." + uid

        try:
            try:
                if package is None:
                    spec = ModuleSpec(module_name, StringLoader(doc, origin), origin=origin)
                else:
                    importlib.invalidate_caches()  # the folder may be new or changed
                    spec = loader.module_spec(module_name, package)

                instance = self.allmodules.register_module(spec, module_name, origin)
            except ImportError as e:
                if package is not None and e.name == __package__:
                    logger.error(
                        "Inside a package module import the userbot with three dots: "
                        "`from ... import loader, utils`"
                    )

                logger.info(
                    "Module loading failed, attemping dependency installation",
                    exc_info=True,
                )
                # Let's try to reinstall dependencies
                requires = VALID_PIP_PACKAGES.search(doc)
                if requires is None:
                    raise  # we don't know what to install

                requirements = list(
                    filter(
                        lambda x: x and x[0] not in ("-", "_", "."),
                        map(str.strip, requires[1].split(" ")),
                    )
                )

                logger.debug("Installing requirements: %r", requirements)

                if not requirements:
                    raise  # we don't know what to install

                if did_requirements:
                    if message is not None:
                        await utils.answer(
                            message, self.strings("requirements_restart", message)
                        )

                    return True  # save to database despite failure

                if message is not None:
                    await utils.answer(
                        message, self.strings("requirements_installing", message)
                    )

                if not await install_requirements(requirements):
                    if message is not None:
                        await utils.answer(
                            message, self.strings("requirements_failed", message)
                        )

                    return False

                importlib.invalidate_caches()

                return await self.load_module(
                    doc, message, name, origin, True, package
                )  # Try again
            except loader.LoadError as e:
                if message:
                    await utils.answer(message, f"🚫 <b>{utils.escape_html(str(e))}</b>")
                return
        except Exception as e:
            logger.exception(f"Loading external module failed due to {e}")

            if message is not None:
                await utils.answer(message, self.strings("load_failed", message))

            return False

        instance.inline = self.inline
        if hasattr(instance, "__version__") and isinstance(instance.__version__, tuple):
            version = (
                "<b><i> (v"
                + ".".join(list(map(str, list(instance.__version__))))
                + ")</i></b>"
            )
        else:
            version = ""

        try:
            try:
                self.allmodules.send_config_one(instance, self._db, self.babel)
                await self.allmodules.send_ready_one(
                    instance, self._client, self._db, self.allclients
                )
            except loader.LoadError as e:
                if message:
                    await utils.answer(message, f"🚫 <b>{utils.escape_html(str(e))}</b>")
                return
        except Exception as e:
            logger.exception(f"Module threw because {e}")

            if message is not None:
                await utils.answer(message, self.strings("load_failed", message))

            return False

        if message is not None:
            try:
                modname = instance.strings("name", message)
            except KeyError:
                modname = getattr(instance, "name", "ERROR")

            modhelp = ""
            prefix = utils.escape_html(
                (self._db.get(main.__name__, "command_prefix", False) or ".")
            )

            if instance.__doc__:
                modhelp += (
                    f"<i>\nℹ️ {utils.escape_html(inspect.getdoc(instance))}</i>\n"
                )

            if re.search(r"# ?scope: ?disable_onload_docs", doc):
                return await utils.answer(
                    message,
                    self.strings("loaded", message).format(
                        modname.strip(), version, modhelp
                    )
                    + developer,
                )

            for _name, fun in instance.commands.items():
                modhelp += self.strings("single_cmd", message).format(prefix, _name)

                if fun.__doc__:
                    modhelp += utils.escape_html(inspect.getdoc(fun))
                else:
                    modhelp += self.strings("undoc_cmd", message)

            if self.inline.init_complete:
                if hasattr(instance, "inline_handlers"):
                    for _name, fun in instance.inline_handlers.items():
                        modhelp += self.strings("ihandler", message).format(
                            f"@{self.inline.bot_username} {_name}"
                        )

                        if fun.__doc__:
                            modhelp += utils.escape_html(handler_doc(fun))
                        else:
                            modhelp += self.strings("undoc_ihandler", message)

                if hasattr(instance, "callback_handlers"):
                    for _name, fun in instance.callback_handlers.items():
                        modhelp += self.strings("chandler", message).format(_name)

                        if fun.__doc__:
                            modhelp += utils.escape_html(handler_doc(fun))
                        else:
                            modhelp += self.strings("undoc_chandler", message)

            try:
                await utils.answer(
                    message,
                    self.strings("loaded", message).format(
                        modname.strip(), version, modhelp
                    )
                    + developer,
                )
            except telethon.errors.rpcerrorlist.MediaCaptionTooLongError:
                await message.reply(
                    self.strings("loaded", message).format(
                        modname.strip(), version, modhelp
                    )
                    + developer
                )

        return True

    @loader.owner
    async def dlrepocmd(self, message: Message) -> None:
        """Downloads and installs all modules from repo"""
        args = utils.get_args(message)

        if len(args) == 1:
            repo_url = args[0]
            git_api = get_git_api(repo_url)

            if git_api is None:
                return await utils.answer(message, self.strings("url_invalid", message))

            await utils.answer(message, self.strings("loading", message))

            if await self._add_repo(repo_url, git_api):
                await utils.answer(message, self.strings("repo_loaded", message))
            else:
                await utils.answer(message, self.strings("repo_not_loaded", message))
        else:
            await utils.answer(message, self.strings("args_incorrect", message))

    @loader.owner
    async def unloadrepocmd(self, message: Message) -> None:
        """Removes loaded repository"""
        args = utils.get_args(message)

        if len(args) == 1:
            if not self._remove_repo(args[0]):
                return await utils.answer(
                    message, self.strings("repo_not_unloaded", message)
                )

            await utils.answer(message, self.strings("repo_unloaded", message))
        else:
            await utils.answer(message, self.strings("args_incorrect", message))

    async def load_repo(self, git_api):
        try:
            req = await http_get(git_api)

            if req.status_code != 200:
                return False

            files = req.json()

            if not isinstance(files, list):
                return False

            urls = [
                f["download_url"]
                for f in files
                if f["name"].endswith((".py", ".zip")) and f["type"] == "file"
            ]
        except Exception:
            logger.exception(f"Can't get the module list of {git_api}")
            return False

        await gather_logged(*[self.download_and_install(url) for url in urls])
        return True

    @loader.owner
    async def unloadmodcmd(self, message: Message) -> None:
        """Unload module by class name"""
        args = utils.get_args_raw(message)

        if not args:
            await utils.answer(message, self.strings("no_class", message))
            return

        worked = self.unload(args)

        await utils.answer(
            message, self.strings("unloaded" if worked else "not_unloaded", message)
        )

    @loader.owner
    async def clearmodulescmd(self, message: Message) -> None:
        """Delete all installed modules"""
        self._clear_modules()

        await utils.answer(message, self.strings("all_modules_deleted", message))

        await self.allmodules.commands["restart"](await message.reply("_"))

    async def _update_modules(self):
        todo = await self._get_modules_to_load()

        await gather_logged(*[self.download_and_install(mod) for mod in todo])

        repos = set(self._db.get(__name__, "loaded_repositories", []))

        await gather_logged(
            *[self.load_repo(git_api) for git_api in map(get_git_api, repos) if git_api]
        )

    async def client_ready(self, client, db):
        self._db = db
        self._client = client
        await self._update_modules()
