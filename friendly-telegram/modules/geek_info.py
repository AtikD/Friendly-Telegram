"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
"""

# scope: inline

from .. import loader, main, utils
from ..miniapp import ui
import asyncio
import html
import logging
import os
import re
import time
import git
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultPhoto,
    WebAppInfo,
)
from aiogram.types import Message as AiogramMessage

from telethon.utils import get_display_name
from ..inline import GeekInlineQuery, rand

START_TIME = time.time()
REFRESH_DATA = "geekinfo:start:refresh"
# The update status is checked on GitHub when the card is asked for. Anyone can
# ask (/start, @bot info), so a check this recent is reused
GIT_MIN_INTERVAL = 30  # seconds
GIT_TIMEOUT = 10  # seconds for `git fetch`

logger = logging.getLogger(__name__)


@loader.tds
class GeekInfoMod(loader.Module):
    """Show userbot info (geek3.1.0alpha+)"""

    strings = {
        "name": "GeekInfo",
        "_custom_msg_doc": "Custom message must have {owner}, {version}, {build}, {upd}, {platform} keywords",
        "_custom_button_doc": "Custom buttons.",
        "_photo_url_doc": "You can set your own photo to geek info.",
        "default_message": (
            "<b>🕶 GeekTG Userbot</b>\n\n"
            "<b>🤴 Owner:</b> {owner}\n"
            "<b>🔮 Version:</b> <i>{version}</i>\n"
            "<b>🧱 Build:</b> {build}\n"
            "<b>{upd}</b>\n\n"
            "<b>{platform}</b>"
        ),
        "start_owner": (
            "\n\n<b>⏱ Uptime:</b> {uptime}\n"
            "<b>🧩 Modules:</b> {modules}\n"
            "<b>⌨️ Prefix:</b> <code>{prefix}</code>"
        ),
        "start_guest": (
            "\n\n<i>ℹ️ This is the assistant bot of a userbot. "
            "It works only for its owner, use the button below to contact them.</i>"
        ),
        "page": "👇 <b>The page opens with this button</b>",
        "page_later": "⏳ <b>The page isn't ready yet, open the link again in a minute</b>",
        "btn_page": "Open",
        "btn_panel": "🎛 Control panel",
        "btn_owner": "👤 Owner",
        "btn_source": "💻 Source code",
        "btn_refresh": "🔄 Refresh",
        "refreshed": "✅ Refreshed",
        "update_required": "⚠️ Update required </b><code>.update</code><b>",
        "up_to_date": "✅ Up-to-date",
        "p_title": "Card of .info",
        "p_send": "Send to Saved Messages",
        "p_sent": "Sent to Saved Messages",
        "p_note": "The settings below change the text, buttons and photo. The bot shows this card on /start too",
    }

    strings_ru = {
        "_cls_doc": "Информация о юзерботе",
        "_cmd_doc_info": "Отправить информацию о юзерботе",
        "_custom_msg_doc": "Своё сообщение, ключи: {owner}, {version}, {build}, {upd}, {platform}",
        "_custom_button_doc": "Свои кнопки.",
        "_photo_url_doc": "Своё фото для карточки.",
        "default_message": (
            "<b>🕶 Юзербот GeekTG</b>\n\n"
            "<b>🤴 Владелец:</b> {owner}\n"
            "<b>🔮 Версия:</b> <i>{version}</i>\n"
            "<b>🧱 Сборка:</b> {build}\n"
            "<b>{upd}</b>\n\n"
            "<b>{platform}</b>"
        ),
        "start_owner": (
            "\n\n<b>⏱ Работает:</b> {uptime}\n"
            "<b>🧩 Модулей:</b> {modules}\n"
            "<b>⌨️ Префикс:</b> <code>{prefix}</code>"
        ),
        "start_guest": (
            "\n\n<i>ℹ️ Это бот-помощник юзербота. Он работает только для владельца, "
            "связаться с ним можно кнопкой ниже.</i>"
        ),
        "page": "👇 <b>Страница открывается этой кнопкой</b>",
        "page_later": "⏳ <b>Страница ещё не готова, откройте ссылку снова через минуту</b>",
        "btn_page": "Открыть",
        "btn_panel": "🎛 Панель управления",
        "btn_owner": "👤 Владелец",
        "btn_source": "💻 Исходный код",
        "btn_refresh": "🔄 Обновить",
        "refreshed": "✅ Обновлено",
        "update_required": "⚠️ Нужно обновление </b><code>.update</code><b>",
        "up_to_date": "✅ Последняя версия",
        "p_title": "Карточка .info",
        "p_send": "Отправить в «Избранное»",
        "p_sent": "Отправлено в «Избранное»",
        "p_note": "Настройки ниже меняют текст, кнопки и фото. Эту же карточку бот показывает на /start",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🕶"

    async def miniapp_page(self) -> list:
        # Telegram HTML as plain text: the panel shows modules' text as is
        # The page is drawn again on every action: no check on GitHub for it
        preview = html.unescape(re.sub(r"<[^>]+>", "", await self._fresh_message(fetch=False)))
        return [
            ui.section(
                ui.text(preview),
                ui.button("send", self.strings("p_send"), self._p_send, style="primary"),
                title=self.strings("p_title"),
                note=self.strings("p_note"),
            )
        ]

    async def _p_send(self) -> str:
        text = await self._fresh_message()
        try:
            await self._client.send_file("me", self.config["photo_url"], caption=text, parse_mode="html")
        except Exception:
            # Photo url may be unavailable: the card is still useful as text
            logger.debug("Can't send .info card with photo", exc_info=True)
            await self._client.send_message("me", text, parse_mode="html")
        return self.strings("p_sent")

    async def client_ready(self, client, db) -> None:
        self._db = db
        self._client = client
        self._me = await client.get_me()

    def __init__(self):
        self._git = ("", "", "")
        self._git_at = float("-inf")
        self._git_lock = asyncio.Lock()
        self.config = loader.ModuleConfig(
            "custom_message",
            "",  # empty: default message; a string, so the panel shows a text field
            lambda: self.strings("_custom_msg_doc"),
            "custom_buttons",
            {"text": "🤵‍♀️ Support chat", "url": "https://t.me/GeekTGChat"},
            lambda: self.strings("_custom_button_doc"),
            "photo_url",
            "https://i.imgur.com/6FKsFcM.png",
            lambda: self.strings("_photo_url_doc"),
        )

    @staticmethod
    def _read_git(fetch: bool) -> tuple:
        """Blocking: commit, its link and the update status key ("" if unknown).
        `fetch`: ask GitHub first, else compare with what was fetched last"""
        try:
            # Same repo as `utils.get_git_info`, not the current working directory
            repo = git.Repo(os.path.dirname(utils.get_base_dir()))
            if fetch:
                try:
                    repo.git.fetch("origin", kill_after_timeout=GIT_TIMEOUT)
                except Exception as e:  # no network: the last known state
                    logger.debug(f"Can't check for updates: {e}")
            upd = "update_required" if main.commits_behind(repo) else "up_to_date"
        except Exception:
            upd = ""
        ver, gitlink = utils.get_git_info()
        return ver, gitlink, upd

    async def _refresh_git(self, fetch: bool = True) -> None:
        """Re-read git off the event loop. Requests at the same time share one check"""
        async with self._git_lock:
            if fetch and time.monotonic() - self._git_at < GIT_MIN_INTERVAL:
                return
            self._git = await utils.run_sync(self._read_git, fetch)
            if fetch:
                self._git_at = time.monotonic()

    async def _fresh_message(self, fetch: bool = True) -> str:
        """`build_message` with the update status checked now"""
        await self._refresh_git(fetch)
        return self.build_message()

    def build_message(self):
        """
        Build custom message from the cached git info (see `_fresh_message`)
        """
        ver, gitlink, upd = self._git
        values = {
            "owner": f'<a href="tg://user?id={self._me.id}">{utils.escape_html(get_display_name(self._me))}</a>',
            "version": utils.get_version_raw(),
            "build": f'<a href="{gitlink}">{ver[:8] or "Unknown"}</a>',
            "upd": self.strings(upd) if upd else "",
            "platform": utils.get_platform_name(),
        }
        default = self.strings("default_message")
        try:
            return (self.config["custom_message"] or default).format(**values)
        except (KeyError, IndexError, ValueError, AttributeError):  # a stray brace or an unknown key
            return default.format(**values)

    async def info_inline_handler(self, query: GeekInlineQuery) -> None:
        """
        Send userbot info
        @allow: all
        """

        await query.answer(
            [
                InlineQueryResultPhoto(
                    id=rand(20),
                    photo_url=self.config["photo_url"],
                    title="Send userbot info",
                    description="ℹ This will not compromise any sensitive data",
                    caption=await self._fresh_message(),
                    parse_mode="HTML",
                    thumbnail_url=f"{utils.REPO_URL}/raw/master/friendly-telegram/bot_avatar.png",
                    reply_markup=self.inline._generate_markup(
                        self.config["custom_buttons"]
                    ),
                )
            ],
            cache_time=0,
        )

    async def infocmd(self, message):
        """
        Send userbot info
        """
        return await self.inline.form(
            message=message,
            text=await self._fresh_message(),
            reply_markup=self.config["custom_buttons"],
            photo=self.config["photo_url"],
        )

    # ------------------------------------------------- /start menu of the bot

    @staticmethod
    def _format_uptime(seconds: float) -> str:
        minutes, _ = divmod(int(seconds), 60)
        hours, minutes = divmod(minutes, 60)
        days, hours = divmod(hours, 24)
        return f"{days}d {hours}h {minutes}m" if days else f"{hours}h {minutes}m"

    def _owner_url(self):
        username = getattr(self._me, "username", None)
        if not username:
            # Accounts with collectible usernames only have `usernames`
            active = [u.username for u in getattr(self._me, "usernames", None) or [] if u.active]
            username = active[0] if active else None

        # `tg://user?id=` in a button fails because of privacy settings,
        # so without username the owner is only linked in the text
        return f"https://t.me/{username}" if username else None

    async def _start_menu(self, owner: bool):
        """Text and keyboard of the menu, `owner` adds private info and controls"""
        text = await self._fresh_message()
        rows = []

        if owner:
            text += self.strings("start_owner").format(
                uptime=self._format_uptime(time.time() - START_TIME),
                modules=len(self.allmodules.modules),
                prefix=utils.escape_html(
                    self._db.get(main.__name__, "command_prefix", False) or "."
                ),
            )

            miniapp = getattr(self.allmodules, "miniapp", None)
            if miniapp is not None and miniapp.url:
                rows.append(
                    [
                        InlineKeyboardButton(
                            text=self.strings("btn_panel"),
                            web_app=WebAppInfo(url=miniapp.url),
                        )
                    ]
                )
        else:
            text += self.strings("start_guest")

        links = []
        if owner_url := self._owner_url():
            links.append(InlineKeyboardButton(text=self.strings("btn_owner"), url=owner_url))

        links.append(InlineKeyboardButton(text=self.strings("btn_source"), url=utils.REPO_URL))
        rows.append(links)

        if owner:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=self.strings("btn_refresh"), callback_data=REFRESH_DATA
                    )
                ]
            )

        return text, InlineKeyboardMarkup(inline_keyboard=rows)

    async def _start_page(self, message: AiogramMessage, payload: str) -> bool:
        """Answer a link to a module's site (`MiniApp.start_link`), from anyone"""
        miniapp = getattr(self.allmodules, "miniapp", None)
        if miniapp is None:
            return False

        try:
            url = miniapp.start_page(self.allmodules.modules, payload)
        except LookupError:
            return False

        if url is None:  # the tunnel has no address yet
            await message.answer(self.strings("page_later"))
            return True

        button = InlineKeyboardButton(text=self.strings("btn_page"), web_app=WebAppInfo(url=url))
        await message.answer(self.strings("page"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))
        return True

    async def aiogram_watcher(self, message: AiogramMessage) -> None:
        """Answer /start in the bot with the userbot menu"""
        if not getattr(self, "_me", None) or not message.text or not message.from_user:
            return  # Polling starts before `client_ready`

        if message.text.split(maxsplit=1)[0].split("@")[0] != "/start":
            return

        if message.date.timestamp() < self.inline.started_at:
            return  # Sent before polling, e.g. the userbot's own /start on startup

        payload = message.text.split(maxsplit=1)[1:]
        if payload and await self._start_page(message, payload[0].strip()):
            return

        text, markup = await self._start_menu(message.from_user.id in self.inline._owners())

        try:
            await message.answer_photo(
                self.config["photo_url"], caption=text, reply_markup=markup
            )
        except TelegramBadRequest:
            # Photo is unavailable or caption is too long for a photo
            logger.debug("Can't send /start menu with photo", exc_info=True)
            await message.answer(text, reply_markup=markup)

    async def start_menu_callback_handler(self, call: CallbackQuery) -> None:
        """Refresh the /start menu (owner only)"""
        if call.data != REFRESH_DATA:
            return

        if not isinstance(call.message, AiogramMessage):
            return await call.answer()  # Message is too old to be edited

        text, markup = await self._start_menu(True)

        try:
            if call.message.photo:
                await call.message.edit_caption(caption=text, reply_markup=markup)
            else:
                await call.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest:
            pass  # Nothing has changed

        await call.answer(self.strings("refreshed"))
