"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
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
    """Code used `db` while `enable_db_eval` is off"""


class FakeDb:
    """Stands for `db` in evaluated code while `enable_db_eval` is off.

    Only a guard against careless edits (`db.set` from a snippet found
    somewhere), not protection: evaluated code runs as the owner and can
    reach the database anyway (`self._db`, `self.allmodules`, `main`)"""

    def __getattr__(self, *args, **kwargs):
        raise FakeDbException("Turn on access to db first (.e asks for it)")


@loader.tds
class PythonMod(loader.Module):
    """Evaluates python code"""

    strings = {
        "name": "Python",
        "eval": "<b>🎬 Code:</b>\n<code>{}</code>\n<b>🪄 Result:</b>\n<code>{}</code>",
        "err": "<b>🎬 Code:</b>\n<code>{}</code>\n\n<b>🚫 Error:</b>\n<code>{}</code>",
        "db_permission": (
            "⚠️ <b>The code uses </b><code>db</code><b>. "
            "Core modules already control everything you need</b>\n\n"
            "<i>Wrong changes to the database may <b><u>crash</u></b> your userbot "
            "or even make it <b><u>unusable</u></b>!</i>"
        ),
        "btn_allow": "✅ Allow",
        "btn_cancel": "🚫 Cancel",
        "cancelled": "Operation cancelled",
        "db_allowed": "Now the code of the e command can use db",
        "p_title": "Run Python",
        "p_code": "Code",
        "p_run": "Run",
        "p_note": "Like .e: c / client is the client, self is this module. message and reply are None here",
        "p_result": "Result",
        "p_error": "Error",
        "p_done": "Done",
        "p_failed": "Finished with an error",
        "p_db": "Access to db",
        "p_db_doc": (
            "Gives code the db name. Off, it guards against a careless db.set, "
            "but isn't protection: the code runs as you. Wrong changes can break the userbot"
        ),
        "p_db_needed": "The code uses db: turn on Access to db below",
    }

    strings_ru = {
        "_cls_doc": "Выполнение кода на Python",
        "_cmd_doc_e": "<код> - Выполнить код на Python",
        "_cmd_doc_eval": "<код> - То же, что .e",
        "btn_allow": "✅ Разрешить",
        "btn_cancel": "🚫 Отмена",
        "cancelled": "Отменено",
        "db_allowed": "Теперь код команды e может использовать db",
        "p_title": "Выполнить Python",
        "p_code": "Код",
        "p_run": "Выполнить",
        "p_note": "Как .e: c / client — клиент, self — этот модуль. message и reply здесь равны None",
        "p_result": "Результат",
        "p_error": "Ошибка",
        "p_done": "Готово",
        "p_failed": "Завершилось с ошибкой",
        "p_db": "Доступ к db",
        "p_db_doc": (
            "Даёт коду имя db. Выключенный, он страхует от случайного db.set, но не защищает: "
            "код выполняется от вашего имени. Неверные изменения могут сломать юзербот"
        ),
        "p_db_needed": "Код обращается к db: включите «Доступ к db» ниже",
        "db_permission": (
            "⚠️ <b>Код обращается к </b><code>db</code><b>. "
            "Всё нужное уже настраивается встроенными модулями</b>\n\n"
            "<i>Неверные изменения базы могут <b><u>сломать</u></b> юзербот "
            "или сделать его <b><u>непригодным</u></b>!</i>"
        ),
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🐍"
    _p_code = ""
    _p_output = None  # (ok, text) of the last run
    _tl_cache = None  # see `_tl_names`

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

    def _tl_names(self) -> dict:
        """Classes of telethon.tl.types and .functions, collected once per process"""
        if PythonMod._tl_cache is None:
            PythonMod._tl_cache = {
                **self.get_sub(telethon.tl.types),
                **self.get_sub(telethon.tl.functions),
            }
        return PythonMod._tl_cache

    def _eval_globals(self, message=None, reply=None) -> dict:
        """Names for code of .e and of the page (there message and reply are None)"""
        return {
            **self._tl_names(),
            "message": message,
            "m": message,
            "event": message,
            "reply": reply,
            "r": reply,
            "chat": message.to_id if message is not None else None,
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

    def _hide_phone(self, text: str) -> str:
        """Mask the account's phone number in eval output (the client may have none)"""
        # Telegram gives the digits only (`phone='7999...'`), people write a plus
        phone = self._phone
        return text.replace("+" + phone, "📵").replace(phone, "📵") if phone else text

    async def _p_run(self, code: str) -> str:
        self._p_code = code
        try:
            result, ok = str(await meval(code, globals(), **self._eval_globals())), True
        except FakeDbException:
            raise ui.UIError(self.strings("p_db_needed"))
        except Exception:
            result, ok = format_exc(), False

        self._p_output = (ok, self._hide_phone(result)[:4000])
        return self.strings("p_done" if ok else "p_failed")

    def _p_db(self, value: bool) -> None:
        self._db.set(main.__name__, "enable_db_eval", value)

    _phone = ""

    async def client_ready(self, client, db):
        self._client = client
        self._db = db
        # The real number of the account, not what was typed at the login
        me = await client.get_me()
        self._phone = "".join(filter(str.isdigit, getattr(me, "phone", None) or ""))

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
        await call.answer(self.strings("cancelled"))
        await call.delete()

    async def inline__allow(self, call: CallbackQuery) -> None:
        await call.answer(self.strings("db_allowed"), show_alert=True)
        self._db.set(main.__name__, "enable_db_eval", True)
        await call.delete()

    @loader.owner
    async def ecmd(self, message: Message) -> None:
        """Evaluates python code"""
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
                            "text": self.strings("btn_allow"),
                            "callback": self.inline__allow,
                        },
                        {"text": self.strings("btn_cancel"), "callback": self.inline__close},
                    ]
                ],
            )
            return
        except Exception:
            exc = self._hide_phone(format_exc())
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
        ret = self._hide_phone(ret)
        await utils.answer(message, ret)

    async def getattrs(self, message):
        return self._eval_globals(message, await message.get_reply_message())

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
