#    Friendly Telegram (telegram userbot)
#    Copyright (C) 2026 AtikD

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

"""Telegram Mini App: control panel of the userbot inside its inline bot

The server listens on 127.0.0.1 (in Docker with an own domain, on the
compose network for the Caddy container), the public HTTPS url is given by
Cloudflare quick tunnel or is an own domain (`miniapp_url` in config.json).
Static files are public, but every `/api/` request
must carry Telegram `initData` (header `Authorization: tma <initData>`):
it is signed with the token of the userbot's bot, so it can't be forged.
Only owners of the userbot get access.

`/p/<module class>/<path>` is the only part for other people: sites of modules
that define `miniapp_public` (see `ui.Content`). They don't touch the API.
"""

import ast
import asyncio
import inspect
import logging
import os
import platform
import re
import time
from dataclasses import dataclass

import aiogram
import telethon
from aiogram.types import MenuButtonDefault, MenuButtonWebApp, WebAppInfo
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web

from .. import log, utils
from . import botfather, ui
from .tunnel import CloudflareTunnel, OwnUrl

logger = logging.getLogger(__name__)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
START_TIME = time.time()
# initData is regenerated every time the mini app is opened, so a stolen one
# (proxy logs, another device) is good only for this long. A panel left open
# longer asks to be reopened
INIT_DATA_MAX_AGE = 60 * 60
# Sites of modules: only own files and Telegram's script, nothing inline, so
# a name or a text of another person can't become code on the panel's origin.
# No `frame-ancestors`: Telegram Web opens mini apps in an iframe
PUBLIC_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self'; font-src 'self'; "
        "img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
}
# The panel itself (`/` and `/static/`): only own scripts and Telegram's, no
# inline or `eval`ed code, so a text from a module or a log line can't run.
# Styles stay open: telegram-web-app.js adds a `<style>` in its debug mode.
# No `default-src`: on iOS the script opens `tg://` links in an iframe
PANEL_HEADERS = {
    "Content-Security-Policy": (
        "script-src 'self' https://telegram.org; object-src 'none'; base-uri 'none'; "
        "form-action 'none'; connect-src 'self'"
    ),
    # The tunnel url opens the panel: links to other sites don't get it
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}
# Modules the panel can't unload: without them neither the panel nor the
# commands can restart, update or install anything
LOCKED_MODULES = ("UpdaterMod", "LoaderMod")
# `Content.type` of a module's site: a bare MIME type, the charset is added
# by the server for text types
CONTENT_TYPE = re.compile(r"[\w.+-]+/[\w.+-]+", re.ASCII)
# Payload of `t.me/<bot>?start=`: `<module class>-<path>`, the limit is Telegram's
START_PAYLOAD = re.compile(r"(?P<name>\w+)-(?P<path>[\w-]+)", re.ASCII)
MAX_START_PAYLOAD = 64
# Text of the bot's menu button, the only way into the panel, in the
# userbot's language
BOT_TEXTS = {
    "en": {
        "menu": "Panel",
        "restarting": "🔄 <b>Restarting from the panel...</b>",
        "updating": "🔄 <b>Updating from the panel...</b>",
    },
    "ru": {
        "menu": "Панель",
        "restarting": "🔄 <b>Перезапуск из панели...</b>",
        "updating": "🔄 <b>Обновление из панели...</b>",
    },
}
# Interface languages of the panel (static/app.js has the strings). The panel
# shares the language with the userbot: `language` of the main module, the
# list set with `.setlang`
LANGUAGES = ("en", "ru")
MAIN_DB = "friendly-telegram.main"
# The panel kept its own language here before it was shared with the userbot
OLD_LANGUAGE_DB = "friendly-telegram.miniapp"
# API responses from this size (bytes) are compressed
COMPRESS_FROM = 1024
# The panel's own records: who has the Panel button in the bot's menu
MINIAPP_DB = "friendly-telegram.miniapp"
# Errors the panel shows as is: English templates (`ApiError` and
# `ui.UIError` messages) and their translations. Texts of modules are
# translated by the modules and aren't listed here
NO_REPO_ACCESS = (
    "No access to the repository: it is private or gone, "
    "or this copy has no SSH key or token for it"
)

ERRORS = {
    "ru": {
        "Init data expired, reopen the app": "Данные входа устарели, откройте панель заново",
        "You are not an owner of this userbot": "Вы не владелец этого юзербота",
        "Invalid init data": "Неверные данные входа",
        "Open the panel from Telegram": "Откройте панель из Telegram",
        "Language must be one of: {languages}": "Язык должен быть одним из: {languages}",
        "Updater module is not loaded": "Модуль обновления не загружен",
        NO_REPO_ACCESS: (
            "Нет доступа к репозиторию: он приватный или удалён, "
            "либо у этой копии нет SSH-ключа или токена"
        ),
        "Module {name} not found": "Модуль {name} не найден",
        "Loader module is not loaded": "Модуль загрузки не загружен",
        "Enter a link to a module file": "Укажите ссылку на файл модуля",
        "Can't install {source}, check logs": "Не удалось установить {source}, подробности в логах",
        "Module name is required": "Укажите имя модуля",
        "Option {key} not found": "Параметр {key} не найден",
        "Value must be a string or null": "Значение должно быть строкой или null",
        "Value must be True or False": "Значение должно быть True или False",
        "Enter a whole number": "Введите целое число",
        "Enter a number": "Введите число",
        "This module has no page in the panel": "У этого модуля нет страницы в панели",
        "This control is gone, the page was refreshed": "Этого элемента больше нет, страница обновлена",
        "Can't do it": "Не получилось",
        "Unknown log level": "Неизвестный уровень логов",
        "Bad limit": "Неверный лимит",
        "Bad request": "Неверный запрос",
        "{name} can't be unloaded from the panel: without it nothing could restart, update or install modules":
            "{name} нельзя выгрузить из панели: без него нельзя ни перезапустить, ни обновить, ни установить модули",
        # ui.coerce and ui.resolve_user
        "Value must be true or false": "Значение должно быть true или false",
        "Value must be a string": "Значение должно быть строкой",
        "Unknown option": "Неизвестный вариант",
        "Color must be #rrggbb": "Цвет должен быть в виде #rrggbb",
        "There is no picture": "Картинки нет",
        "Too long: at most {limit} characters": "Слишком длинно: не больше {limit} символов",
        "Enter a user id or @username": "Введите ID пользователя или @username",
        "Can't find {value}": "Не удалось найти {value}",
        "{value} is not a user": "{value} — не пользователь",
    },
}


def _lang(code):
    return str(code).split("-")[0].split("_")[0].lower()


def _panel_language(db):
    """Language of the panel from the userbot's preferences: the first one
    the panel has. None if the userbot language was never set"""
    preferred = db.get(MAIN_DB, "language", None)
    if preferred is None:
        old = db.get(OLD_LANGUAGE_DB, "language", None)
        if old not in LANGUAGES:
            return None
        preferred = [old]  # chosen in the panel before: becomes the userbot's
        db.set(MAIN_DB, "language", preferred)
        db.set(OLD_LANGUAGE_DB, "language", None)

    for code in preferred:
        if _lang(code) in LANGUAGES:
            return _lang(code)

    return "en"  # translations are off or no language the panel has


def _request_language(request):
    """Language of an error text: the panel's (shared with the userbot).
    Before the account is known (auth errors) or while the language was never
    set, the one the panel shows, sent by app.js in `Accept-Language`"""
    account = request.get("account")
    language = _panel_language(account.db) if account is not None else None
    if language is None:
        header = request.headers.get("Accept-Language", "")
        language = _lang(header.split(",")[0]) if header else "en"

    return language if language in LANGUAGES else "en"


@dataclass
class Account:
    """Userbot account, controlled by the mini app"""

    client: object
    modules: object
    db: object
    user_id: int
    name: str
    username: str = None

    @property
    def inline(self):
        return getattr(self.modules, "inline", None)

    @property
    def bot_token(self):
        inline = self.inline
        if inline is None or not inline.init_complete:
            return None

        return inline._token  # skipcq: PYL-W0212

    def owners(self):
        dispatcher = getattr(self.client, "dispatcher", None)
        sudo_owners = (
            dispatcher.security._owner  # skipcq: PYL-W0212
            if dispatcher is not None
            else []
        )
        return [self.user_id, *sudo_owners]

    def module(self, class_name):
        return next(
            (m for m in self.modules.modules if m.__class__.__name__ == class_name),
            None,
        )


def _show(value):
    """Config value as editable text"""
    return value if isinstance(value, str) else repr(value)


def _kind(default, value):
    """Control for a config option: bool, int, float, str or raw (Python
    literal as text). Typed only when the default and the value agree,
    e.g. an option with default `False` and a string value stays raw"""
    for kind in (bool, int, float, str):
        if type(default) is kind and type(value) is kind:
            return kind.__name__

    if default is None and isinstance(value, str):
        return "str"

    return "raw"


def _doc(func):
    return "\n".join(
        line
        for line in (inspect.getdoc(func) or "").splitlines()
        if not line.strip().startswith("@")
    )


def _json_error(status, message):
    return web.json_response({"error": message}, status=status)


def _public_response(content):
    """Response of a module's site from its `ui.Content`. Raises `TypeError`
    or `ValueError` for a bad one: the caller logs it and answers 500"""
    if not isinstance(content, ui.Content):
        raise TypeError(f"miniapp_public must return ui.Content or None, not {type(content).__name__}")

    body = content.body.encode() if isinstance(content.body, str) else content.body
    if not isinstance(body, (bytes, bytearray)):
        raise TypeError(f"Content.body must be bytes or str, not {type(body).__name__}")
    if not isinstance(content.type, str) or not CONTENT_TYPE.fullmatch(content.type):
        raise ValueError(f"Content.type must be a bare MIME type like text/html, not {content.type!r}")
    if type(content.status) is not int or not 200 <= content.status <= 599:
        raise ValueError(f"Bad Content.status {content.status!r}")
    if type(content.max_age) is not int or content.max_age < 0:
        raise ValueError(f"Bad Content.max_age {content.max_age!r}")

    return web.Response(
        body=bytes(body),
        status=content.status,
        content_type=content.type,
        charset="utf-8" if content.type.startswith("text/") else None,
        headers={
            **PUBLIC_HEADERS,
            "Cache-Control": f"private, max-age={content.max_age}" if content.max_age else "no-store",
        },
    )


async def _body(request) -> dict:
    """JSON object of the request body. Anything else is the client's
    mistake (400), not a failure of the server (500 with a traceback)"""
    try:
        body = await request.json()
    except ValueError:
        body = None

    if not isinstance(body, dict):
        raise ApiError(400, "Bad request")

    return body


class ApiError(Exception):
    """Error of an `/api/` request, sent as JSON `{"error": message}`.
    Not `web.HTTPException(reason=...)`: a reason can't hold line breaks,
    and messages of modules or exceptions often do"""

    def __init__(self, status, message, **params):
        super().__init__(message.format(**params) if params else message)
        self.status = status
        self.message = message
        self.params = params

    def text(self, language):
        """The message in `language` if `ERRORS` has it, else in English.
        Only templates with params are formatted: a module's text may hold `{}`"""
        template = ERRORS.get(language, {}).get(self.message, self.message)
        return template.format(**self.params) if self.params else template


class MiniApp:
    def __init__(self, port, tunnel=None, url=None, host="127.0.0.1"):
        """`url`: own https url of the panel, a quick tunnel is used without it.
        `host`: interface to listen on, 0.0.0.0 only inside a container"""
        self.port = port
        self.host = host
        self.accounts = {}
        if url and not str(url).startswith("https://"):
            logger.error("miniapp_url must start with https://, using a quick tunnel instead")
            url = None

        self.tunnel = tunnel or (OwnUrl(url) if url else CloudflareTunnel(port, self._on_url))
        self._runner = None
        # Strong references: the loop keeps only weak ones to running tasks
        self._tasks = set()
        self._main_apps = {}  # user_id -> url, checked to be the main mini app of the bot
        self._main_apps_lock = asyncio.Lock()

        self.app = web.Application(
            middlewares=[self._compress_middleware, self._errors_middleware, self._auth_middleware]
        )
        self.app.on_response_prepare.append(self._cache_headers)
        self.app.router.add_get("/", self.index)
        self.app.router.add_static("/static/", STATIC_DIR)
        self.app.router.add_get("/p/{name}/{path:.+}", self.public_page)
        self.app.router.add_get("/api/status", self.status)
        self.app.router.add_post("/api/restart", self.restart)
        self.app.router.add_post("/api/update", self.update)
        self.app.router.add_post("/api/update/check", self.update_check)
        self.app.router.add_get("/api/modules", self.modules_list)
        self.app.router.add_post("/api/modules/install", self.module_install)
        self.app.router.add_post("/api/modules/unload", self.module_unload)
        self.app.router.add_get("/api/modules/{name}/config", self.config_get)
        self.app.router.add_post("/api/modules/{name}/config", self.config_set)
        self.app.router.add_get("/api/modules/{name}/page", self.page_get)
        self.app.router.add_post("/api/modules/{name}/page", self.page_action)
        self.app.router.add_get("/api/modules/{name}/image", self.page_image)
        self.app.router.add_get("/api/logs", self.logs)
        self.app.router.add_post("/api/logs/clear", self.logs_clear)
        self.app.router.add_post("/api/language", self.language_set)

    @property
    def url(self):
        return self.tunnel.url

    def _spawn(self, coro, what):
        """Run `coro` in the background, logging its errors"""
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)

        def done(task):
            self._tasks.discard(task)
            if not task.cancelled() and task.exception() is not None:
                logger.error(f"Mini app {what} failed", exc_info=task.exception())

        task.add_done_callback(done)
        return task

    async def _cache_headers(self, request, response):
        # Static files change only with an update, and an update restarts
        # the tunnel, which gives the panel a new origin with an empty cache.
        # An own domain stays the same, so there the browser has to revalidate
        if request.path.startswith("/static/") and response.status in (200, 304):
            own = isinstance(self.tunnel, OwnUrl)
            response.headers["Cache-Control"] = "no-cache" if own else "max-age=3600"

        if request.path == "/" or request.path.startswith("/static/"):
            for name, value in PANEL_HEADERS.items():
                response.headers.setdefault(name, value)

    @web.middleware
    async def _compress_middleware(self, request, handler):
        # Lists of modules and logs are large and repetitive JSON. Static
        # files are sent by aiohttp as files, which it doesn't compress
        response = await handler(request)
        if (
            request.path.startswith("/api/")
            and isinstance(response, web.Response)
            and response.body is not None
            and len(response.body) >= COMPRESS_FROM
            # gzip by name: left to itself aiohttp prefers deflate
            and "gzip" in request.headers.get("Accept-Encoding", "").lower()
        ):
            response.enable_compression(web.ContentCoding.gzip)

        return response

    # ---------------------------------------------------------------- lifecycle

    async def start(self):
        self._runner = web.AppRunner(self.app, access_log=None)
        await self._runner.setup()
        # Only local access: the outside world reaches it through the tunnel or
        # the own domain's reverse proxy
        await web.TCPSite(self._runner, self.host, self.port).start()
        logger.info(f"Mini app server is listening on {self.host}:{self.port}")
        self.tunnel.start()

    async def stop(self):
        await self.tunnel.stop()
        if self._runner is not None:
            await self._runner.cleanup()

    async def register(self, client, modules, db):
        """Add account to the panel"""
        me = await client.get_me()
        account = Account(
            client=client,
            modules=modules,
            db=db,
            user_id=me.id,
            name=telethon.utils.get_display_name(me),
            username=me.username,
        )
        self.accounts[me.id] = account
        modules.miniapp = self

        self._main_apps.pop(me.id, None)  # checked again on every start
        if self.url:
            await self._set_menu_button(account, self.url)
            self._spawn(self._sync_main_app(account), "setup in BotFather")

    # ---------------------------------------------------------------- bot side

    async def _on_url(self, url):
        for account in list(self.accounts.values()):
            if url != self.url:
                return  # a newer url came while this one was being set
            await self._set_menu_button(account, url)
            self._spawn(self._sync_main_app(account), "setup in BotFather")

    async def _sync_main_app(self, account):
        """Make the panel the main mini app of the bot, see botfather.py"""
        async with self._main_apps_lock:  # one dialog at a time, with the newest url
            url = self.url
            if not url or account.bot_token is None or self._main_apps.get(account.user_id) == url:
                return
            self._main_apps.pop(account.user_id, None)
            if await botfather.ensure(account.client, account.inline.bot_username, url):
                self._main_apps[account.user_id] = url

    def owners_changed(self, client):
        """The owners of the account of `client` changed (GeekSecurity): a new
        one gets the Panel button, a removed one loses it"""
        account = next((a for a in self.accounts.values() if a.client is client), None)
        if account is not None and self.url:
            self._spawn(self._set_menu_button(account, self.url), "menu button update")

    async def _set_menu_button(self, account, url):
        """Show `Panel` button in the menu of the bot chat for every owner,
        and take it back from those who are not owners anymore"""
        if account.bot_token is None:
            return

        owners = set(account.owners())
        # Kept in the database: an owner may be removed while the userbot is down
        had = set(account.db.get(MINIAPP_DB, "menu_button_users", None) or [])
        for owner in owners:
            try:
                await account.inline.bot.set_chat_menu_button(
                    chat_id=owner,
                    menu_button=MenuButtonWebApp(
                        text=self._bot_text(account, "menu"), web_app=WebAppInfo(url=url)
                    ),
                )
                had.add(owner)
            except Exception as e:
                # Owner may have never started the bot
                logger.debug(f"Can't set menu button for {owner}: {e}")

        for former in had - owners:
            try:
                await account.inline.bot.set_chat_menu_button(
                    chat_id=former, menu_button=MenuButtonDefault()
                )
                had.discard(former)
            except Exception as e:
                logger.debug(f"Can't reset menu button for {former}: {e}")

        if had != set(account.db.get(MINIAPP_DB, "menu_button_users", None) or []):
            account.db.set(MINIAPP_DB, "menu_button_users", sorted(had))

    @staticmethod
    def _bot_text(account, key):
        return BOT_TEXTS[_panel_language(account.db) or "en"][key]

    # ---------------------------------------------------------------- auth

    def authorize(self, init_data):
        """Find account, whose bot signed `init_data`, and check that its
        user is an owner. Returns `(account, user_id)` or raises `ApiError`"""
        account, user_id = self._identify(init_data)
        if user_id not in account.owners():
            raise ApiError(403, "You are not an owner of this userbot")

        return account, user_id

    def _identify(self, init_data):
        """Who opened the page: `(account whose bot signed it, user_id)`.
        Says nothing about the rights of the user"""
        for account in self.accounts.values():
            token = account.bot_token
            if not token:
                continue

            try:
                data = safe_parse_webapp_init_data(token, init_data)
            except ValueError:
                continue  # Signed by another bot or forged

            if time.time() - data.auth_date.timestamp() > INIT_DATA_MAX_AGE:
                raise ApiError(401, "Init data expired, reopen the app")

            return account, data.user.id if data.user else None

        raise ApiError(401, "Invalid init data")

    @web.middleware
    async def _auth_middleware(self, request, handler):
        if request.path.startswith("/api/"):
            header = request.headers.get("Authorization", "")
            if not header.startswith("tma "):
                raise ApiError(401, "Open the panel from Telegram")

            request["account"], request["user_id"] = self.authorize(header[4:])

        return await handler(request)

    @web.middleware
    async def _errors_middleware(self, request, handler):
        try:
            return await handler(request)
        except ApiError as e:
            return _json_error(e.status, e.text(_request_language(request)))
        except web.HTTPException as e:
            if not request.path.startswith("/api/") or e.status < 400:
                raise

            return _json_error(e.status, e.reason)
        except Exception as e:
            logger.exception("Mini app request failed")
            if request.path.startswith("/api/"):  # only owners get here
                return _json_error(500, f"{type(e).__name__}: {e}")
            if request.path.startswith("/p/"):
                return web.Response(status=500, headers={**PUBLIC_HEADERS, "Cache-Control": "no-store"})
            return web.Response(status=500)

    # ---------------------------------------------------------------- pages

    async def index(self, request):
        # `t.me/<bot>?startapp=<payload>` always opens the main page. The browser
        # keeps the `#` part with the sign-in data over the redirect
        if match := START_PAYLOAD.fullmatch(request.query.get("tgWebAppStartParam", "")):
            raise web.HTTPFound(f"/p/{match['name']}/{match['path']}", headers={"Cache-Control": "no-store"})

        return web.FileResponse(
            os.path.join(STATIC_DIR, "index.html"),
            headers={"Cache-Control": "no-cache"},
        )

    # ---------------------------------------------------------------- sites of modules

    async def public_page(self, request):
        """File of a module's site, for anyone. The module checks `viewer`"""
        viewer = None
        header = request.headers.get("Authorization", "")
        if header.startswith("tma "):
            try:
                viewer = self._identify(header[4:])[1]
            except ApiError:
                pass  # forged or expired: the same as nobody

        name, path = request.match_info["name"], request.match_info["path"]
        not_found = _public_response(ui.Content(b"Not found", status=404))
        # The path comes decoded (`..%2F` is `../`): a module serving files by
        # it must never get a way out of its folder
        # (`:` is a drive letter on Windows: joining `C:/x` drops the folder)
        if "\\" in path or "\x00" in path or ":" in path or any(
            part in ("", ".", "..") for part in path.split("/")
        ):
            return not_found

        # The module may be loaded in several accounts: the first that knows
        # the path answers
        for account in list(self.accounts.values()):
            module = account.module(name)
            if not callable(getattr(module, "miniapp_public", None)):
                continue
            try:
                content = module.miniapp_public(path, viewer)
                if inspect.isawaitable(content):
                    content = await content
                # Built here too: a bad `Content` fails like the module itself
                response = None if content is None else _public_response(content)
            except Exception:
                # A stranger doesn't get the text of the error
                logger.exception(f"Site of {name} failed")
                response = _public_response(ui.Content(b"", status=500))
            if response is not None:
                return response

        return not_found

    def page_url(self, module, path):
        """Url of a page of the module's site or None while there is no public
        url. With a quick tunnel it changes on every restart (`permanent`)"""
        return f"{self.url}/p/{type(module).__name__}/{path}" if self.url else None

    @property
    def permanent(self):
        """Does the public url stay the same after a restart"""
        return isinstance(self.tunnel, OwnUrl)

    def start_link(self, module, path):
        """`t.me` link to a page of the module's site, None without the inline
        bot. It opens the page as a mini app, so the page knows who opened it,
        and outlives a change of the public url. Opens it right over the chat if
        the panel is the main mini app of the bot, else through a button in the
        bot's chat. `path`: latin letters, digits, `_` and `-`"""
        payload = f"{type(module).__name__}-{path}"
        if len(payload) > MAX_START_PAYLOAD or not START_PAYLOAD.fullmatch(payload):
            raise ValueError(f"Can't make a start link to {path!r}")

        inline = getattr(module, "inline", None)
        username = getattr(inline, "bot_username", None)
        if not username:
            return None

        account = next((a for a in self.accounts.values() if a.inline is inline), None)
        direct = account is not None and self.url and self._main_apps.get(account.user_id) == self.url
        return f"https://t.me/{username}?{'startapp' if direct else 'start'}={payload}"

    def start_page(self, modules, payload):
        """Url for the payload of `start_link`. Raises `LookupError` if it
        isn't a link to a site, returns None while there is no public url"""
        match = START_PAYLOAD.fullmatch(payload)
        module = match and next((m for m in modules if type(m).__name__ == match["name"]), None)
        if not callable(getattr(module, "miniapp_public", None)):
            raise LookupError(payload)

        return self.page_url(module, match["path"])

    # ---------------------------------------------------------------- status

    async def status(self, request):
        account = request["account"]
        build, build_url = utils.get_git_info()
        return web.json_response(
            {
                "account": {
                    "id": account.user_id,
                    "name": account.name,
                    "username": account.username,
                },
                "version": utils.get_version_raw(),
                "build": build[:7],
                "build_url": build_url,
                "uptime": int(time.time() - START_TIME),
                "modules": len(account.modules.modules),
                "python": platform.python_version(),
                "telethon": telethon.__version__,
                "aiogram": aiogram.__version__,
                # For the screen shown during a restart: when the process
                # started, and whether the panel's address survives it
                "started": START_TIME,
                "permanent": self.permanent,
                "bot": getattr(account.inline, "bot_username", None),
                # None: never set, the panel takes the Telegram language
                # and saves it as the userbot's one
                "language": _panel_language(account.db),
            }
        )

    async def language_set(self, request):
        """Set the language of the userbot and the panel at once (same as
        `.setlang`). Kept in the database, not in the browser: the tunnel url
        changes on every restart, so browser storage would be lost"""
        language = (await _body(request)).get("language")
        if language not in LANGUAGES:
            raise ApiError(400, "Language must be one of: {languages}", languages=", ".join(LANGUAGES))

        account = request["account"]
        # The chosen language goes first, other preferences stay as fallbacks
        old = account.db.get(MAIN_DB, "language", None) or []
        preferred = [language] + [code for code in old if _lang(code) != language]
        account.db.set(MAIN_DB, "language", preferred)

        # Applied at once, without a restart: modules share one translator
        babel = next(
            (m.babel for m in account.modules.modules if getattr(m, "babel", None) is not None),
            None,
        )
        if babel is not None:
            babel.set_preferred_languages(preferred)

        # The bot's menu button has a translated title too. A request per
        # owner to the Bot API: the panel doesn't wait for them
        if self.url:
            self._spawn(self._set_menu_button(account, self.url), "menu button update")

        return web.json_response({"ok": True, "language": language, "preferred": preferred})

    async def update_check(self, request):
        def check():
            import git

            from .. import main  # Not at the top: main imports the panel

            repo = git.Repo(os.path.dirname(utils.get_base_dir()))
            repo.remote("origin").fetch(kill_after_timeout=30)
            return [
                {"sha": c.hexsha[:7], "message": c.summary}
                for c in main.commits_behind(repo)
            ]

        try:
            commits = await utils.run_sync(check)
        except Exception as e:
            if utils.git_no_access(e):
                raise ApiError(502, NO_REPO_ACCESS)
            raise
        return web.json_response({"behind": len(commits), "commits": commits[:20]})

    async def _run_updater(self, account, text, action):
        """Restart / update reuses Updater module: it reports result to the
        message in Saved Messages after restart"""
        updater = account.module("UpdaterMod")
        if updater is None:
            raise ApiError(404, "Updater module is not loaded")

        msg = await account.client.send_message("me", text)

        async def later():
            # Let the HTTP response go out before the process is restarted
            await asyncio.sleep(0.5)
            await getattr(updater, action)(msg)

        self._spawn(later(), action)
        return web.json_response({"ok": True})

    async def restart(self, request):
        account = request["account"]
        return await self._run_updater(account, self._bot_text(account, "restarting"), "restart_common")

    async def update(self, request):
        account = request["account"]
        return await self._run_updater(account, self._bot_text(account, "updating"), "updatecmd")

    # ---------------------------------------------------------------- modules

    def _find_module(self, account, name):
        for module in account.modules.modules:
            if name in (getattr(module, "name", None), module.__class__.__name__):
                return module

        raise ApiError(404, "Module {name} not found", name=name)

    async def modules_list(self, request):
        account = request["account"]
        result = []
        for module in account.modules.modules:
            config = getattr(module, "config", None)
            result.append(
                {
                    "name": getattr(module, "name", module.__class__.__name__),
                    "class": module.__class__.__name__,
                    "doc": inspect.getdoc(module) or "",
                    "commands": [
                        {"name": name, "doc": _doc(func)}
                        for name, func in sorted(getattr(module, "commands", {}).items())
                    ],
                    "config": len(config) if config else 0,
                    "page": callable(getattr(module, "miniapp_page", None)),
                    # Unload is refused for it, see `module_unload`
                    "locked": module.__class__.__name__ in LOCKED_MODULES,
                    # Shipped with the userbot: loaded again on every start,
                    # so unloading it lasts only until a restart
                    "core": getattr(module, "__origin__", None) == "<file>",
                    # An emoji may take several code points (👨‍👩‍👧‍👦 is 7):
                    # the limit only stops garbage, the icon box clips the rest
                    "icon": str(getattr(module, "miniapp_icon", "") or "")[:16],
                }
            )

        # One list in the panel: built-in and installed modules mixed, by name
        result.sort(key=lambda m: m["name"].lower())
        prefix = account.db.get(MAIN_DB, "command_prefix", False) or "."
        return web.json_response({"modules": result, "prefix": prefix})

    @staticmethod
    def _loader(account):
        loader_mod = account.module("LoaderMod")
        if loader_mod is None:
            raise ApiError(404, "Loader module is not loaded")

        return loader_mod

    async def module_install(self, request):
        account = request["account"]
        source = str((await _body(request)).get("source", "")).strip()
        if not utils.is_url(source):
            raise ApiError(400, "Enter a link to a module file")

        before = {m.__class__.__name__ for m in account.modules.modules}
        if not await self._loader(account).install(source):
            raise ApiError(400, "Can't install {source}, check logs", source=source)

        added = [
            getattr(m, "name", m.__class__.__name__)
            for m in account.modules.modules
            if m.__class__.__name__ not in before
        ]
        return web.json_response({"ok": True, "installed": added})

    async def module_unload(self, request):
        account = request["account"]
        name = str((await _body(request)).get("name", "")).strip()
        if not name:
            raise ApiError(400, "Module name is required")

        # The same names as `LoaderMod.unload` matches
        for module in account.modules.modules:
            if (
                module.__class__.__name__ in LOCKED_MODULES
                and {name, name.capitalize()} & {getattr(module, "name", None), module.__class__.__name__}
            ):
                # Not 403: that is "no access to the panel" for the client
                raise ApiError(
                    409,
                    "{name} can't be unloaded from the panel: without it nothing could restart, update or install modules",
                    name=getattr(module, "name", module.__class__.__name__),
                )

        if not self._loader(account).unload(name):
            raise ApiError(404, "Module {name} not found", name=name)

        return web.json_response({"ok": True})

    async def config_get(self, request):
        module = self._find_module(request["account"], request.match_info["name"])
        config = getattr(module, "config", None) or {}

        options = []
        for key in config:
            try:
                doc = config.getdoc(key)
            except Exception:
                doc = ""

            options.append(self._option(config, key, str(doc or "")))

        return web.json_response({"module": request.match_info["name"], "options": options})

    @staticmethod
    def _option(config, key, doc=None):
        value, default = config[key], config.getdef(key)
        option = {
            "key": key,
            "kind": _kind(default, value),
            "value": _show(value),
            "default": _show(default),
            # None is shown as "not set": "None" in `value` may be a string
            "unset": value is None,
            "default_unset": default is None,
        }
        if doc is not None:
            option["doc"] = doc

        return option

    async def config_set(self, request):
        account = request["account"]
        module = self._find_module(account, request.match_info["name"])
        body = await _body(request)
        key = body.get("key")
        value = body.get("value")

        if not getattr(module, "config", None) or not isinstance(key, str) or key not in module.config:
            raise ApiError(404, "Option {key} not found", key=key)

        if value is not None and not isinstance(value, str):
            raise ApiError(400, "Value must be a string or null")

        kind = "raw" if body.get("raw") else _kind(module.config.getdef(key), module.config[key])
        if value is not None:
            if kind == "str":
                # `set_config_value` parses literals: keep "123" a string
                value = repr(value)
            elif kind in ("bool", "int", "float"):
                try:
                    parsed = ast.literal_eval(value.strip())
                except (ValueError, SyntaxError):
                    parsed = None

                expected = {"bool": (bool,), "int": (int,), "float": (int, float)}[kind]
                if type(parsed) not in expected:
                    raise ApiError(
                        400,
                        {"bool": "Value must be True or False",
                         "int": "Enter a whole number",
                         "float": "Enter a number"}[kind],
                    )

                if kind == "float":
                    # "2" would be saved as an int, and the option would stop
                    # being a number field (`_kind`)
                    value = repr(float(parsed))

        account.modules.set_config_value(module, key, value, account.db)
        return web.json_response({"ok": True, **self._option(module.config, key)})

    # ---------------------------------------------------------------- module pages

    def _page_module(self, request):
        module = self._find_module(request["account"], request.match_info["name"])
        if not callable(getattr(module, "miniapp_page", None)):
            raise ApiError(404, "This module has no page in the panel")

        return module

    async def page_get(self, request):
        sections = await ui.render(self._page_module(request))
        return web.json_response({"sections": ui.public(sections)})

    async def page_action(self, request):
        module = self._page_module(request)
        body = await _body(request)

        # The page is rendered again, so callbacks see the current state
        # (they are closures made by `miniapp_page`, nothing else holds them)
        widget = ui.find(await ui.render(module), body.get("id"))
        if widget is None:
            raise ApiError(404, "This control is gone, the page was refreshed")

        try:
            message = await ui.call(widget, ui.coerce(widget, body.get("value")))
        except ui.UIError as e:
            raise self._ui_error(e)

        sections = await ui.render(module)
        return web.json_response({"ok": True, "message": message, "sections": ui.public(sections)})

    async def page_image(self, request):
        """Picture of an `ui.image` widget, loaded after the page itself"""
        sections = await ui.render(self._page_module(request))
        try:
            found = await ui.load_image(sections, request.query.get("id"))
        except ui.UIError as e:
            raise self._ui_error(e)

        if found is None:
            raise ApiError(404, "This control is gone, the page was refreshed")

        return web.Response(
            body=found[0],
            content_type=found[1],
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    @staticmethod
    def _ui_error(e):
        # Templates of `ui` get translated, ready texts of modules pass as is
        return ApiError(400, e.template, **e.params) if e.template else ApiError(400, "Can't do it")

    # ---------------------------------------------------------------- logs

    async def logs(self, request):
        handler = log.get_memory_handler()
        if handler is None:
            return web.json_response({"lines": []})

        level = logging.getLevelName(request.query.get("level", "INFO").upper())
        if not isinstance(level, int):
            raise ApiError(400, "Unknown log level")

        try:
            limit = max(1, min(int(request.query.get("limit", 300)), 2500))
        except ValueError:
            raise ApiError(400, "Bad limit")

        # `since`: only records newer than the last one the panel has
        # (its `time`), so a refresh doesn't send the whole log again
        try:
            since = float(request.query.get("since", 0))
        except ValueError:
            raise ApiError(400, "Bad request")

        # `dump()` is already in order: handled records, then newer ones
        records = [
            r for r in handler.dump() if r.levelno >= level and r.created > since
        ][-limit:]

        return web.json_response(
            {
                "lines": [
                    {
                        "time": r.created,
                        "level": r.levelname,
                        "text": handler.format_record(r),
                    }
                    for r in records
                ]
            }
        )

    async def logs_clear(self, request):
        handler = log.get_memory_handler()
        if handler is not None:
            handler.clear()
        return web.json_response({"ok": True})
