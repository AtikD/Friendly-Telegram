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
#    Modified by AtikD, 2026

import asyncio
import atexit
import functools
import logging
import os
import subprocess
import sys
import telethon

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from git import Repo, GitCommandError
from telethon.tl.types import Message

from .. import loader, log, main, miniapp, utils
from ..miniapp import ui

logger = logging.getLogger(__name__)

# Changes in these files require dependencies reinstallation
DEPENDENCY_FILES = {"pyproject.toml", "uv.lock"}
# Seconds for git network operations: a stalled connection mustn't hang
# `.update` or the panel's check forever
FETCH_TIMEOUT = 30
PULL_TIMEOUT = 120
# New version notices: the first check a bit after the start, then hourly.
# Each new version is told about once (`notified_commit` in the database)
UPDATE_CHECK_DELAY = 5 * 60
UPDATE_CHECK_INTERVAL = 60 * 60
UPDATE_NOTICE_COMMITS = 10
UPDATE_NOW_DATA = "ftg_update_now"
# Local edits that `.update` puts aside (`git stash`) while it pulls
STASH_MESSAGE = "local changes, put aside by .update"
STASH_IDENTITY = {
    "GIT_AUTHOR_NAME": "userbot",
    "GIT_AUTHOR_EMAIL": "userbot@localhost",
    "GIT_COMMITTER_NAME": "userbot",
    "GIT_COMMITTER_EMAIL": "userbot@localhost",
}
_restarting = False


@loader.tds
class UpdaterMod(loader.Module):
    """Updates itself"""

    strings = {
        "name": "Updater",
        "source": "ℹ️ <b>Read the source code from</b> <a href='{}'>here</a>",
        "restarting_caption": "🔄 <b>Restarting...</b>",
        "downloading": "🔄 <b>Downloading updates...</b>",
        "installing": "🔁 <b>Installing updates...</b>",
        "success": "✅ <b>Restart successful!</b>",
        "started": "🟢 <b>Userbot started</b>\nVersion <code>{}</code>",
        "restarted": "🔄 <b>Userbot restarted</b>\nVersion <code>{}</code>",
        "new_version": "🆕 <b>An update is out</b>, new commits: {}\n\n{}",
        "more_commits": "…and {} more",
        "btn_update": "🔄 Update",
        "updating_now": "Updating, the result will be in Saved Messages",
        "_cfg_doc_notify_updates": "Tell in the bot's chat about each new version",
        "update_failed_short": "Update failed, see the logs",
        "update_failed": (
            "🚫 <b>Update failed: can't pull from git.</b>\n"
            "<code>{}</code>"
        ),
        "no_access": (
            "🔒 <b>No access to the repository</b> <code>{}</code>\n"
            "It is private or gone, or this copy has no SSH key or token for it."
        ),
        "stashed": (
            "⚠️ <b>Your edits of the userbot's files conflict with the update.</b>\n"
            "The update is installed, your edits are kept in git: "
            "<code>git stash list</code>, <code>git stash show -p</code> in the userbot's folder."
        ),
        "rebuild_image": (
            "🐳 <b>The Docker image changed in this update.</b>\n"
            "The userbot works, but to get the new tools rebuild the image next to "
            "<code>docker-compose.yml</code>: "
            "<code>docker compose build && docker compose up -d</code>"
        ),
        "deps_failed": (
            "⚠️ <b>Code is updated, but dependencies were not installed.</b>\n"
            "Run <code>uv sync --frozen --inexact --no-dev --extra speedups</code> "
            "in the userbot directory, then restart it."
        ),
        "p_title": "Version",
        "p_version": "Version",
        "p_build": "Build",
        "p_branch": "Branch",
        "p_origin": "Updates from",
        "p_check": "Check for updates",
        "p_latest": "You have the latest version",
        "p_behind": "New commits: {}. Update on the Status tab",
        "p_check_failed": "Can't check: {}",
        "p_no_access": (
            "No access to the repository {}: it is private or gone, "
            "or this copy has no SSH key or token for it"
        ),
        "p_note": "Restart and update are on the Status tab: the panel reopens after them",
    }

    strings_ru = {
        "_cls_doc": "Обновление и перезапуск",
        "_cmd_doc_restart": "Перезапустить юзербота",
        "_cmd_doc_update": "Скачать обновление и перезапустить юзербота",
        "_cmd_doc_source": "Ссылка на исходный код",
        "success": "✅ <b>Перезапуск выполнен!</b>",
        "started": "🟢 <b>Юзербот запущен</b>\nВерсия <code>{}</code>",
        "restarted": "🔄 <b>Юзербот перезапущен</b>\nВерсия <code>{}</code>",
        "new_version": "🆕 <b>Вышло обновление</b>, новых коммитов: {}\n\n{}",
        "more_commits": "…и ещё {}",
        "btn_update": "🔄 Обновить",
        "updating_now": "Обновляю, результат будет в «Избранном»",
        "_cfg_doc_notify_updates": "Сообщать в чате с ботом о каждой новой версии",
        "update_failed_short": "Не удалось обновиться, смотрите логи",
        "restarting_caption": "🔄 <b>Перезапуск...</b>",
        "downloading": "🔄 <b>Загружаю обновления...</b>",
        "installing": "🔁 <b>Устанавливаю обновления...</b>",
        "source": "ℹ️ <b>Исходный код</b> <a href='{}'>здесь</a>",
        "update_failed": (
            "🚫 <b>Не удалось обновиться: ошибка git pull.</b>\n"
            "<code>{}</code>"
        ),
        "no_access": (
            "🔒 <b>Нет доступа к репозиторию</b> <code>{}</code>\n"
            "Он приватный или удалён, либо у этой копии нет SSH-ключа или токена."
        ),
        "stashed": (
            "⚠️ <b>Ваши правки файлов юзербота конфликтуют с обновлением.</b>\n"
            "Обновление установлено, правки сохранены в git: "
            "<code>git stash list</code>, <code>git stash show -p</code> в папке юзербота."
        ),
        "rebuild_image": (
            "🐳 <b>В этом обновлении изменился образ Docker.</b>\n"
            "Юзербот работает, но чтобы получить новые инструменты, пересоберите образ "
            "рядом с <code>docker-compose.yml</code>: "
            "<code>docker compose build && docker compose up -d</code>"
        ),
        "deps_failed": (
            "⚠️ <b>Код обновлён, но зависимости не установились.</b>\n"
            "Выполните <code>uv sync --frozen --inexact --no-dev --extra speedups</code> "
            "в папке юзербота и перезапустите его."
        ),
        "p_title": "Версия",
        "p_version": "Версия",
        "p_build": "Сборка",
        "p_branch": "Ветка",
        "p_origin": "Обновления из",
        "p_check": "Проверить обновления",
        "p_latest": "У вас последняя версия",
        "p_behind": "Новых коммитов: {}. Обновить можно на вкладке «Статус»",
        "p_check_failed": "Не удалось проверить: {}",
        "p_no_access": (
            "Нет доступа к репозиторию {}: он приватный или удалён, "
            "либо у этой копии нет SSH-ключа или токена"
        ),
        "p_note": "Перезапуск и обновление — на вкладке «Статус»: панель после них откроется заново",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🔄"

    def _p_repo(self):
        return Repo(os.path.dirname(utils.get_base_dir()))

    def miniapp_page(self) -> list:
        """Version, build and checking for updates"""
        s = self.strings
        build, build_url = utils.get_git_info()
        try:
            branch = self._p_repo().active_branch.name
        except Exception:
            branch = "?"

        origin = self._origin_url() or "?"
        return [
            ui.section(
                ui.row(s("p_version"), utils.get_version_raw()),
                ui.row(s("p_build"), build[:7] or "?", url=build_url or None),
                ui.row(s("p_branch"), branch),
                ui.row(s("p_origin"), origin.split("://", 1)[-1], url=origin if origin.startswith("https://") else None),
                ui.button("check", s("p_check"), self._p_check),
                title=s("p_title"),
                note=s("p_note"),
            )
        ]

    async def _p_check(self) -> str:
        def behind():
            repo = self._p_repo()
            repo.remote("origin").fetch(kill_after_timeout=FETCH_TIMEOUT)
            return len(main.commits_behind(repo))

        try:
            count = await utils.run_sync(behind)
        except Exception as e:
            if utils.git_no_access(e):
                raise ui.UIError(self.strings("p_no_access").format(self._origin_url() or "origin"))
            raise ui.UIError(self.strings("p_check_failed").format(e))

        return self.strings("p_behind").format(count) if count else self.strings("p_latest")

    def _origin_url(self) -> str:
        """Url of the `origin` remote, which `.update` pulls from ("" if none)"""
        try:
            url = self._p_repo().remote("origin").url
        except Exception:
            return ""

        # A token in `https://user:token@host/...` is not for the chat
        scheme, sep, rest = url.partition("://")
        host, slash, path = rest.partition("/")
        if sep and "@" in host:
            url = f"{scheme}://{host.rsplit('@', 1)[1]}{slash}{path}"
        return url

    @loader.owner
    async def restartcmd(self, message: Message) -> None:
        """Restarts the userbot"""
        msg = (
            await utils.answer(message, self.strings("restarting_caption", message))
        )[0]
        await self.restart_common(msg)

    async def prerestart_common(self, message: Message) -> None:
        logger.debug(f"Self-update. {sys.executable} -m {utils.get_base_dir()}")

        # Two restarts at once (a command and the panel, or two accounts)
        # would register two `execl`s. The flag dies with the process
        global _restarting
        if _restarting:
            raise ValueError("A restart is already in progress!")
        _restarting = True
        self._db.set(__name__, "selfupdatechat", utils.get_chat_id(message))
        await self._db.set(__name__, "selfupdatemsg", message.id)

    async def restart_common(self, message: Message) -> None:
        await self.prerestart_common(message)
        atexit.register(functools.partial(restart, *sys.argv[1:]))
        handler = log.get_memory_handler()
        if handler is not None:
            handler.setLevel(logging.CRITICAL)
        for client in self.allclients:
            # Terminate main loop of all running clients
            # Won't work if not all clients are ready
            if client is not message.client:
                await client.disconnect()
        await message.client.disconnect()

    def _git_failed(self, error: GitCommandError, message: Message) -> str:
        """Chat text for a failed pull"""
        if utils.git_no_access(error):
            return self.strings("no_access", message).format(
                utils.escape_html(self._origin_url() or "origin")
            )
        return self.strings("update_failed", message).format(utils.escape_html(str(error).strip()))

    async def download_common(self, message: Message = None) -> bool:
        """Pull updates from git, keeping local edits. Returns `True` if
        dependencies changed. In the chat of `message` says where the edits
        are kept if they conflict with the update, and in Docker that the
        image needs a rebuild if the Dockerfile changed"""
        repo = Repo(os.path.dirname(utils.get_base_dir()))
        old = repo.head.commit
        changed, stashed = await utils.run_sync(pull_keeping_changes, repo)
        notes = []
        if stashed:
            notes.append("stashed")
        if image_changed(old, repo.head.commit):
            notes.append("rebuild_image")
        for note in notes if message is not None else []:
            try:
                await message.respond(self.strings(note, message))
            except Exception:
                logger.debug(f"Can't send the {note} note", exc_info=True)
        return changed

    @staticmethod
    async def req_common() -> bool:
        """Install dependencies from uv.lock into the environment of the
        running interpreter, like install.sh does. `--inexact` keeps packages,
        installed by modules (`# requires: ...`). cryptg (`speedups`) may have
        no wheel for the platform, so without it is the fallback. Returns
        `True` on success"""
        if under_launcher():
            # Windows locks the files of loaded extensions (e.g. cryptg), so
            # run.ps1 runs `uv sync` before the next start instead
            return True

        logger.debug("Installing new requirements...")
        uv = utils.get_uv()
        if uv is None:
            logger.error(
                "uv is not installed, so dependencies are not updated. "
                "Install uv (https://docs.astral.sh/uv/) and run "
                "`uv sync --frozen --inexact --no-dev --extra speedups`"
            )
            return False

        base = ["sync", "--frozen", "--inexact", "--no-dev"]
        for args in (base + ["--extra", "speedups"], base):
            try:
                proc = await asyncio.create_subprocess_exec(
                    *uv,
                    *args,
                    cwd=os.path.dirname(utils.get_base_dir()),
                    env={**os.environ, "UV_PROJECT_ENVIRONMENT": sys.prefix},
                )
                rc = await proc.wait()
            except OSError:
                logger.exception("Req install failed")
                return False

            if rc == 0:
                return True

            logger.error(f"`uv {' '.join(args)}` failed with code {rc}")

        return False

    @loader.owner
    async def updatecmd(self, message: Message) -> None:
        """Downloads userbot updates and restarts it"""
        try:
            msgs = await utils.answer(message, self.strings("downloading", message))
        except telethon.errors.rpcerrorlist.MessageNotModifiedError:
            msgs = [message]

        try:
            req_update = await self.download_common(msgs[0])
        except GitCommandError as e:
            return await utils.answer(msgs, self._git_failed(e, message))

        try:
            message = (await utils.answer(msgs, self.strings("installing", message)))[0]
        except telethon.errors.rpcerrorlist.MessageNotModifiedError:
            message = msgs[0]

        if req_update and not await self.req_common():
            # Restart with old dependencies may break the userbot
            return await utils.answer(message, self.strings("deps_failed", message))

        # The restart starts the tunnel again, with the new binary
        await utils.run_sync(update_cloudflared)
        await self.restart_common(message)

    @loader.unrestricted
    async def sourcecmd(self, message: Message) -> None:
        """Links the source code of this project"""
        origin = self._origin_url()
        if not origin.startswith("https://"):  # ssh url isn't a link
            origin = utils.REPO_URL
        await utils.answer(
            message,
            self.strings("source", message).format(utils.escape_html(origin)),
        )

    def __init__(self):
        self.config = loader.ModuleConfig(
            "notify_updates",
            True,
            lambda: self.strings("_cfg_doc_notify_updates"),
        )
        self._watch_task = None

    async def on_unload(self) -> None:
        if self._watch_task is not None:
            self._watch_task.cancel()

    # ------------------------------------------------- new version notices

    def _new_commits(self) -> list:
        """Fetch and return the commits the running build doesn't have,
        newest first. Blocking"""
        repo = self._p_repo()
        repo.remote("origin").fetch(kill_after_timeout=FETCH_TIMEOUT)
        return main.commits_behind(repo)

    async def _watch_updates(self) -> None:
        """Once per new version: when `origin` gets commits that weren't told
        about yet, the owner gets them in the bot's chat with an Update button"""
        await asyncio.sleep(UPDATE_CHECK_DELAY)
        while True:
            try:
                await self._check_new_version()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # no network, not a git clone
                logger.debug(f"Can't check for a new version: {e}")
            await asyncio.sleep(UPDATE_CHECK_INTERVAL)

    async def _check_new_version(self) -> bool:
        """Tell about the newest commit of `origin` once. Returns True if told"""
        if not self.config["notify_updates"] or not getattr(self.inline, "init_complete", False):
            return False

        commits = await utils.run_sync(self._new_commits)
        if not commits or commits[0].hexsha == self._db.get(__name__, "notified_commit"):
            return False

        lines = [
            "• " + utils.escape_html(c.summary)
            for c in commits[:UPDATE_NOTICE_COMMITS]
        ]
        if len(commits) > UPDATE_NOTICE_COMMITS:
            lines.append(self.strings("more_commits").format(len(commits) - UPDATE_NOTICE_COMMITS))

        await self.inline.bot.send_message(
            chat_id=self._me.id,
            text=self.strings("new_version").format(len(commits), "\n".join(lines)),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(
                    text=self.strings("btn_update"), callback_data=UPDATE_NOW_DATA,
                )]]
            ),
        )
        self._db.set(__name__, "notified_commit", commits[0].hexsha)
        return True

    async def update_now_callback_handler(self, call) -> None:
        """The Update button of a new version notice (owner only)"""
        if call.data != UPDATE_NOW_DATA:
            return

        await call.answer(self.strings("updating_now"), show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass  # Too old to be edited: the update goes anyway

        # A real command message, like the buttons of `.settings`: the update
        # reports to it and edits it after the restart
        m = await self._client.send_message("me", f"{utils.get_prefix(self._db)}update")
        try:
            await self.updatecmd(m)
        except Exception:
            logger.exception("Update from the new version notice failed")
            await utils.answer(m, self.strings("update_failed_short"))

    async def client_ready(self, client, db):
        self._db = db
        self._me = await client.get_me()
        self._client = client

        restarted = (
            db.get(__name__, "selfupdatechat") is not None
            and db.get(__name__, "selfupdatemsg") is not None
        )
        if restarted:
            try:
                await self.update_complete(client)
            except Exception:
                logger.exception("Failed to complete update!")

        self._db.set(__name__, "selfupdatechat", None)
        self._db.set(__name__, "selfupdatemsg", None)

        # Don't hold up the startup of other modules with a Bot API call
        asyncio.ensure_future(self._notify_start(restarted))
        if self._watch_task is None:
            self._watch_task = asyncio.ensure_future(self._watch_updates())

    async def _notify_start(self, restarted: bool) -> None:
        """Tell the owner in the bot's PM that the userbot is up"""
        if not getattr(self.inline, "init_complete", False):
            return

        version = ".".join(map(str, main.__version__))
        try:
            build = utils.get_git_info()[0][:7]
        except Exception:
            build = ""
        if build:
            version += f" ({build})"

        text = self.strings("restarted" if restarted else "started").format(version)
        try:
            await self.inline.bot.send_message(chat_id=self._me.id, text=text)
        except Exception as e:
            # The owner may have blocked the bot
            logger.debug(f"Can't send start notification: {e}")

    async def update_complete(self, client):
        logger.debug("Self update successful! Edit message")
        msg = self.strings("success")

        await client.edit_message(
            self._db.get(__name__, "selfupdatechat"),
            self._db.get(__name__, "selfupdatemsg"),
            msg,
        )


def pull_keeping_changes(repo: Repo) -> tuple:
    """`pull_changed_deps` that keeps local edits of tracked files: they are
    put aside (`git stash`) for the pull and put back after it. Returns
    `(dependencies changed, edits left in the stash)`: the second is True when
    the edits conflict with the update, which then wins. Nothing is lost:
    the edits stay in `git stash list`"""
    if not repo.is_dirty(untracked_files=False):
        return pull_changed_deps(repo), False

    # A stash is a commit: git needs a name for it, which a container or a
    # fresh VPS may not have configured
    with repo.git.custom_environment(**STASH_IDENTITY):
        repo.git.stash("push", "-m", STASH_MESSAGE)
        logger.warning("Local changes are put aside for the update (git stash)")
        try:
            changed = pull_changed_deps(repo)
        except GitCommandError:
            # Nothing was updated: the edits go back as they were
            restore_stash(repo)
            raise

        if restore_stash(repo):
            return changed, False

    logger.warning(
        "Local changes conflict with the update. The update is installed, "
        "the changes are kept: `git stash list`, `git stash show -p`"
    )
    return changed, True


def restore_stash(repo: Repo) -> bool:
    """Put the newest stash back. On a conflict the working tree is set to
    the commit, the stash stays. Returns whether it was put back"""
    try:
        repo.git.stash("pop")
        return True
    except GitCommandError:
        # The stash isn't dropped when `pop` fails, so the edits are safe
        # there: only the half-merged files with conflict markers go
        repo.git.reset("--hard", "HEAD")
        return False


def pull_changed_deps(repo: Repo) -> bool:
    """Pull `origin` and tell if dependency files changed.

    Compares local HEAD before and after the pull: `FetchInfo.old_commit`
    is `None` when an earlier fetch (update check) already moved the
    remote refs, so it can't be used here"""
    old = repo.head.commit
    repo.remote("origin").pull(kill_after_timeout=PULL_TIMEOUT)
    new = repo.head.commit
    return old != new and any(
        d.a_path in DEPENDENCY_FILES or d.b_path in DEPENDENCY_FILES
        for d in old.diff(new)
    )


def image_changed(old, new) -> bool:
    """In Docker the code and the entrypoint come with `.update`, but the
    tools (Python, uv, cloudflared, git, ffmpeg) are in the image: a changed
    Dockerfile needs `docker compose build`"""
    return (
        os.environ.get("FTG_DOCKER") == "1"
        and old != new
        and any("Dockerfile" in (d.a_path, d.b_path) for d in old.diff(new))
    )


CLOUDFLARED_UPDATE_TIMEOUT = 120


def update_cloudflared() -> None:
    """`cloudflared update`: install.sh downloads cloudflared once, and old
    versions stop being supported by Cloudflare at some point. Never fails
    the update of the userbot. In Docker the image brings it, on Windows and
    for a package manager's install cloudflared doesn't update itself"""
    if os.environ.get("FTG_DOCKER") == "1" or os.name == "nt":
        return

    binary = miniapp.tunnel.find_cloudflared()
    if binary is None:
        return

    try:
        # Not a terminal: cloudflared refuses to update from a shell
        result = subprocess.run(
            [binary, "update"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=CLOUDFLARED_UPDATE_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        logger.warning(f"Can't update cloudflared: {e}")
        return

    output = (result.stderr or result.stdout).strip().splitlines()
    if result.returncode == 11:  # updated
        logger.info(f"cloudflared is updated: {output[-1] if output else ''}")
    elif result.returncode != 0:
        logger.info(f"cloudflared is not updated (exit {result.returncode}): {output[-1] if output else ''}")


def under_launcher() -> bool:
    """Started by run.ps1 (Windows): it restarts the userbot and installs
    the dependencies before each start"""
    return os.name == "nt" and os.environ.get("FTG_LAUNCHER_PID", "").isdigit()


def restart(*argv):
    # `execl` keeps children alive, so stop the mini app tunnel explicitly
    miniapp.kill_all()
    if under_launcher():
        # On Windows `execl` starts a new process and exits, so Task
        # Scheduler would lose it. The database is already saved: this runs
        # at exit, after the clients have stopped
        os._exit(main.EXIT_RESTART)

    os.execl(  # skipcq: BAN-B606
        sys.executable,  # skipcq: BAN-B606
        sys.executable,  # skipcq: BAN-B606
        "-m",  # skipcq: BAN-B606
        os.path.relpath(utils.get_base_dir()),  # skipcq: BAN-B606
        *argv,  # skipcq: BAN-B606
    )  # skipcq: BAN-B606
