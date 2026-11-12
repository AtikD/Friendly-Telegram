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

"""Telegram Mini App: control panel of the userbot inside its inline bot

The server listens only on 127.0.0.1, the public HTTPS url is given by
Cloudflare quick tunnel. Static files are public, but every `/api/` request
must carry Telegram `initData` (header `Authorization: tma <initData>`):
it is signed with the token of the userbot's bot, so it can't be forged.
Only owners of the userbot get access.
"""

import asyncio
import inspect
import logging
import os
import platform
import time
from dataclasses import dataclass, field

import aiogram
import telethon
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    WebAppInfo,
)
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web

from .. import log, utils
from .tunnel import CloudflareTunnel

logger = logging.getLogger(__name__)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
START_TIME = time.time()
# initData is regenerated every time the mini app is opened
INIT_DATA_MAX_AGE = 24 * 60 * 60
MENU_BUTTON_TEXT = "Panel"


@dataclass
class Account:
    """Userbot account, controlled by the mini app"""

    client: object
    modules: object
    db: object
    user_id: int
    name: str
    username: str = None
    extra_owners: list = field(default_factory=list)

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
        return [self.user_id, *sudo_owners, *self.extra_owners]

    def module(self, class_name):
        return next(
            (m for m in self.modules.modules if m.__class__.__name__ == class_name),
            None,
        )


def _show(value):
    """Config value as editable text"""
    return value if isinstance(value, str) else repr(value)


def _doc(func):
    return "\n".join(
        line
        for line in (inspect.getdoc(func) or "").splitlines()
        if not line.strip().startswith("@")
    )


def _json_error(status, message):
    return web.json_response({"error": message}, status=status)


class MiniApp:
    def __init__(self, port, tunnel=None):
        self.port = port
        self.accounts = {}
        self.tunnel = tunnel or CloudflareTunnel(port, self._on_url)
        self._runner = None

        self.app = web.Application(middlewares=[self._errors_middleware, self._auth_middleware])
        self.app.router.add_get("/", self.index)
        self.app.router.add_static("/static/", STATIC_DIR)
        self.app.router.add_get("/api/status", self.status)
        self.app.router.add_post("/api/restart", self.restart)
        self.app.router.add_post("/api/update", self.update)
        self.app.router.add_post("/api/update/check", self.update_check)
        self.app.router.add_get("/api/modules", self.modules_list)
        self.app.router.add_post("/api/modules/install", self.module_install)
        self.app.router.add_post("/api/modules/unload", self.module_unload)
        self.app.router.add_get("/api/modules/{name}/config", self.config_get)
        self.app.router.add_post("/api/modules/{name}/config", self.config_set)
        self.app.router.add_get("/api/logs", self.logs)

    @property
    def url(self):
        return self.tunnel.url

    # ---------------------------------------------------------------- lifecycle

    async def start(self):
        self._runner = web.AppRunner(self.app, access_log=None)
        await self._runner.setup()
        # Only local access: the outside world reaches it through the tunnel
        await web.TCPSite(self._runner, "127.0.0.1", self.port).start()
        logger.info(f"Mini app server is listening on 127.0.0.1:{self.port}")
        self.tunnel.start()

    async def stop(self):
        await self.tunnel.stop()
        if self._runner is not None:
            await self._runner.cleanup()

    async def register(self, client, modules, db):
        """Add (or replace after soft restart) account to the panel"""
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

        if self.url:
            await self._set_menu_button(account, self.url)

    # ---------------------------------------------------------------- bot side

    async def _on_url(self, url):
        for account in list(self.accounts.values()):
            await self._set_menu_button(account, url)

    async def _set_menu_button(self, account, url):
        """Show `Panel` button in the menu of the bot chat for every owner"""
        if account.bot_token is None:
            return

        for owner in set(account.owners()):
            try:
                await account.inline.bot.set_chat_menu_button(
                    chat_id=owner,
                    menu_button=MenuButtonWebApp(
                        text=MENU_BUTTON_TEXT, web_app=WebAppInfo(url=url)
                    ),
                )
            except Exception as e:
                # Owner may have never started the bot
                logger.debug(f"Can't set menu button for {owner}: {e}")

    async def send_button(self, account, user_id):
        """Send message with button, which opens the mini app, from the bot"""
        if not self.url:
            raise RuntimeError("Mini app has no public url yet")

        await account.inline.bot.send_message(
            chat_id=user_id,
            text="🎛 <b>Userbot control panel</b>",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Open panel", web_app=WebAppInfo(url=self.url)
                        )
                    ]
                ]
            ),
        )

    # ---------------------------------------------------------------- auth

    def authorize(self, init_data):
        """Find account, whose bot signed `init_data`, and check that its
        user is an owner. Returns `(account, user_id)` or raises `HTTPException`"""
        for account in self.accounts.values():
            token = account.bot_token
            if not token:
                continue

            try:
                data = safe_parse_webapp_init_data(token, init_data)
            except ValueError:
                continue  # Signed by another bot or forged

            if time.time() - data.auth_date.timestamp() > INIT_DATA_MAX_AGE:
                raise web.HTTPUnauthorized(reason="Init data expired, reopen the app")

            if data.user is None or data.user.id not in account.owners():
                raise web.HTTPForbidden(reason="You are not an owner of this userbot")

            return account, data.user.id

        raise web.HTTPUnauthorized(reason="Invalid init data")

    @web.middleware
    async def _auth_middleware(self, request, handler):
        if request.path.startswith("/api/"):
            header = request.headers.get("Authorization", "")
            if not header.startswith("tma "):
                raise web.HTTPUnauthorized(reason="Open the panel from Telegram")

            request["account"], request["user_id"] = self.authorize(header[4:])

        return await handler(request)

    @web.middleware
    async def _errors_middleware(self, request, handler):
        try:
            return await handler(request)
        except web.HTTPException as e:
            if not request.path.startswith("/api/") or e.status < 400:
                raise

            return _json_error(e.status, e.reason)
        except Exception as e:
            logger.exception("Mini app request failed")
            return _json_error(500, f"{type(e).__name__}: {e}")

    # ---------------------------------------------------------------- pages

    async def index(self, request):
        return web.FileResponse(
            os.path.join(STATIC_DIR, "index.html"),
            headers={"Cache-Control": "no-cache"},
        )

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
                "platform": utils.get_platform_name(),
                "python": platform.python_version(),
                "telethon": telethon.__version__,
                "aiogram": aiogram.__version__,
                "bot": getattr(account.inline, "bot_username", None),
            }
        )

    async def update_check(self, request):
        def check():
            import git

            repo = git.Repo(os.path.dirname(utils.get_base_dir()))
            repo.remote("origin").fetch()
            branch = repo.active_branch.name
            return [
                {"sha": c.hexsha[:7], "message": c.summary}
                for c in repo.iter_commits(f"HEAD..origin/{branch}")
            ]

        commits = await utils.run_sync(check)
        return web.json_response({"behind": len(commits), "commits": commits[:20]})

    async def _run_updater(self, account, text, action):
        """Restart / update reuses Updater module: it reports result to the
        message in Saved Messages after restart"""
        updater = account.module("UpdaterMod")
        if updater is None:
            raise web.HTTPNotFound(reason="Updater module is not loaded")

        msg = await account.client.send_message("me", text)

        async def later():
            # Let the HTTP response go out before the process is restarted
            await asyncio.sleep(0.5)
            try:
                await getattr(updater, action)(msg)
            except Exception:
                logger.exception(f"Mini app {action} failed")

        asyncio.ensure_future(later())
        return web.json_response({"ok": True})

    async def restart(self, request):
        return await self._run_updater(
            request["account"], "🔄 <b>Restarting from the panel...</b>", "restart_common"
        )

    async def update(self, request):
        return await self._run_updater(
            request["account"], "🔄 <b>Updating from the panel...</b>", "updatecmd"
        )

    # ---------------------------------------------------------------- modules

    def _find_module(self, account, name):
        for module in account.modules.modules:
            if name in (getattr(module, "name", None), module.__class__.__name__):
                return module

        raise web.HTTPNotFound(reason=f"Module {name} not found")

    async def modules_list(self, request):
        account = request["account"]
        result = []
        for module in account.modules.modules:
            config = getattr(module, "config", None)
            result.append(
                {
                    "name": getattr(module, "name", module.__class__.__name__),
                    "class": module.__class__.__name__,
                    "core": getattr(module, "__origin__", None) == "<file>",
                    "doc": inspect.getdoc(module) or "",
                    "commands": [
                        {"name": name, "doc": _doc(func)}
                        for name, func in sorted(getattr(module, "commands", {}).items())
                    ],
                    "config": len(config) if config else 0,
                }
            )

        result.sort(key=lambda m: (not m["core"], m["name"].lower()))
        prefix = account.db.get("friendly-telegram.main", "command_prefix", False) or "."
        return web.json_response({"modules": result, "prefix": prefix})

    @staticmethod
    def _loader(account):
        loader_mod = account.module("LoaderMod")
        if loader_mod is None:
            raise web.HTTPNotFound(reason="Loader module is not loaded")

        return loader_mod

    async def module_install(self, request):
        account = request["account"]
        source = str((await request.json()).get("source", "")).strip()
        if not source:
            raise web.HTTPBadRequest(reason="Module name or url is required")

        before = {m.__class__.__name__ for m in account.modules.modules}
        if not await self._loader(account).install(source):
            raise web.HTTPBadRequest(reason=f"Can't install {source}, check logs")

        added = [
            getattr(m, "name", m.__class__.__name__)
            for m in account.modules.modules
            if m.__class__.__name__ not in before
        ]
        return web.json_response({"ok": True, "installed": added})

    async def module_unload(self, request):
        account = request["account"]
        name = str((await request.json()).get("name", "")).strip()
        if not name:
            raise web.HTTPBadRequest(reason="Module name is required")

        if not self._loader(account).unload(name):
            raise web.HTTPNotFound(reason=f"Module {name} not found")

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

            options.append(
                {
                    "key": key,
                    "value": _show(config[key]),
                    "default": _show(config.getdef(key)),
                    "doc": str(doc or ""),
                }
            )

        return web.json_response({"module": request.match_info["name"], "options": options})

    async def config_set(self, request):
        account = request["account"]
        module = self._find_module(account, request.match_info["name"])
        body = await request.json()
        key = body.get("key")
        value = body.get("value")

        if not getattr(module, "config", None) or key not in module.config:
            raise web.HTTPNotFound(reason=f"Option {key} not found")

        if value is not None and not isinstance(value, str):
            raise web.HTTPBadRequest(reason="Value must be a string or null")

        new = account.modules.set_config_value(module, key, value, account.db)
        return web.json_response({"ok": True, "value": _show(new)})

    # ---------------------------------------------------------------- logs

    async def logs(self, request):
        handler = log.get_memory_handler()
        if handler is None:
            return web.json_response({"lines": []})

        level = logging.getLevelName(request.query.get("level", "INFO").upper())
        if not isinstance(level, int):
            raise web.HTTPBadRequest(reason="Unknown log level")

        try:
            limit = max(1, min(int(request.query.get("limit", 300)), 2500))
        except ValueError:
            raise web.HTTPBadRequest(reason="Bad limit")

        records = sorted(
            (r for r in handler.dump() if r.levelno >= level),
            key=lambda r: r.created,
        )[-limit:]

        return web.json_response(
            {
                "lines": [
                    {
                        "time": r.created,
                        "level": r.levelname,
                        "logger": r.name,
                        "text": handler.target.format(r),
                    }
                    for r in records
                ]
            }
        )
