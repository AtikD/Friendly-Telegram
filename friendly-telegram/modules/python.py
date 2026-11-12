"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
"""

import logging
import telethon
from meval import meval
from .. import loader, utils, main
from ..miniapp import ui
from traceback import format_exc
import itertools
from types import ModuleType
from telethon.tl.types import Message
from aiogram.types import CallbackQuery

logger = logging.getLogger(__name__)


class FakeDbException(Exception):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


class FakeDb:
    def __getattr__(self, *args, **kwargs):
        raise FakeDbException("Database read-write permission required")


@loader.tds
class PythonMod(loader.Module):
    """Evaluates python code"""

    strings = {
        "name": "Python",
        "eval": "<b>🎬 Code:</b>\n<code>{}</code>\n<b>🪄 Result:</b>\n<code>{}</code>",
        "err": "<b>🎬 Code:</b>\n<code>{}</code>\n\n<b>🚫 Error:</b>\n<code>{}</code>",
        "db_permission": (
            "⚠️ <b>Do not use </b><code>db.set</code><b>,"
            "</b><code>db.get</code><b> and other db operations."
            "You have core modules to control anything you want</b>\n\n"
            "<i>Theses commands may <b><u>crash</u></b> your userbot "
            "or even make it <b><u>unusable</u></b>!</i>\n\n"
            "<i>If you issue any errors after allowing this option "
            "<b><u>you will not get any help in support chat</u></b>!</i>"
        ),
        "p_title": "Run Python",
        "p_code": "Code",
        "p_run": "Run",
        "p_note": "Like .e: c / client is the client, self is this module. message and reply are None here",
        "p_result": "Result",
        "p_error": "Error",
        "p_done": "Done",
        "p_failed": "Finished with an error",
        "p_db": "Access to db",
        "p_db_doc": "Lets code read and change the database. Wrong changes can break the userbot",
        "p_db_needed": "The code uses db: turn on Access to db below",
    }

    strings_ru = {
        "p_title": "Выполнить Python",
        "p_code": "Код",
        "p_run": "Выполнить",
        "p_note": "Как .e: c / client — клиент, self — этот модуль. message и reply здесь равны None",
        "p_result": "Результат",
        "p_error": "Ошибка",
        "p_done": "Готово",
        "p_failed": "Завершилось с ошибкой",
        "p_db": "Доступ к db",
        "p_db_doc": "Разрешает коду читать и менять базу. Неверные изменения могут сломать юзербот",
        "p_db_needed": "Код обращается к db: включите «Доступ к db» ниже",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🐍"
    _p_code = ""
    _p_output = None  # (ok, text) of the last run

    def miniapp_page(self) -> list:
        s = self.strings
        output = self._p_output
        return [
            ui.section(
                ui.input("code", s("p_code"), self._p_code, self._p_run, kind="multiline",
                         placeholder="await c.get_me()", submit=s("p_run")),
                ui.text(s("p_result") if output[0] else s("p_error"), hint=True) if output else None,
                ui.text(output[1], mono=True) if output else None,
                title=s("p_title"),
                note=s("p_note"),
            ),
            ui.section(
                ui.toggle("db_eval", s("p_db"), self._db.get(main.__name__, "enable_db_eval", False),
                          self._p_db, doc=s("p_db_doc")),
            ),
        ]

    def _p_attrs(self) -> dict:
        """Same names as in .e, without the message"""
        return {
            **self.get_sub(telethon.tl.types),
            **self.get_sub(telethon.tl.functions),
            "message": None,
            "m": None,
            "event": None,
            "reply": None,
            "r": None,
            "chat": None,
            "client": self._client,
            "c": self._client,
            "telethon": telethon,
            "utils": utils,
            "main": main,
            "f": telethon.tl.functions,
            "loader": loader,
            "lookup": self.lookup,
            "self": self,
            "db": self._db if self._db.get(main.__name__, "enable_db_eval", False) else FakeDb(),
        }

    async def _p_run(self, code: str) -> str:
        self._p_code = code
        phone = str(getattr(self._client, "phone", "") or "")
        try:
            result, ok = str(await meval(code, globals(), **self._p_attrs())), True
        except FakeDbException:
            raise ui.UIError(self.strings("p_db_needed"))
        except Exception:
            result, ok = format_exc(), False

        if phone:
            result = result.replace(phone, "📵")
        self._p_output = (ok, result[:4000])
        return self.strings("p_done" if ok else "p_failed")

    def _p_db(self, value: bool) -> None:
        self._db.set(main.__name__, "enable_db_eval", value)

    async def client_ready(self, client, db):
        self._client = client
        self._db = db

    def lookup(self, modname: str):
        return next(
            (
                mod
                for mod in self.allmodules.modules
                if mod.name.lower() == modname.lower()
            ),
            False,
        )

    @loader.owner
    async def evalcmd(self, message: Message) -> None:
        """Alias for .e command"""
        await self.ecmd(message)

    async def inline__close(self, call: CallbackQuery) -> None:
        await call.answer("Operation cancelled")
        await call.delete()

    async def inline__allow(self, call: CallbackQuery) -> None:
        await call.answer("Now you can access db through .e command", show_alert=True)
        self._db.set(main.__name__, "enable_db_eval", True)
        await call.delete()

    @loader.owner
    async def ecmd(self, message: Message) -> None:
        """Evaluates python code"""
        phone = self._client.phone
        ret = self.strings("eval", message)
        try:
            it = await meval(
                utils.get_args_raw(message), globals(), **await self.getattrs(message)
            )
        except FakeDbException:
            await self.inline.form(
                self.strings("db_permission"),
                message=message,
                reply_markup=[
                    [
                        {
                            "text": "✅ Allow",
                            "callback": self.inline__allow,
                        },
                        {"text": "🚫 Cancel", "callback": self.inline__close},
                    ]
                ],
            )
            return
        except Exception:
            exc = format_exc().replace(phone, "📵")
            await utils.answer(
                message,
                self.strings("err", message).format(
                    utils.escape_html(utils.get_args_raw(message)),
                    utils.escape_html(exc),
                ),
            )

            return
        ret = ret.format(
            utils.escape_html(utils.get_args_raw(message)), utils.escape_html(it)
        )
        ret = ret.replace(str(phone), "📵")
        await utils.answer(message, ret)

    async def getattrs(self, message):
        reply = await message.get_reply_message()
        return {
            **{
                "message": message,
                "client": self._client,
                "reply": reply,
                "r": reply,
                **self.get_sub(telethon.tl.types),
                **self.get_sub(telethon.tl.functions),
                "event": message,
                "chat": message.to_id,
                "telethon": telethon,
                "utils": utils,
                "main": main,
                "f": telethon.tl.functions,
                "c": self._client,
                "m": message,
                "loader": loader,
                "lookup": self.lookup,
                "self": self,
            },
            **(
                {
                    "db": self._db,
                }
                if self._db.get(main.__name__, "enable_db_eval", False)
                else {
                    "db": FakeDb(),
                }
            ),
        }

    def get_sub(self, it, _depth: int = 1) -> dict:
        """Get all callable capitalised objects in an object recursively, ignoring _*"""
        return {
            **dict(
                filter(
                    lambda x: x[0][0] != "_"
                    and x[0][0].upper() == x[0][0]
                    and callable(x[1]),
                    it.__dict__.items(),
                )
            ),
            **dict(
                itertools.chain.from_iterable(
                    [
                        self.get_sub(y[1], _depth + 1).items()
                        for y in filter(
                            lambda x: x[0][0] != "_"
                            and isinstance(x[1], ModuleType)
                            and x[1] != it
                            and x[1].__package__.rsplit(".", _depth)[0]
                            == "telethon.tl",
                            it.__dict__.items(),
                        )
                    ]
                )
            ),
        }
