"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
"""

#    Modded by GeekTG Team: ported to aiogram 3

import asyncio
import functools
import inspect
import logging
import os
import random
import re
import time
from types import FunctionType
from typing import Any, List, Union

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramConflictError,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.methods import AnswerCallbackQuery, GetUpdates
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    CallbackQuery,
    ChosenInlineResult,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultPhoto,
    InputMediaPhoto,
    InputTextMessageContent,
    LinkPreviewOptions,
)
from aiogram.types import Message as AiogramMessage
from aiogram.utils.token import TokenValidationError
from telethon import events
from telethon.errors.rpcerrorlist import InputUserDeactivatedError, YouBlockedUserError
from telethon.tl.functions.contacts import UnblockRequest
from telethon.tl.types import Message
from telethon.utils import get_display_name

from . import premium_emoji, utils

logger = logging.getLogger(__name__)

BOT_AVATAR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_avatar.png")

# Kept for backward compatibility: modules use it in type hints
BotMessage = AiogramMessage


class _Proxy:
    """Wraps immutable aiogram object and lets core attach helpers to it

    aiogram 3 objects are frozen pydantic models, so it's impossible to set
    `call.edit`, `call.delete` etc. on them directly. All other attributes
    are taken from the wrapped object.
    """

    def __init__(self, obj: Any = None) -> None:
        object.__setattr__(self, "_obj", obj)

    def __getattr__(self, name: str) -> Any:
        obj = object.__getattribute__(self, "_obj")
        if obj is None:
            raise AttributeError(name)

        return getattr(obj, name)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {object.__getattribute__(self, '_obj')!r}>"


class InlineCall(_Proxy):
    """Callback query (or chosen inline result) with form helpers:
    `edit`, `delete`, `unload` and `form`"""

    def __init__(self, call: Any = None) -> None:
        super().__init__(call)
        self.delete = None
        self.unload = None
        self.edit = None
        self.form = None


class GeekInlineQuery(_Proxy):
    """Inline query with `args` - everything after the command"""

    def __init__(self, inline_query: InlineQuery) -> None:
        super().__init__(inline_query)
        self.inline_query = inline_query
        self.args = (
            inline_query.query.split(maxsplit=1)[1]
            if len(inline_query.query.split()) > 1
            else ""
        )


def rand(size: int) -> str:
    """Return random string of len `size`"""
    return "".join(
        [random.choice("abcdefghijklmnopqrstuvwxyz1234567890") for _ in range(size)]
    )


def array_sum(array: list) -> Any:
    """Performs basic sum operation on array"""
    result = []
    for item in array:
        result += item

    return result


def _normalize_markup(reply_markup: Any) -> list:
    """Allow passing single button or single row instead of list of rows"""
    if not reply_markup:
        return []

    if isinstance(reply_markup, dict):
        return [[reply_markup]]

    if isinstance(reply_markup[0], dict):
        return [[button] for button in reply_markup]

    return reply_markup


def handler_doc(func: Any) -> str:
    """Docstring of inline/callback handler without `@allow:` and other
    `@` lines, which are for the security check, not for the user"""
    return "\n".join(
        line.strip()
        for line in (inspect.getdoc(func) or "").splitlines()
        if not line.strip().startswith("@")
    )


# Texts the bot shows by itself (alerts of buttons, inline results), in the
# userbot's language: `language` of the main module, set by `.setlang`
TEXTS = {
    "en": {
        "message_deleted": "I should have edited some message, but it is deleted :(",
        "error": "Error occurred",
        "no_photos": "No photos left",
        "not_allowed": "You are not allowed to press this button!",
        "handler_error": "Error occurred while processing request. More info in logs",
        "outdated": "This button is outdated",
        "help_title": "Show available inline commands",
        "help_count": "Available commands: {}",
        "help_none": "😔 There are no available inline commands.",
        "help_list": "<b>ℹ️ Available inline commands:</b>\n\n{}",
        "input_hint": "⚠️ Please, do not remove identifier!",
        "input_sent": "🔄 <b>Transferring value to userbot...</b>\n<i>This message will be deleted...</i>",
        "gallery": "Gallery",
    },
    "ru": {
        "message_deleted": "Нужно было изменить сообщение, но оно удалено :(",
        "error": "Произошла ошибка",
        "no_photos": "Фото больше нет",
        "not_allowed": "Вам нельзя нажимать эту кнопку!",
        "handler_error": "Ошибка при обработке запроса. Подробности в логах",
        "outdated": "Эта кнопка устарела",
        "help_title": "Показать доступные инлайн-команды",
        "help_count": "Доступно команд: {}",
        "help_none": "😔 Нет доступных инлайн-команд.",
        "help_list": "<b>ℹ️ Доступные инлайн-команды:</b>\n\n{}",
        "input_hint": "⚠️ Не удаляйте идентификатор!",
        "input_sent": "🔄 <b>Передаю значение юзерботу...</b>\n<i>Это сообщение будет удалено...</i>",
        "gallery": "Галерея",
    },
}


def _bound_to(func: Any, modules: list) -> bool:
    """Is `func` (button callback, maybe wrapped in `functools.partial`)
    a method of one of `modules` or a function defined in their files"""
    while isinstance(func, functools.partial):
        func = func.func

    owner = getattr(func, "__self__", None)
    if owner is not None:
        return any(owner is mod for mod in modules)

    return getattr(func, "__module__", None) in {mod.__module__ for mod in modules}


async def _silent_answer(query: Any, *args, **kwargs) -> None:
    """Answer callback query, ignoring outdated / missing queries"""
    if not hasattr(query, "answer"):
        return  # Chosen inline results can't be answered

    try:
        await query.answer(*args, **kwargs)
    except TelegramBadRequest:
        pass  # Query is too old or message was deleted, just ignore it


async def edit(
    text: str,
    reply_markup: List[List[dict]] = None,
    force_me: Union[bool, None] = None,
    always_allow: Union[List[int], None] = None,
    self: Any = None,
    query: Any = None,
    form: Any = None,
    form_uid: Any = None,
    inline_message_id: Union[str, None] = None,
    disable_web_page_preview: bool = True,
) -> None:
    """
    Do not edit or pass `self`, `query`, `form`, `form_uid`
    params, they are for internal use only
    """
    reply_markup = _normalize_markup(reply_markup)

    if not isinstance(text, str):
        logger.error("Invalid type for `text`")
        return False

    # A chosen inline result (`input` button) has no id of the form message,
    # it is remembered when the form itself is sent
    inline_message_id = (
        inline_message_id
        or getattr(query, "inline_message_id", None)
        or form.get("inline_message_id")
    )
    if not inline_message_id:
        logger.error("Can't edit the form: its message is unknown yet")
        return False

    text = premium_emoji.normalize(text)

    # Buttons are passed directly: the form may be already unloaded. The form
    # itself and the index of its buttons change only after a successful edit
    markup = self._generate_markup(form_uid, reply_markup, index=False)
    while True:
        try:
            if form.get("photo"):
                # A photo form has a caption, not a text
                await self.bot.edit_message_caption(
                    caption=text,
                    inline_message_id=inline_message_id,
                    parse_mode="HTML",
                    reply_markup=markup,
                )
            else:
                await self.bot.edit_message_text(
                    text=text,
                    inline_message_id=inline_message_id,
                    parse_mode="HTML",
                    link_preview_options=LinkPreviewOptions(
                        is_disabled=disable_web_page_preview
                    ),
                    reply_markup=markup,
                )
        except TelegramRetryAfter as e:
            logger.info(f"Sleeping {e.retry_after}s on aiogram FloodWait...")
            await asyncio.sleep(e.retry_after)
            continue
        except TelegramBadRequest as e:
            if "message is not modified" in e.message:
                # Just remove preloader from user's button
                await _silent_answer(query)
            elif "MESSAGE_ID_INVALID" in e.message or "not found" in e.message:
                await _silent_answer(query, self._text("message_deleted"))
                return
            else:
                raise
        break

    form["buttons"] = reply_markup
    if isinstance(force_me, bool):
        form["force_me"] = force_me
    if isinstance(always_allow, list):
        form["always_allow"] = always_allow
    if form_uid in self._forms:
        self._index_form(form_uid)


async def custom_next_handler(
    call: CallbackQuery,
    caption: str = None,
    btn_call_data: str = None,
    self=None,
    func: FunctionType = None,
) -> None:
    try:
        new_url = await func()
        if not isinstance(new_url, (str, bool)):
            raise Exception(
                f"Invalid type returned by `next_handler`."
                f"Expected `str` or `False`, got `{type(new_url)}`"
            )
    except Exception:
        logger.exception("Exception while trying to parse new photo")
        await call.answer(self._text("error"), show_alert=True)
        return

    if not new_url:
        await call.answer(self._text("no_photos"), show_alert=True)
        return

    _caption = premium_emoji.normalize(caption() if callable(caption) else caption)

    try:
        await self.bot.edit_message_media(
            inline_message_id=call.inline_message_id,
            media=InputMediaPhoto(media=new_url, caption=_caption, parse_mode="HTML"),
            reply_markup=_next_markup(btn_call_data),
        )
    except Exception:
        logger.exception("Exception while trying to edit media")
        await call.answer(self._text("error"), show_alert=True)
        return

    await _silent_answer(call)  # Remove preloader from the button


def _next_markup(btn_call_data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Next ➡️", callback_data=btn_call_data)]
        ]
    )


async def delete(self: Any = None, form: Any = None, form_uid: Any = None) -> bool:
    """
    Params `self`, `form`, `form_uid` are
    for internal use only, do not try to pass them
    """
    try:
        await self._client.delete_messages(form["chat"], [form["message_id"]])
    except Exception:
        return False

    return self._drop_form(form_uid)


async def unload(self: Any = None, form_uid: Any = None) -> bool:
    """
    Params `self`, `form_uid` are
    for internal use only, do not try to pass them
    """
    return self._drop_form(form_uid)


class InlineManager:
    def _text(self, key: str) -> str:
        """Own text of the bot (`TEXTS`) in the userbot's language"""
        preferred = self._db.get("friendly-telegram.main", "language", None) or []
        code = str(preferred[0]).lower().replace("_", "-").split("-")[0] if preferred else "en"
        return TEXTS.get(code, TEXTS["en"])[key]

    def __init__(self, client, db, allmodules) -> None:
        """Initialize InlineManager to create forms"""
        self._client = client
        self._db = db
        self._allmodules = allmodules

        self._token = db.get("geektg.inline", "bot_token", False)

        self._forms = {}
        self._galleries = {}
        self._custom_map = {}

        # Button lookup without scanning every form on each update:
        # ("callback", callback data) / ("input", switch query) -> (form uid, button)
        self._buttons = {}
        self._form_keys = {}  # form uid -> its keys in `_buttons`
        # Callback query id -> was it answered, while its handlers run
        self._answered = {}

        self.fsm = {}

        self._markup_ttl = 60 * 60 * 24

        self.init_complete = False
        self.started_at = 0

        self.bot = None
        # Set by `_register_manager`, which isn't called with `--no-inline`
        self.bot_username = None
        self._me = None
        self._name = None
        self._dp = None
        self._task = None
        self._cleaner_task = None
        self._commands_task = None
        # Command lists set with setMyCommands: `None` (everyone) or user id ->
        # tuple of (command, description). Failed ones are kept too, so they
        # are retried only when the list changes or the user writes to the bot
        self._bot_commands_set = {}
        self._bot_commands_failed = set()
        self._revoking = False
        self._transfer_handler_added = False

    def ss(self, user: Union[str, int], state: Union[str, bool]) -> bool:
        if not isinstance(user, (str, int)):
            logger.error(
                f"Invalid type for `user` in `ss` "
                f"(expected `str or int` got `{type(user)}`)"
            )
            return False

        if not isinstance(state, (str, bool)):
            logger.error(
                f"Invalid type for `state` in `ss` "
                f"(expected `str or bool` got `{type(state)}`)"
            )
            return False

        if state:
            self.fsm[str(user)] = state
        elif str(user) in self.fsm:
            del self.fsm[str(user)]

        return True

    def gs(self, user: Union[str, int]) -> Union[bool, str]:
        if not isinstance(user, (str, int)):
            logger.error(
                f"Invalid type for `user` in `gs` "
                f"(expected `str or int` got `{type(user)}`)"
            )
            return False

        return self.fsm.get(str(user), False)

    def _owners(self) -> list:
        return [self._me] + self._client.dispatcher.security._owner  # skipcq: PYL-W0212

    def _rule_matches(self, rule, user):
        """Does `@allow:` / `@restrict:` rule (groups `all`, `sudo`,
        `support` and user ids, any delimiter) match the user"""
        security = self._client.dispatcher.security
        words = set(re.findall(r"[a-z]+", rule.lower()))
        ids = {int(i) for i in re.findall(r"\d+", rule)}
        return (
            "all" in words
            or "sudo" in words
            and user in security._sudo  # skipcq: PYL-W0212
            or "support" in words
            and user in security._support  # skipcq: PYL-W0212
            or user in ids  # Exact id, not a substring of another id
        )

    def check_inline_security(self, func, user, owners: list = None):
        """Checks if user with id `user` is allowed to run function `func`.

        Owners are always allowed. Others need a matching `@allow:` line in
        the docstring and no matching `@restrict:` line"""
        if user in (self._owners() if owners is None else owners):
            return True

        doc = getattr(func, "__doc__", None)
        if not doc:
            return False

        allow = False
        for line in doc.splitlines():
            line = line.strip()
            if line.startswith("@allow:") and self._rule_matches(line[7:], user):
                allow = True
            elif line.startswith("@restrict:") and self._rule_matches(line[10:], user):
                return False

        return allow

    # ------------------------------------------------------------ bot commands

    def _bot_command_handlers(self) -> dict:
        """Command name -> `<name>_bot_command` method of a loaded module. The
        first module with the name wins"""
        handlers = {}
        for mod in self._allmodules.modules:
            for name, func in getattr(mod, "bot_commands", {}).items():
                handlers.setdefault(name, func)

        return handlers

    @staticmethod
    def _bot_command_description(name: str, func: Any) -> str:
        """`_bot_doc_<name>` of the module's strings (translated), else the
        first line of the docstring without `@` lines"""
        text = ""
        strings = getattr(getattr(func, "__self__", None), "strings", None)
        if callable(strings):
            try:
                text = strings(f"_bot_doc_{name}")
            except KeyError:
                pass

        text = (text or handler_doc(func)).strip().split("\n")[0].strip()
        return text[:256] or name

    def _bot_commands_plan(self) -> dict:
        """Command lists to set: `None` -> everyone, user id -> that user. A
        user gets an own list only if it differs from everyone's one. Users are
        the owners, sudo, support and ids named in `@allow:`/`@restrict:`"""
        handlers = self._bot_command_handlers()
        # /start first, as Telegram shows the list in this order
        names = sorted(handlers, key=lambda name: (name != "start", name))
        owners = self._owners()

        def allowed(user, owners_):
            return tuple(
                (name, self._bot_command_description(name, handlers[name]))
                for name in names
                if self.check_inline_security(handlers[name], user, owners_)
            )[:100]  # Telegram's limit

        everyone = allowed(0, [])
        security = self._client.dispatcher.security
        users = set(owners) | set(security._sudo) | set(security._support)  # skipcq: PYL-W0212
        for func in handlers.values():
            for line in (inspect.getdoc(func) or "").splitlines():
                if line.strip().startswith(("@allow:", "@restrict:")):
                    users.update(int(i) for i in re.findall(r"\d+", line))

        plan = {None: everyone}
        for user in users:
            if user and (commands := allowed(user, owners)) != everyone:
                plan[user] = commands

        return plan

    async def _set_bot_commands(self, user: Union[int, None], commands: tuple) -> bool:
        """setMyCommands for everyone (`user` is `None`) or one user; an empty
        list removes the user's own list. `False` if Telegram refused"""
        scope = BotCommandScopeDefault() if user is None else BotCommandScopeChat(chat_id=user)
        try:
            if commands:
                await self.bot.set_my_commands(
                    [BotCommand(command=name, description=text) for name, text in commands],
                    scope=scope,
                )
            else:
                await self.bot.delete_my_commands(scope=scope)
        except TelegramBadRequest as e:
            # Mostly "chat not found": the user hasn't started the bot yet
            logger.debug(f"Can't set bot commands for {user}: {e}")
            return False

        return True

    async def sync_bot_commands(self) -> None:
        """Make the bot's command menus match the commands each user may run.
        Only changed lists are sent to Telegram"""
        if self.bot is None:
            return

        plan = self._bot_commands_plan()
        # Users with an own list from the previous runs: dropped ones go back
        # to everyone's list
        saved = set(self._db.get("geektg.inline", "bot_command_users", []))
        for user in (saved | set(self._bot_commands_set)) - set(plan):
            if user is not None:
                await self._set_bot_commands(user, ())
                self._bot_commands_set.pop(user, None)
                self._bot_commands_failed.discard(user)

        for user, commands in plan.items():
            if self._bot_commands_set.get(user) == commands:
                continue

            if await self._set_bot_commands(user, commands):
                self._bot_commands_failed.discard(user)
            else:
                self._bot_commands_failed.add(user)

            self._bot_commands_set[user] = commands

        users = sorted(user for user in plan if user is not None)
        if users != sorted(saved):
            self._db.set("geektg.inline", "bot_command_users", users)

    async def _bot_commands_loop(self) -> None:
        """Roles, modules and the language change at any moment, so the
        command menus are checked periodically. The first check waits for
        the modules to start"""
        while True:
            await asyncio.sleep(15)
            try:
                await self.sync_bot_commands()
            except Exception:
                logger.exception("Can't set the bot's commands")

            await asyncio.sleep(15)

    async def _run_bot_command(self, message: AiogramMessage) -> None:
        """Run `<name>_bot_command` of a module for `/name` in the bot's PM,
        if the sender may run it (as inline handlers: owners always, others by
        `@allow:`/`@restrict:` in the docstring)"""
        text = message.text or ""
        if not text.startswith("/") or message.from_user is None:
            return

        if message.date.timestamp() < self.started_at:
            return  # Sent before polling, e.g. the userbot's own /start on startup

        name, _, mention = text.split(maxsplit=1)[0][1:].partition("@")
        if mention and mention.lower() != (self.bot_username or "").lower():
            return

        func = self._bot_command_handlers().get(name.lower())
        if func is None or not self.check_inline_security(func, message.from_user.id):
            return

        try:
            await func(message)
        except Exception:
            logger.exception(f"Error in the bot command /{name}")

    async def _botfather_step(self, conv, text: str = None, file: str = None) -> Any:
        """Send message to BotFather, wait for response and clean both up"""
        m = await (conv.send_file(file) if file else conv.send_message(text))
        r = await conv.get_response()

        await asyncio.sleep(2)

        await m.delete()
        await r.delete()
        return r

    async def _create_bot(self) -> None:
        # This is called outside of conversation, so we can start the new one
        # We create new bot
        logger.info("User don't have bot, attempting creating new one")
        async with self._client.conversation("@BotFather", exclusive=False) as conv:
            m = await conv.send_message("/newbot")
            r = await conv.get_response()

            await m.delete()
            await r.delete()

            if "20" in r.raw_text:
                logger.error("Can't create the inline bot: the account has 20 bots")
                return False

            await asyncio.sleep(2)

            # Set its name to user's name + GeekTG Userbot
            await self._botfather_step(conv, f"🤖 GeekTG Userbot of {self._name}")

            # Generate and set random username for bot
            username = f"GeekTG_{rand(6)}_Bot"
            await self._botfather_step(conv, username)

            # Set bot profile pic
            await self._botfather_step(conv, "/setuserpic")
            await self._botfather_step(conv, username)

            try:
                await self._botfather_step(conv, file=BOT_AVATAR)
            except Exception:
                # In case user was not able to send photo to
                # BotFather, it is not a critical issue, so
                # just ignore it
                await self._botfather_step(conv, "/cancel")

        # Re-attempt search. If it won't find newly created (or not created?) bot
        # it will return `False`, that's why `init_complete` will be `False`
        return await self._assert_token(False)

    async def _assert_token(
        self, create_new_if_needed=True, revoke_token=False
    ) -> None:
        # If the token is set in db
        if self._token:
            # Just return `True`
            return True

        logger.info("Bot token not found in db, attempting search in BotFather")
        # `_create_bot` is called only from here, so it is muted for it too
        await utils.mute(self._client, "@BotFather")
        # Start conversation with BotFather to attempt search
        async with self._client.conversation("@BotFather", exclusive=False) as conv:
            # Wrap it in try-except in case user banned BotFather
            try:
                # Try sending command
                m = await conv.send_message("/token")
            except YouBlockedUserError:
                # If user banned BotFather, unban him
                await self._client(UnblockRequest(id="@BotFather"))
                # And resend message
                m = await conv.send_message("/token")

            r = await conv.get_response()

            await m.delete()
            await r.delete()

            # User do not have any bots yet, so just create new one
            if not hasattr(r, "reply_markup") or not hasattr(r.reply_markup, "rows"):
                # Cancel current conversation (search)
                # bc we don't need it anymore
                await conv.cancel_all()

                return await self._create_bot() if create_new_if_needed else False

            for row in r.reply_markup.rows:
                for button in row.buttons:
                    if not re.search(r"@geektg_[0-9a-zA-Z]{6}_bot", button.text, re.I):
                        continue

                    await asyncio.sleep(2)

                    m = await conv.send_message(button.text)
                    r = await conv.get_response()

                    if revoke_token:
                        await m.delete()
                        await r.delete()

                        await self._botfather_step(conv, "/revoke")

                        m = await conv.send_message(button.text)
                        r = await conv.get_response()

                    token = r.raw_text.splitlines()[1]

                    # Save token to database, now this bot is ready-to-use
                    self._db.set("geektg.inline", "bot_token", token)
                    self._token = token

                    await m.delete()
                    await r.delete()

                    # Enable inline mode or change its
                    # placeholder in case it is not set
                    await self._botfather_step(conv, "/setinline")
                    await self._botfather_step(conv, button.text)
                    await self._botfather_step(conv, "GeekQuery")

                    await self._botfather_step(conv, "/setinlinefeedback")
                    await self._botfather_step(conv, button.text)
                    await self._botfather_step(conv, "Enabled")

                    # Set bot profile pic
                    await self._botfather_step(conv, "/setuserpic")
                    await self._botfather_step(conv, button.text)
                    await self._botfather_step(conv, file=BOT_AVATAR)

                    # Return `True` to say, that everything is okay
                    return True

        # And we are not returned after creation
        return await self._create_bot() if create_new_if_needed else False

    async def _cleaner(self) -> None:
        """Cleans outdated forms and galleries"""
        while True:
            now = time.time()
            for form_uid, form in self._forms.copy().items():
                if form["ttl"] < now:
                    self._drop_form(form_uid)

            for gallery_uid, gallery in self._galleries.copy().items():
                if gallery["ttl"] < now:
                    self._drop_gallery(gallery_uid)

            await asyncio.sleep(10)

    # ------------------------------------------------- forms and button index

    def _index_form(self, form_uid: str) -> None:
        """(Re)build index entries for buttons of the form"""
        self._unindex_form(form_uid)
        form = self._forms.get(form_uid)
        if form is None:
            return

        keys = set()
        for button in array_sum(form.get("buttons", [])):
            for key in (
                ("callback", button.get("_callback_data")),
                ("input", button.get("_switch_query") if "input" in button else None),
            ):
                if key[1] is not None:
                    self._buttons[key] = (form_uid, button)
                    keys.add(key)

        self._form_keys[form_uid] = keys

    def _unindex_form(self, form_uid: str) -> None:
        for key in self._form_keys.pop(form_uid, ()):
            # Another form may reuse the same button dict
            if self._buttons.get(key, (None,))[0] == form_uid:
                del self._buttons[key]

    def _find_button(self, kind: str, key: str) -> Union[tuple, None]:
        """`(form uid, form, button)` of a live form or `None`"""
        form_uid, button = self._buttons.get((kind, key), (None, None))
        form = self._forms.get(form_uid)
        return None if form is None else (form_uid, form, button)

    def _drop_form(self, form_uid: str) -> bool:
        """Forget the form, so its buttons stop working"""
        self._unindex_form(form_uid)
        return self._forms.pop(form_uid, None) is not None

    def _drop_gallery(self, gallery_uid: str) -> bool:
        gallery = self._galleries.pop(gallery_uid, None)
        if gallery is None:
            return False

        self._custom_map.pop(gallery["btn_call_data"], None)
        return True

    def unload_forms_of(self, modules: list) -> int:
        """Drop forms and galleries, whose callbacks belong to unloaded
        `modules`. Returns the number of dropped ones"""
        dropped = 0
        for form_uid, form in self._forms.copy().items():
            if any(
                _bound_to(button.get(field), modules)
                for button in array_sum(form.get("buttons", []))
                for field in ("callback", "handler")
                if field in button
            ):
                dropped += self._drop_form(form_uid)

        for gallery_uid, gallery in self._galleries.copy().items():
            if _bound_to(gallery["next_handler"], modules):
                dropped += self._drop_gallery(gallery_uid)

        return dropped

    def _make_call(self, query: Any, form_uid: str, form: dict) -> InlineCall:
        """Wrap callback query / chosen inline result of the form"""
        call = InlineCall(query)
        call.delete = functools.partial(delete, self=self, form=form, form_uid=form_uid)
        call.unload = functools.partial(unload, self=self, form_uid=form_uid)
        call.edit = functools.partial(
            edit, self=self, query=query, form=form, form_uid=form_uid
        )
        call.form = {"id": form_uid, **form}
        return call

    async def _reassert_token(self) -> None:
        is_token_asserted = await self._assert_token(revoke_token=True)
        if not is_token_asserted:
            self.init_complete = False
        else:
            await self._register_manager(ignore_token_checks=True)

    async def _dp_revoke_token(self, inited=True) -> None:
        if inited:
            await self._stop()
            logger.error("Got polling conflict. Attempting token revocation...")

        self._db.set("geektg.inline", "bot_token", None)
        self._token = None
        if inited:
            asyncio.ensure_future(self._reassert_token())
        else:
            return await self._reassert_token()

    async def _polling_errors_middleware(self, make_request, bot, method):
        """Bot API request middleware, which reacts on fatal polling errors.
        aiogram 3 polling retries any error forever, so the conflict with
        another instance (token is used somewhere else) and token
        revocation are handled here"""
        if (
            isinstance(method, AnswerCallbackQuery)
            and method.callback_query_id in self._answered
        ):
            # The query handler answers only queries, nobody has answered
            self._answered[method.callback_query_id] = True

        try:
            return await make_request(bot, method)
        except TelegramConflictError:
            if isinstance(method, GetUpdates) and not self._revoking:
                self._revoking = True
                asyncio.ensure_future(self._dp_revoke_token())
            raise
        except TelegramUnauthorizedError:
            if isinstance(method, GetUpdates) and not self._revoking:
                self._revoking = True
                self.init_complete = False  # Forms can't be sent anymore
                logger.critical("Got Unauthorized")
                asyncio.ensure_future(self._stop())
            raise

    async def _register_manager(
        self, after_break=False, ignore_token_checks=False
    ) -> None:
        # Get info about user to use it in this class
        me = await self._client.get_me()
        self._me = me.id
        self._name = get_display_name(me)

        if not ignore_token_checks:
            # Assert that token is set to valid, and if not,
            # set `init_complete` to `False` and return
            is_token_asserted = await self._assert_token()
            if not is_token_asserted:
                self.init_complete = False
                return

        # We successfully asserted token, so set `init_complete` to `True`
        self.init_complete = True

        # Create bot instance and dispatcher
        try:
            self.bot = Bot(
                token=self._token,
                default=DefaultBotProperties(
                    parse_mode="HTML",
                    link_preview_is_disabled=True,
                ),
            )
        except TokenValidationError:
            logger.critical("Invalid token, revoking...")
            return await self._dp_revoke_token(False)

        self._bot = self.bot  # This is a temporary alias so the
        # developers can adapt their code
        self._dp = Dispatcher()

        # Get bot username to call inline queries
        try:
            self.bot_username = (await self.bot.get_me()).username
            self._bot_username = self.bot_username  # This is a temporary alias so the
            # developers can adapt their code
        except TelegramUnauthorizedError:
            logger.critical("Token expired, revoking...")
            await self.bot.session.close()
            return await self._dp_revoke_token(False)

        # Start the bot in case it can send you messages
        try:
            m = await self._client.send_message(self.bot_username, "/start")
        except (InputUserDeactivatedError, ValueError):
            self._db.set("geektg.inline", "bot_token", None)
            self._token = False
            await self.bot.session.close()

            if not after_break:
                return await self._register_manager(True)

            self.init_complete = False
            return False
        except Exception:
            self.init_complete = False
            await self.bot.session.close()
            logger.critical("Initialization of inline manager failed!")
            logger.exception("due to")
            return False

        await self._client.delete_messages(self.bot_username, m)

        # Messages sent before this moment (like our own /start above) are
        # still delivered by polling, handlers use it to skip stale ones
        self.started_at = time.time()

        # Register required event handlers inside aiogram
        self._dp.inline_query.register(self._inline_handler)
        self._dp.callback_query.register(self._callback_query_handler)
        self._dp.chosen_inline_result.register(self._chosen_inline_handler)
        self._dp.message.register(self._message_handler)

        self._revoking = False
        self.bot.session.middleware(self._polling_errors_middleware)

        # Start polling as the separate task, just in case we will need
        # to force stop this coro. It should be cancelled only by `stop`
        # because it stops the bot from getting updates
        self._task = asyncio.ensure_future(
            self._dp.start_polling(
                self.bot,
                handle_signals=False,
                allowed_updates=self._dp.resolve_used_update_types(),
            )
        )
        self._cleaner_task = asyncio.ensure_future(self._cleaner())
        self._bot_commands_set, self._bot_commands_failed = {}, set()
        self._commands_task = asyncio.ensure_future(self._bot_commands_loop())

        if not self._transfer_handler_added:
            self._client.add_event_handler(
                self._delete_input_transfer, events.NewMessage(outgoing=True)
            )
            self._transfer_handler_added = True

    async def _delete_input_transfer(self, event) -> None:
        """Deletes the message an `input` button sends through the bot to pass a value"""
        if (
            self.bot is None
            or event.message.via_bot_id != self.bot.id
            or "This message is gonna be deleted..." not in (event.raw_text or "")
        ):
            return

        await event.message.delete()

    async def _message_handler(self, message: AiogramMessage) -> None:
        """Processes incoming messages"""
        if message.chat.type != "private":
            return

        if message.from_user is not None and message.from_user.id in self._bot_commands_failed:
            # The user has started the bot: their own command list can be set now
            self._bot_commands_failed.discard(message.from_user.id)
            self._bot_commands_set.pop(message.from_user.id, None)

        await self._run_bot_command(message)

        for mod in self._allmodules.modules:
            if not hasattr(mod, "aiogram_watcher"):
                continue

            try:
                await mod.aiogram_watcher(message)
            except Exception:
                logger.exception("Error on running aiogram watcher!")

    async def _stop(self) -> None:
        if self._dp is not None:
            try:
                await self._dp.stop_polling()
            except RuntimeError:
                pass  # Polling is not started

        for task in (self._task, self._cleaner_task, self._commands_task):
            if task is not None and task is not asyncio.current_task():
                task.cancel()

        if self.bot is not None:
            await self.bot.session.close()

    def _generate_markup(
        self, form_uid: Union[str, list], buttons: list = False, index: bool = True
    ) -> InlineKeyboardMarkup:
        """Generate markup for form

        `form_uid` is either uid of a form, or list of button rows. For a form
        `buttons` are its rows, by default taken from the registered form.
        `index=False` leaves the index of the form's buttons as it is"""
        if isinstance(form_uid, str):
            if buttons is False:
                form = self._forms.get(form_uid)
                buttons = form["buttons"] if form else []

            rows = buttons or []
        else:
            rows = _normalize_markup(form_uid or [])

        keyboard = []
        for row in rows:
            line = []
            for button in row:
                if "callback" in button and "_callback_data" not in button:
                    button["_callback_data"] = rand(30)

                if "input" in button and "_switch_query" not in button:
                    button["_switch_query"] = rand(10)

                try:
                    if "url" in button:
                        line += [
                            InlineKeyboardButton(text=button["text"], url=button["url"])
                        ]
                    elif "callback" in button:
                        line += [
                            InlineKeyboardButton(
                                text=button["text"],
                                callback_data=button["_callback_data"],
                            )
                        ]
                    elif "input" in button:
                        line += [
                            InlineKeyboardButton(
                                text=button["text"],
                                switch_inline_query_current_chat=button["_switch_query"]
                                + " ",
                            )
                        ]
                    elif "data" in button:
                        line += [
                            InlineKeyboardButton(
                                text=button["text"], callback_data=button["data"]
                            )
                        ]
                    else:
                        logger.warning(
                            "Button have not been added to "
                            "form, because it is not structured "
                            f"properly. {button}"
                        )
                except KeyError:
                    logger.exception(
                        "Error while forming markup! Probably, you "
                        "passed wrong type combination for button. "
                        "Contact developer of module."
                    )
                    return False

            if line:
                keyboard.append(line)

        if isinstance(form_uid, str) and index:
            # Buttons got their callback data / switch queries just now
            self._index_form(form_uid)

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    async def _inline_help(self, inline_query: InlineQuery) -> None:
        """Answer empty inline query with the list of available inline commands"""
        owners = self._owners()
        _help = ""
        for mod in self._allmodules.modules:
            if (
                not hasattr(mod, "inline_handlers")
                or not isinstance(mod.inline_handlers, dict)
                or not mod.inline_handlers
            ):
                continue

            for name, fun in dict(mod.inline_handlers.items()).items():
                # If user doesn't have enough permissions
                # to run this inline command, do not show it
                # in help
                if not self.check_inline_security(fun, inline_query.from_user.id, owners):
                    continue

                doc = utils.escape_html(handler_doc(fun))

                _help += f"🎹 <code>@{self.bot_username} {name}</code> - {doc}\n"

        itext = self._text("help_list").format(_help) if _help else self._text("help_none")

        await inline_query.answer(
            [
                InlineQueryResultArticle(
                    id=rand(20),
                    title=self._text("help_title"),
                    description=self._text("help_count").format(len(_help.splitlines())),
                    input_message_content=InputTextMessageContent(
                        message_text=itext,
                        parse_mode="HTML",
                        link_preview_options=LinkPreviewOptions(is_disabled=True),
                    ),
                    thumbnail_url="https://img.icons8.com/fluency/50/000000/info-squared.png",  # skipcq: FLK-E501
                    thumbnail_width=128,
                    thumbnail_height=128,
                )
            ],
            cache_time=0,
        )

    async def _inline_handler(self, inline_query: InlineQuery) -> None:
        """Inline query handler (forms' calls)"""
        # Retrieve query from passed object
        query = inline_query.query
        words = query.split()

        # If we didn't get any query, return help
        if not words:
            return await self._inline_help(inline_query)

        user = inline_query.from_user.id
        owners = self._owners()

        # Our own query, sent by `form` / `gallery`: its text is the uid
        if query in self._forms:
            return await self._answer_form(inline_query, query)

        if query in self._galleries:
            gallery = self._galleries[query]
            if user in owners + gallery["always_allow"]:
                await self._answer_gallery(inline_query, gallery)
            return

        # Dispatch all registered inline handlers
        instance = GeekInlineQuery(inline_query)
        for mod in self._allmodules.modules:
            if (
                not hasattr(mod, "inline_handlers")
                or not isinstance(mod.inline_handlers, dict)
                or not mod.inline_handlers
            ):
                continue

            for query_text, query_func in mod.inline_handlers.items():
                if words[0].lower() == query_text.lower() and (
                    self.check_inline_security(query_func, user, owners)
                ):
                    try:
                        await query_func(instance)
                    except Exception:
                        logger.exception("Error on running inline watcher!")

        # Value for an `input` button of a form
        found = self._find_button("input", words[0])
        if found and user in owners + found[1]["always_allow"]:
            button = found[2]
            await inline_query.answer(
                [
                    InlineQueryResultArticle(
                        id=rand(20),
                        title=button["input"],
                        description=self._text("input_hint"),
                        input_message_content=InputTextMessageContent(
                            message_text=self._text("input_sent"),
                            parse_mode="HTML",
                            link_preview_options=LinkPreviewOptions(
                                is_disabled=True
                            ),
                        ),
                    )
                ],
                cache_time=0,
                is_personal=True,
            )

    async def _answer_gallery(self, inline_query: InlineQuery, gallery: dict) -> None:
        caption = gallery["caption"]
        caption = premium_emoji.normalize(caption() if callable(caption) else caption)

        await inline_query.answer(
            [
                InlineQueryResultPhoto(
                    id=rand(20),
                    title=self._text("gallery"),
                    photo_url=gallery["photo_url"],
                    thumbnail_url=gallery["photo_url"],
                    caption=caption,
                    description=caption,
                    reply_markup=_next_markup(gallery["btn_call_data"]),
                    parse_mode="HTML",
                )
            ],
            cache_time=0,
        )

    async def _answer_form(self, inline_query: InlineQuery, query: str) -> None:
        """Answer inline query with templated form"""
        form = self._forms[query]
        await inline_query.answer(
            [
                InlineQueryResultPhoto(
                    id=rand(20),
                    title="GeekTG",
                    photo_url=form["photo"],
                    thumbnail_url=form["photo"],
                    caption=form["text"],
                    reply_markup=self._generate_markup(query),
                    parse_mode="HTML",
                )
            ]
            if form["photo"]
            else [
                InlineQueryResultArticle(
                    id=rand(20),
                    title="GeekTG",
                    input_message_content=InputTextMessageContent(
                        message_text=form["text"],
                        parse_mode="HTML",
                        link_preview_options=LinkPreviewOptions(is_disabled=True),
                    ),
                    reply_markup=self._generate_markup(query),
                )
            ],
            cache_time=60,
        )

    def _is_allowed(self, user_id: int, form: dict, owners: list = None) -> bool:
        return (
            not form["force_me"]
            or user_id in (self._owners() if owners is None else owners)
            or user_id in form["always_allow"]
        )

    async def _callback_query_handler(self, query: CallbackQuery) -> None:
        """Callback query handler (buttons' presses)"""
        self._answered[query.id] = False
        try:
            await self._dispatch_callback(query)
        finally:
            self._answered.pop(query.id, None)

    async def _dispatch_callback(self, query: CallbackQuery) -> None:
        user = query.from_user.id
        owners = self._owners()

        # First, dispatch all registered callback handlers. They get every
        # query and filter it by themselves, so one broken handler must not
        # break the others and the forms
        legacy_ran = legacy_failed = False
        for mod in self._allmodules.modules:
            if (
                not hasattr(mod, "callback_handlers")
                or not isinstance(mod.callback_handlers, dict)
                or not mod.callback_handlers
            ):
                continue

            for query_func in mod.callback_handlers.values():
                if self.check_inline_security(query_func, user, owners):
                    legacy_ran = True
                    try:
                        await query_func(query)
                    except Exception:
                        logger.exception("Error on running callback watcher!")
                        legacy_failed = True

        found = self._find_button("callback", query.data)
        if found:
            form_uid, form, button = found
            if not self._is_allowed(user, form, owners):
                await _silent_answer(query, self._text("not_allowed"))
                return

            try:
                return await button["callback"](
                    self._make_call(query, form_uid, form),
                    *button.get("args", []),
                    **button.get("kwargs", {}),
                )
            except Exception:
                logger.exception("Error on running callback watcher!")
                await _silent_answer(
                    query,
                    self._text("handler_error"),
                    show_alert=True,
                )
                return

        if query.data in self._custom_map:
            if not self._is_allowed(user, self._custom_map[query.data], owners):
                await _silent_answer(query, self._text("not_allowed"))
                return

            await self._custom_map[query.data]["handler"](query)
            return

        # Nothing has answered the query, so the button keeps spinning
        if self._answered.get(query.id):
            return

        if legacy_failed:
            await _silent_answer(
                query,
                self._text("handler_error"),
                show_alert=True,
            )
        elif legacy_ran:
            await _silent_answer(query)  # A handler may have used it silently
        else:
            await _silent_answer(query, self._text("outdated"))

    async def _chosen_inline_handler(
        self, chosen_inline_query: ChosenInlineResult
    ) -> None:
        query = chosen_inline_query.query.split(maxsplit=1)
        if not query:
            return

        if query[0] in self._forms and chosen_inline_query.inline_message_id:
            # The form itself was sent: remember its message for `call.edit`
            # of `input` buttons, whose results don't carry it
            self._forms[query[0]]["inline_message_id"] = (
                chosen_inline_query.inline_message_id
            )
            return

        found = self._find_button("input", query[0])
        if not found:
            return

        form_uid, form, button = found
        if chosen_inline_query.from_user.id not in self._owners() + form["always_allow"]:
            return

        try:
            return await button["handler"](
                self._make_call(chosen_inline_query, form_uid, form),
                query[1] if len(query) > 1 else "",
                *button.get("args", []),
                **button.get("kwargs", {}),
            )
        except Exception:
            logger.exception("Exception while running chosen query watcher!")

    async def _send_inline(self, uid: str, message: Union[Message, int]):
        """Call inline query `uid` of own bot and send its first result"""
        q = await self._client.inline_query(self.bot_username, uid)
        return await q[0].click(
            utils.get_chat_id(message) if isinstance(message, Message) else message,
            reply_to=message.reply_to_msg_id if isinstance(message, Message) else None,
        )

    async def _report_inline_error(self, message: Union[Message, int]) -> None:
        msg = (
            "🚫 <b>A problem occurred with inline bot "
            "while processing query. Check logs for "
            "further info.</b>"
        )

        if isinstance(message, Message):
            await (message.edit if message.out else message.respond)(msg)
        else:
            await self._client.send_message(message, msg)

    def _can_send(self, what: str) -> bool:
        """The bot is ready (not `--no-inline`, the token is valid)"""
        if self.init_complete and self.bot_username:
            return True

        logger.error(f"Can't send inline {what}: the inline bot is not running")
        return False

    @staticmethod
    async def _delete_command(message: Union[Message, int]) -> None:
        """Remove the command message, which is replaced by the form. Only an
        own one: a sudo user's command in a group may be undeletable"""
        if not isinstance(message, Message) or not message.out:
            return

        try:
            await message.delete()
        except Exception:
            logger.debug("Can't delete the command message", exc_info=True)

    @staticmethod
    def _valid_send_args(message: Any, force_me: Any, always_allow: Any, ttl: Any) -> bool:
        """Common checks of `form` and `gallery` arguments, logs the error"""
        for name, valid in (
            ("message", isinstance(message, (Message, int))),
            ("force_me", isinstance(force_me, bool)),
            ("always_allow", isinstance(always_allow, list)),
            ("ttl", isinstance(ttl, int) or not ttl),
        ):
            if not valid:
                logger.error(f"Invalid type for `{name}`")
                return False

        return True

    def _ttl(self, ttl: Union[int, bool]) -> int:
        """Returns timestamp, when the form must be unloaded"""
        if not ttl or ttl > self._markup_ttl or ttl < 10:
            if ttl:
                logger.debug("Defaulted ttl, because it breaks out of limits")
            ttl = self._markup_ttl

        return round(time.time()) + ttl

    async def form(
        self,
        text: str,
        message: Union[Message, int],
        reply_markup: List[List[dict]] = None,
        force_me: bool = True,
        always_allow: List[int] = None,
        ttl: Union[int, bool] = False,
        photo: str = None,
    ) -> Union[str, bool]:
        """Creates inline form with callback
        Args:
                text
                        Content of inline form.
                        HTML markup support
                message
                        Where to send inline.
                        Can be either `Message` or `int`
                reply_markup
                        List of buttons to insert in markup.
                        List of dicts with keys: text, callback
                force_me
                        Either this form buttons must be pressed
                        only by owner scope or no
                always_allow
                        Users, that are allowed to press buttons
                        in addition to previous rules
                ttl
                        Time, when the form is going to be unloaded.
                        Unload means, that the form
                        buttons with inline queries and
                        callback queries will become unusable, but
                        buttons with type url will still work as usual.
                        Pay attention, that ttl can't be bigger, than
                        default one (1 day) and must be either `int` or `False`
                photo
                        Url of photo to send form with
        """
        if not self._can_send("form"):
            return False

        reply_markup = _normalize_markup(reply_markup)

        if always_allow is None:
            always_allow = []

        if not isinstance(text, str):
            logger.error("Invalid type for `text`")
            return False

        if not self._valid_send_args(message, force_me, always_allow, ttl):
            return False

        if not isinstance(reply_markup, list):
            logger.error("Invalid type for `reply_markup`")
            return False

        if not all(
            all(isinstance(button, dict) for button in row) for row in reply_markup
        ):
            logger.error("Invalid type for one of the buttons. It must be `dict`")
            return False

        if not all(
            all(
                "url" in button
                or "callback" in button
                or "input" in button
                or "data" in button
                for button in row
            )
            for row in reply_markup
        ):
            logger.error(
                "Invalid button specified. "
                "Button must contain one of the following fields:\n"
                "  - `url`\n"
                "  - `callback`\n"
                "  - `input`\n"
                "  - `data`"
            )
            return False

        form_uid = rand(30)

        self._forms[form_uid] = {
            "text": premium_emoji.normalize(text),
            "buttons": reply_markup,
            "ttl": self._ttl(ttl),
            "force_me": force_me,
            "always_allow": always_allow,
            "chat": None,
            "message_id": None,
            "photo": photo,
            "uid": form_uid,
        }

        try:
            m = await self._send_inline(form_uid, message)
        except Exception:
            logger.exception("Can't send inline form")
            self._drop_form(form_uid)
            await self._report_inline_error(message)
            return False

        self._forms[form_uid]["chat"] = utils.get_chat_id(m)
        self._forms[form_uid]["message_id"] = m.id
        await self._delete_command(message)

        return form_uid

    async def gallery(
        self,
        caption: Union[str, FunctionType],
        message: Union[Message, int],
        next_handler: FunctionType,
        force_me: bool = False,
        always_allow: bool = False,
        ttl: int = False,
    ) -> Union[bool, str]:  # sourcery skip: raise-specific-error
        """
        Processes inline gallery
            caption
                    Caption for photo,
                    or callable, returning caption
            message
                    Where to send inline.
                    Can be either `Message` or `int`
            next_handler
                    Callback function, which must
                    return url for next photo
            force_me
                    Either this form buttons must be
                    pressed only by owner scope or no
            always_allow
                    Users, that are allowed to press
                    buttons in addition to previous rules
            ttl
                    Time, when the form is going to be unloaded.
                    Unload means, that the form
                    buttons with inline queries and callback queries
                    will become unusable, but
                    buttons with type url will still work as usual.
                    Pay attention, that ttl can't
                    be bigger, than default one (1 day)
                    and must be either `int` or `False`
        """

        if not self._can_send("gallery"):
            return False

        if not isinstance(caption, str) and not callable(caption):
            logger.error("Invalid type for `caption`")
            return False

        if not always_allow:
            always_allow = []

        if not self._valid_send_args(message, force_me, always_allow, ttl):
            return False

        gallery_uid = rand(30)
        btn_call_data = rand(16)

        try:
            photo_url = await next_handler()
            if not isinstance(photo_url, str):
                raise Exception(
                    f"Got invalid result from `next_handler`. "
                    f"Expected `str`, got `{type(photo_url)}`"
                )
        except Exception:
            logger.exception("Error while parsing first photo in gallery")
            return False

        self._galleries[gallery_uid] = {
            "caption": caption,
            "ttl": self._ttl(ttl),
            "force_me": force_me,
            "always_allow": always_allow,
            "chat": None,
            "message_id": None,
            "uid": gallery_uid,
            "photo_url": photo_url,
            "next_handler": next_handler,
            "btn_call_data": btn_call_data,
        }

        self._custom_map[btn_call_data] = {
            "handler": functools.partial(
                custom_next_handler,
                func=next_handler,
                self=self,
                btn_call_data=btn_call_data,
                caption=caption,
            ),
            "always_allow": always_allow,
            "force_me": force_me,
        }

        try:
            m = await self._send_inline(gallery_uid, message)
        except Exception:
            logger.exception("Can't send inline gallery")
            self._drop_gallery(gallery_uid)
            await self._report_inline_error(message)
            return False

        self._galleries[gallery_uid]["chat"] = utils.get_chat_id(m)
        self._galleries[gallery_uid]["message_id"] = m.id
        await self._delete_command(message)

        return gallery_uid
