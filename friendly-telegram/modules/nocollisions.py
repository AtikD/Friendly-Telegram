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
import logging

import telethon

from .. import loader, log, main, utils
from ..miniapp import ui

logger = logging.getLogger(__name__)


@loader.tds
class NoCollisionsMod(loader.Module):
    """Makes sure only 1 userbot is running at a time"""

    strings = {
        "name": "Anti-collisions",
        "killed": "<b>All userbots killed</b>",
        "deadbeff": "<code>DEADBEEF</code>",
        "p_title": "Other userbots on this account",
        "p_text": (
            "If the same account runs another userbot (an old install, a second "
            "server), commands are answered twice and the session may be revoked."
        ),
        "p_run": "Stop all userbots on this account",
        "p_confirm": (
            "Stop all userbots on this account? This one stops too: under systemd it "
            "starts again by itself, a console run has to be started by hand"
        ),
        "p_started": "Started, see Saved Messages",
        "p_note": "Like .cleanbots",
    }

    strings_ru = {
        "_cls_doc": "Следит, чтобы работал только один юзербот",
        "_cmd_doc_cleanbots": "Остановить мешающие юзерботы",
        "killed": "<b>Все юзерботы остановлены</b>",
        "p_title": "Другие юзерботы на аккаунте",
        "p_text": (
            "Если на этом же аккаунте работает другой юзербот (старая установка, "
            "второй сервер), команды выполняются дважды, а сессию могут отозвать."
        ),
        "p_run": "Остановить все юзерботы на аккаунте",
        "p_confirm": (
            "Остановить все юзерботы на аккаунте? Этот тоже остановится: под systemd "
            "он запустится сам, запущенный в консоли придётся запустить вручную"
        ),
        "p_started": "Запущено, смотрите «Избранное»",
        "p_note": "Как .cleanbots",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🛡"

    def miniapp_page(self) -> list:
        s = self.strings
        return [
            ui.section(
                ui.text(s("p_text")),
                ui.button("clean", s("p_run"), self._p_clean, style="danger", confirm=s("p_confirm")),
                title=s("p_title"),
                note=s("p_note"),
            )
        ]

    async def _p_clean(self) -> str:
        # A real command message: other userbots on the account see it too
        prefix = self._db.get(main.__name__, "command_prefix", False) or "."
        message = await self._client.send_message("me", f"{prefix}cleanbots")
        # It waits 5 s and may disconnect this client: not inside the request
        asyncio.ensure_future(self.cleanbotscmd(message))
        return self.strings("p_started")

    async def client_ready(self, client, db) -> None:
        self._client = client
        self._db = db

    @loader.owner
    async def cleanbotscmd(self, message):
        """Kill interfering userbots."""
        try:
            await utils.answer(message, self.strings("deadbeff", message))
            await asyncio.sleep(5)
            await utils.answer(message, self.strings("killed", message))
        except telethon.errors.rpcerrorlist.MessageNotModifiedError:
            handler = log.get_memory_handler()
            if handler is not None:
                handler.setLevel(logging.CRITICAL)

            for client in self.allclients:
                # Terminate main loop of all running clients
                # Won't work if not all clients are ready
                if client is not message.client:
                    await client.disconnect()

            await message.client.disconnect()
