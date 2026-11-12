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
from ..miniapp import ui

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
        "p_title": "Panel",
        "p_url": "Address",
        "p_port": "Local port",
        "p_tunnel": "Tunnel",
        "p_tunnel_ok": "cloudflared is running",
        "p_tunnel_wait": "waiting for an address",
        "p_tunnel_missing": "cloudflared is not installed",
        "p_send": "Send the panel button to the bot chat",
        "p_sent": "Sent by @{}",
        "p_note": "The address changes after every restart, the menu button of the bot is updated by itself",
    }

    strings_ru = {
        "p_title": "Панель",
        "p_url": "Адрес",
        "p_port": "Локальный порт",
        "p_tunnel": "Туннель",
        "p_tunnel_ok": "cloudflared работает",
        "p_tunnel_wait": "ждёт адрес",
        "p_tunnel_missing": "cloudflared не установлен",
        "p_send": "Прислать кнопку панели в чат с ботом",
        "p_sent": "Прислал @{}",
        "p_note": "Адрес меняется после каждого перезапуска, кнопка меню бота обновляется сама",
        "disabled": "🚫 <b>Панель отключена (</b><code>--no-miniapp</code><b>)</b>",
        "no_inline": "🚫 <b>Инлайн-бот не готов, а панель работает через него</b>",
        "no_url": (
            "⏳ <b>У панели ещё нет публичного адреса.</b>\n"
            "Проверьте, что <code>cloudflared</code> установлен, и посмотрите логи"
        ),
        "sent": "🎛 <b>Кнопку панели прислал</b> @{}\n<i>Она есть и в меню чата с ботом</i>",
        "failed": "🚫 <b>Не удалось отправить кнопку панели:</b> <code>{}</code>",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🎛"

    def miniapp_page(self) -> list:
        s = self.strings
        miniapp = getattr(self.allmodules, "miniapp", None)
        if miniapp is None:  # can't be opened then, kept for completeness
            return [ui.text(s("disabled"))]

        tunnel = miniapp.tunnel
        state = (
            s("p_tunnel_missing") if not getattr(tunnel, "available", True)
            else s("p_tunnel_ok") if miniapp.url
            else s("p_tunnel_wait")
        )
        return [
            ui.section(
                ui.row(s("p_url"), miniapp.url.split("://", 1)[-1], url=miniapp.url) if miniapp.url else None,
                ui.row(s("p_port"), miniapp.port),
                ui.row(s("p_tunnel"), state),
                ui.button("send", s("p_send"), self._p_send, style="primary"),
                title=s("p_title"),
                note=s("p_note"),
            )
        ]

    async def _p_send(self) -> str:
        miniapp = self.allmodules.miniapp
        me = (await self._client.get_me(True)).user_id
        try:
            await miniapp.send_button(miniapp.accounts[me], me)
        except Exception as e:
            raise ui.UIError(str(e))
        return self.strings("p_sent").format(self.inline.bot_username)

    async def client_ready(self, client, db) -> None:
        self._client = client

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
