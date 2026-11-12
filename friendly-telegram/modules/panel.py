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

import logging

from telethon.tl.types import Message

from .. import loader, utils

logger = logging.getLogger(__name__)


@loader.tds
class PanelMod(loader.Module):
    """Control panel (Telegram Mini App) of the userbot"""

    strings = {
        "name": "Panel",
        "disabled": "🚫 <b>Mini app panel is disabled (</b><code>--no-miniapp</code><b>)</b>",
        "no_inline": "🚫 <b>Inline bot is not ready, panel works through it</b>",
        "no_url": (
            "⏳ <b>Panel has no public url yet.</b>\n"
            "Check that <code>cloudflared</code> is installed and see logs"
        ),
        "sent": "🎛 <b>Panel button is sent by</b> @{}\n<i>It is also in the menu of the bot chat</i>",
        "failed": "🚫 <b>Can't send panel button:</b> <code>{}</code>",
    }

    @loader.owner
    async def panelcmd(self, message: Message) -> None:
        """Get button, which opens the control panel"""
        miniapp = getattr(self.allmodules, "miniapp", None)
        if miniapp is None:
            return await utils.answer(message, self.strings("disabled", message))

        if not self.inline.init_complete:
            return await utils.answer(message, self.strings("no_inline", message))

        if not miniapp.url:
            return await utils.answer(message, self.strings("no_url", message))

        account = miniapp.accounts.get((await message.client.get_me(True)).user_id)
        try:
            await miniapp.send_button(account, message.sender_id)
        except Exception as e:
            logger.exception("Can't send panel button")
            return await utils.answer(
                message, self.strings("failed", message).format(utils.escape_html(str(e)))
            )

        await utils.answer(
            message, self.strings("sent", message).format(self.inline.bot_username)
        )
