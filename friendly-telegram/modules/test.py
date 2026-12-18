"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
"""

import time

import logging
from io import BytesIO

from .. import loader, log, utils
from ..miniapp import ui
from telethon.tl.functions.updates import GetStateRequest

from typing import Union
from telethon.tl.types import Message


import aiogram

logger = logging.getLogger(__name__)


@loader.tds
class TestMod(loader.Module):
    """Perform operations based on userbot self-testing"""

    strings = {
        "name": "Tester",
        "set_loglevel": "🚫 <b>Please specify verbosity as an integer or string</b>",
        "no_logs": "ℹ️ <b>You don't have any logs at verbosity {}.</b>",
        "logs_filename": "geektg-logs.txt",
        "logs_caption": "🗞 GeekTG logs with verbosity {}",
        "suspend_invalid_time": "🚫 <b>Invalid time to suspend</b>",
        "suspended": "🥶 <b>Bot suspended for</b> <code>{}</code> <b>seconds</b>",
        "results_ping": "⏱ <b>Ping:</b> <code>{}</code> <b>ms</b>",
        "btn_all": "👁 All",
        "btn_cancel": "🚫 Cancel",
        "btn_send_anyway": "📤 Send anyway",
        "ping_checking": "<code>Ping checking...</code>",
        "confidential": (
            "⚠️ <b>Log level </b><code>{}</code><b> "
            "may reveal your confidential info, be careful</b>"
        ),
        "confidential_text": (
            "⚠️ <b>Log level </b><code>{0}</code><b> "
            "may reveal your confidential info, be careful</b>\n"
            "<b>Type </b>"
            "<code>.logs {0} force_insecure</code>"
            "<b> to ignore this warning</b>"
        ),
        "choose_loglevel": "💁‍♂️ <b>Choose log level</b>",
        "p_title": "Self-test",
        "p_ping": "Ping Telegram",
        "p_pong": "Ping: {} ms",
        "p_note": "Logs are on the Logs tab. .suspend is not here: it freezes the whole userbot, the panel too",
    }

    strings_ru = {
        "_cls_doc": "Логи и проверка юзербота",
        "_cmd_doc_dump": "<ответ> - Показать сообщение как объект Telethon",
        "_cmd_doc_logs": "<уровень> - Прислать логи\nНа уровнях ниже WARNING в них могут быть личные данные",
        "_cmd_doc_suspend": "<секунды> - Приостановить юзербота",
        "_cmd_doc_ping": "Проверить скорость ответа",
        "results_ping": "⏱ <b>Пинг:</b> <code>{}</code> <b>мс</b>",
        "suspended": "🥶 <b>Бот приостановлен на</b> <code>{}</code> <b>секунд</b>",
        "set_loglevel": "🚫 <b>Укажите уровень логов числом или словом</b>",
        "no_logs": "ℹ️ <b>На уровне {} логов нет.</b>",
        "logs_caption": "🗞 Логи GeekTG, уровень {}",
        "suspend_invalid_time": "🚫 <b>Неверное время приостановки</b>",
        "btn_all": "👁 Все",
        "btn_cancel": "🚫 Отмена",
        "btn_send_anyway": "📤 Всё равно прислать",
        "ping_checking": "<code>Проверяю пинг...</code>",
        "confidential": (
            "⚠️ <b>На уровне </b><code>{}</code><b> "
            "в логах могут быть личные данные, будьте осторожны</b>"
        ),
        "confidential_text": (
            "⚠️ <b>На уровне </b><code>{0}</code><b> "
            "в логах могут быть личные данные, будьте осторожны</b>\n"
            "<b>Чтобы всё равно получить их, отправьте </b>"
            "<code>.logs {0} force_insecure</code>"
        ),
        "choose_loglevel": "💁‍♂️ <b>Выберите уровень логов</b>",
        "p_title": "Самопроверка",
        "p_ping": "Пинг до Telegram",
        "p_pong": "Пинг: {} мс",
        "p_note": "Логи — на вкладке «Логи». .suspend здесь нет: он замораживает весь юзербот, вместе с панелью",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🧪"

    def miniapp_page(self) -> list:
        return [
            ui.section(
                ui.button("ping", self.strings("p_ping"), self._p_ping, style="primary"),
                title=self.strings("p_title"),
                note=self.strings("p_note"),
            )
        ]

    async def _p_ping(self) -> str:
        # A light request: round trip to the Telegram server of the account
        start = time.perf_counter()
        await self._client(GetStateRequest())
        return self.strings("p_pong").format(round((time.perf_counter() - start) * 1000, 1))

    @staticmethod
    async def dumpcmd(message: Message) -> None:
        """Use in reply to get a dump of a message"""
        if not message.is_reply:
            return

        await utils.answer(
            message,
            "<code>"
            + utils.escape_html((await message.get_reply_message()).stringify())
            + "</code>",
        )

    @staticmethod
    async def cancel(call: aiogram.types.CallbackQuery) -> None:
        await call.delete()

    async def logscmd(
        self,
        message: Union[Message, aiogram.types.CallbackQuery],
        force: bool = False,
        lvl: Union[int, None] = None,
    ) -> None:
        """<level> - Dumps logs. Loglevels below WARNING may contain personal info."""
        if not isinstance(lvl, int):
            args = utils.get_args_raw(message)
            try:
                try:
                    lvl = int(args.split()[0])
                except ValueError:
                    lvl = getattr(logging, args.split()[0].upper(), None)
            except IndexError:
                lvl = None

        if not isinstance(lvl, int):
            if self.inline.init_complete:
                await self.inline.form(
                    text=self.strings("choose_loglevel"),
                    reply_markup=[
                        [
                            {
                                "text": "🚨 Critical",
                                "callback": self.logscmd,
                                "args": (False, 50),
                            },
                            {
                                "text": "🚫 Error",
                                "callback": self.logscmd,
                                "args": (False, 40),
                            },
                        ],
                        [
                            {
                                "text": "⚠️ Warning",
                                "callback": self.logscmd,
                                "args": (False, 30),
                            },
                            {
                                "text": "ℹ️ Info",
                                "callback": self.logscmd,
                                "args": (False, 20),
                            },
                        ],
                        [
                            {
                                "text": "🧑‍💻 Debug",
                                "callback": self.logscmd,
                                "args": (False, 10),
                            },
                            {
                                "text": self.strings("btn_all"),
                                "callback": self.logscmd,
                                "args": (False, 0),
                            },
                        ],
                        [{"text": self.strings("btn_cancel"), "callback": self.cancel}],
                    ],
                    message=message,
                )
            else:
                await utils.answer(message, self.strings("set_loglevel"))

            return

        named_lvl = (
            lvl
            if lvl not in logging._levelToName
            else logging._levelToName[lvl]  # skipcq: PYL-W0212
        )

        if (
            lvl < logging.WARNING
            and not force
            and (
                not isinstance(message, Message)
                or "force_insecure" not in message.raw_text.lower()
            )
        ):
            if self.inline.init_complete:
                cfg = {
                    "text": self.strings("confidential").format(named_lvl),
                    "reply_markup": [
                        [
                            {
                                "text": self.strings("btn_send_anyway"),
                                "callback": self.logscmd,
                                "args": [True, lvl],
                            },
                            {"text": self.strings("btn_cancel"), "callback": self.cancel},
                        ]
                    ],
                }
                if not isinstance(message, Message):
                    await message.edit(**cfg)
                elif not await self.inline.form(**cfg, message=message):
                    # `form` reports a failure (inline is forbidden in the
                    # chat) by its result, not by an exception
                    await utils.answer(
                        message, self.strings("confidential_text").format(named_lvl)
                    )
            else:
                await utils.answer(
                    message, self.strings("confidential_text").format(named_lvl)
                )

            return

        # Built only once the confidentiality check has passed
        handler = log.get_memory_handler()
        logs = "\n".join(handler.dumps(lvl) if handler else []).encode("utf-16")

        if len(logs) <= 2:
            if isinstance(message, Message):
                await utils.answer(message, self.strings("no_logs").format(named_lvl))
            else:
                await message.edit(self.strings("no_logs").format(named_lvl))
                await message.unload()

            return

        logs = BytesIO(logs)
        logs.name = self.strings("logs_filename")

        if isinstance(message, Message):
            await utils.answer(
                message, logs, caption=self.strings("logs_caption").format(named_lvl)
            )
        else:
            await message.delete()
            await self._client.send_file(
                message.form["chat"],
                logs,
                caption=self.strings("logs_caption").format(named_lvl),
            )

    @loader.owner
    async def suspendcmd(self, message: Message) -> None:
        """.suspend <time>
        Suspends the bot for N seconds"""
        try:
            time_sleep = float(utils.get_args_raw(message))
            await utils.answer(
                message, self.strings("suspended", message).format(str(time_sleep))
            )
            time.sleep(time_sleep)
        except ValueError:
            await utils.answer(message, self.strings("suspend_invalid_time", message))

    async def pingcmd(self, message: Message) -> None:
        """Test your userbot ping"""
        start = time.perf_counter_ns()
        message = await utils.answer(message, self.strings("ping_checking", message))
        end = time.perf_counter_ns()

        if isinstance(message, (list, tuple, set)):
            message = message[0]

        ms = (end - start) * 0.000001

        await utils.answer(message, self.strings("results_ping").format(round(ms, 3)))

    async def client_ready(self, client, db) -> None:
        self._client = client
