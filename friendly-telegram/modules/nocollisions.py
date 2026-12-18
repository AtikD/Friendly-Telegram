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

import telethon

from .. import loader, main, utils
from ..miniapp import ui


@loader.tds
class NoCollisionsMod(loader.Module):
    """Leaves one userbot on the account when several run on it"""

    # `.cleanbots`: every userbot of the account edits the message to
    # DEADBEEF. The first one succeeds and stays; for the others the text
    # is already there (MessageNotModifiedError) and they stop

    strings = {
        "name": "Anti-collisions",
        "killed": "<b>Other userbots on this account are stopped, this one keeps working</b>",
        "deadbeff": "<code>DEADBEEF</code>",
        "p_title": "Other userbots on this account",
        "p_text": (
            "If the same account runs another userbot (an old install, a second "
            "server), commands are answered twice and the session may be revoked."
        ),
        "p_run": "Leave one userbot on this account",
        "p_confirm": (
            "Stop the other userbots on this account? One keeps working, usually "
            "this one. The stopped ones don't start again by themselves"
        ),
        "p_started": "Started, see Saved Messages",
        "p_note": "Like .cleanbots",
    }

    strings_ru = {
        "_cls_doc": "Оставляет на аккаунте один юзербот, если их запущено несколько",
        "_cmd_doc_cleanbots": "Остановить остальные юзерботы на аккаунте",
        "killed": "<b>Остальные юзерботы на аккаунте остановлены, этот продолжает работать</b>",
        "p_title": "Другие юзерботы на аккаунте",
        "p_text": (
            "Если на этом же аккаунте работает другой юзербот (старая установка, "
            "второй сервер), команды выполняются дважды, а сессию могут отозвать."
        ),
        "p_run": "Оставить на аккаунте один юзербот",
        "p_confirm": (
            "Остановить остальные юзерботы на аккаунте? Работать останется один, "
            "обычно этот. Остановленные сами не запустятся"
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
        """Stop the other userbots on this account"""
        try:
            await utils.answer(message, self.strings("deadbeff", message))
            await asyncio.sleep(5)
            await utils.answer(message, self.strings("killed", message))
        except telethon.errors.rpcerrorlist.MessageNotModifiedError:
            # Another userbot was first to write DEADBEEF: it stays, this
            # one stops. Only this account: the others of the process have
            # no collision
            await main.stop_duplicate(message.client)
