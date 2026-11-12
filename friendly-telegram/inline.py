"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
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
from aiogram.methods import GetUpdates
from aiogram.types import (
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
from telethon.errors.rpcerrorlist import InputUserDeactivatedError, YouBlockedUserError
from telethon.tl.functions.contacts import UnblockRequest
from telethon.tl.types import Message
from telethon.utils import get_display_name

from . import utils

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

    form["buttons"] = reply_markup
    if isinstance(force_me, bool):
        form["force_me"] = force_me
    if isinstance(always_allow, list):
        form["always_allow"] = always_allow

    try:
        await self.bot.edit_message_text(
            text=text,
            inline_message_id=inline_message_id or query.inline_message_id,
            parse_mode="HTML",
            link_preview_options=LinkPreviewOptions(
                is_disabled=disable_web_page_preview
            ),
            reply_markup=self._generate_markup(form_uid),
        )
    except TelegramRetryAfter as e:
        logger.info(f"Sleeping {e.retry_after}s on aiogram FloodWait...")
        await asyncio.sleep(e.retry_after)
        return await edit(
            text,
            reply_markup,
            force_me,
            always_allow,
            self,
            query,
            form,
            form_uid,
            inline_message_id,
            disable_web_page_preview,
        )
    except TelegramBadRequest as e:
        if "message is not modified" in e.message:
            # Just remove preloader from user's button
            await _silent_answer(query)
        elif "MESSAGE_ID_INVALID" in e.message or "not found" in e.message:
            await _silent_answer(
                query, "I should have edited some message, but it is deleted :("
            )
        else:
            raise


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
        await call.answer("Error occurred", show_alert=True)
        return

    if not new_url:
        await call.answer("No photos left", show_alert=True)
        return

    _caption = caption() if callable(caption) else caption

    try:
        await self.bot.edit_message_media(
            inline_message_id=call.inline_message_id,
            media=InputMediaPhoto(media=new_url, caption=_caption, parse_mode="HTML"),
            reply_markup=_next_markup(btn_call_data),
        )
    except Exception:
        logger.exception("Exception while trying to edit media")
        await call.answer("Error occurred", show_alert=True)
        return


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
        del self._forms[form_uid]
    except Exception:
        return False

    return True


async def unload(self: Any = None, form_uid: Any = None) -> bool:
    """
    Params `self`, `form_uid` are
    for internal use only, do not try to pass them
    """
    try:
        del self._forms[form_uid]
    except Exception:
        return False

    return True


async def answer(
    text: str = None,
    mod: Any = None,
    message: AiogramMessage = None,
    parse_mode: str = "HTML",
    disable_web_page_preview: bool = True,
    **kwargs,
) -> bool:
    """Send message to the chat of `message` via inline bot.
    Kept for backward compatibility, in aiogram 3 `message.answer` works natively"""
    try:
        await mod.bot.send_message(
            chat_id=message.chat.id,
            text=text,
            parse_mode=parse_mode,
            link_preview_options=LinkPreviewOptions(
                is_disabled=disable_web_page_preview
            ),
            **kwargs,
        )
    except Exception:
        return False

    return True


class InlineManager:
    def __init__(self, client, db, allmodules) -> None:
        """Initialize InlineManager to create forms"""
        self._client = client
        self._db = db
        self._allmodules = allmodules

        self._token = db.get("geektg.inline", "bot_token", False)

        self._forms = {}
        self._galleries = {}
        self._custom_map = {}

        self.fsm = {}

        self._markup_ttl = 60 * 60 * 24

        self.init_complete = False
        self.started_at = 0

        self.bot = None
        self._dp = None
        self._task = None
        self._cleaner_task = None
        self._revoking = False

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

    def check_inline_security(self, func, user):
        """Checks if user with id `user` is allowed to run function `func`.

        Owners are always allowed. Others need a matching `@allow:` line in
        the docstring and no matching `@restrict:` line"""
        if user in self._owners():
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

            if "20" in r.raw_text:
                return False

            await m.delete()
            await r.delete()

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
                    del self._forms[form_uid]

            for gallery_uid, gallery in self._galleries.copy().items():
                if gallery["ttl"] < now:
                    del self._galleries[gallery_uid]
                    self._custom_map.pop(gallery["btn_call_data"], None)

            await asyncio.sleep(10)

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

    async def _message_handler(self, message: AiogramMessage) -> None:
        """Processes incoming messages"""
        if message.chat.type != "private":
            return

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

        for task in (self._task, self._cleaner_task):
            if task is not None and task is not asyncio.current_task():
                task.cancel()

        if self.bot is not None:
            await self.bot.session.close()

    def _generate_markup(
        self, form_uid: Union[str, list], buttons: list = False
    ) -> InlineKeyboardMarkup:
        """Generate markup for form

        `form_uid` is either uid of existing form, or list of button rows"""
        if isinstance(form_uid, str):
            rows = buttons or self._forms[form_uid]["buttons"]
        else:
            rows = form_uid or []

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

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    async def _inline_help(self, inline_query: InlineQuery) -> None:
        """Answer empty inline query with the list of available inline commands"""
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
                if not self.check_inline_security(fun, inline_query.from_user.id):
                    continue

                # Retrieve docs from func
                doc = utils.escape_html(
                    "\n".join(
                        [
                            line.strip()
                            for line in (inspect.getdoc(fun) or "").splitlines()
                            if not line.strip().startswith("@")
                        ]
                    )
                )

                _help += f"🎹 <code>@{self.bot_username} {name}</code> - {doc}\n"

        icmds = len(_help.splitlines()) or "no"
        itext = (
            "😔 There is no available inline commands."
            if not _help
            else f"<b>ℹ️ Available inline commands:</b>\n\n{_help}"
        )

        await inline_query.answer(
            [
                InlineQueryResultArticle(
                    id=rand(20),
                    title="Show available inline commands",
                    description=f"You have {icmds} available commands",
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

        # If we didn't get any query, return help
        if not query:
            return await self._inline_help(inline_query)

        # First, dispatch all registered inline handlers
        for mod in self._allmodules.modules:
            if (
                not hasattr(mod, "inline_handlers")
                or not isinstance(mod.inline_handlers, dict)
                or not mod.inline_handlers
            ):
                continue

            instance = GeekInlineQuery(inline_query)

            for query_text, query_func in mod.inline_handlers.items():
                if query.split()[0].lower() == query_text.lower() and (
                    self.check_inline_security(query_func, inline_query.from_user.id)
                ):
                    try:
                        await query_func(instance)
                    except Exception:
                        logger.exception("Error on running inline watcher!")

        # Process forms
        for form in self._forms.copy().values():
            for button in array_sum(form.get("buttons", [])):
                if (
                    "_switch_query" in button
                    and "input" in button
                    and button["_switch_query"] == query.split()[0]
                    and inline_query.from_user.id
                    in self._owners() + form["always_allow"]
                ):
                    await inline_query.answer(
                        [
                            InlineQueryResultArticle(
                                id=rand(20),
                                title=button["input"],
                                description="⚠️ Please, do not remove identifier!",
                                input_message_content=InputTextMessageContent(
                                    message_text="🔄 <b>Transferring value to userbot...</b>\n"
                                    "<i>This message is gonna be deleted...</i>",
                                    parse_mode="HTML",
                                    link_preview_options=LinkPreviewOptions(
                                        is_disabled=True
                                    ),
                                ),
                            )
                        ],
                        cache_time=60,
                    )
                    return

        # Process galleries
        for gallery in self._galleries.copy().values():
            if (
                inline_query.from_user.id in self._owners() + gallery["always_allow"]
                and query == gallery["uid"]
            ):
                caption = gallery["caption"]
                caption = caption() if callable(caption) else caption

                await inline_query.answer(
                    [
                        InlineQueryResultPhoto(
                            id=rand(20),
                            title="Toss a coin",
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
                return

        # If we don't know, what this query is for, just ignore it
        if query not in self._forms:
            return

        form = self._forms[query]

        # Otherwise, answer it with templated form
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

    def _is_allowed(self, user_id: int, form: dict) -> bool:
        return (
            not form["force_me"]
            or user_id in self._owners()
            or user_id in form["always_allow"]
        )

    async def _callback_query_handler(
        self, query: CallbackQuery, reply_markup: List[List[dict]] = None
    ) -> None:
        """Callback query handler (buttons' presses)"""
        # First, dispatch all registered callback handlers
        for mod in self._allmodules.modules:
            if (
                not hasattr(mod, "callback_handlers")
                or not isinstance(mod.callback_handlers, dict)
                or not mod.callback_handlers
            ):
                continue

            for query_func in mod.callback_handlers.values():
                if self.check_inline_security(query_func, query.from_user.id):
                    try:
                        await query_func(query)
                    except Exception:
                        logger.exception("Error on running callback watcher!")
                        await _silent_answer(
                            query,
                            "Error occured while processing request. More info in logs",
                            show_alert=True,
                        )
                        return

        for form_uid, form in self._forms.copy().items():
            for button in array_sum(form.get("buttons", [])):
                if button.get("_callback_data", None) != query.data:
                    continue

                if not self._is_allowed(query.from_user.id, form):
                    await _silent_answer(query, "You are not allowed to press this button!")
                    return

                call = InlineCall(query)
                call.delete = functools.partial(
                    delete, self=self, form=form, form_uid=form_uid
                )
                call.unload = functools.partial(unload, self=self, form_uid=form_uid)
                call.edit = functools.partial(
                    edit, self=self, query=query, form=form, form_uid=form_uid
                )
                call.form = {"id": form_uid, **form}

                try:
                    return await button["callback"](
                        call,
                        *button.get("args", []),
                        **button.get("kwargs", {}),
                    )
                except Exception:
                    logger.exception("Error on running callback watcher!")
                    await _silent_answer(
                        query,
                        "Error occurred while processing request. More info in logs",
                        show_alert=True,
                    )
                    return

        if query.data in self._custom_map:
            if not self._is_allowed(query.from_user.id, self._custom_map[query.data]):
                await _silent_answer(query, "You are not allowed to press this button!")
                return

            await self._custom_map[query.data]["handler"](query)
            return

    async def _chosen_inline_handler(
        self, chosen_inline_query: ChosenInlineResult
    ) -> None:
        query = chosen_inline_query.query

        for form_uid, form in self._forms.copy().items():
            for button in array_sum(form.get("buttons", [])):
                if (
                    "_switch_query" in button
                    and "input" in button
                    and button["_switch_query"] == query.split()[0]
                    and chosen_inline_query.from_user.id
                    in self._owners() + form["always_allow"]
                ):
                    query = query.split(maxsplit=1)[1] if len(query.split()) > 1 else ""

                    call = InlineCall(chosen_inline_query)
                    call.delete = functools.partial(
                        delete, self=self, form=form, form_uid=form_uid
                    )
                    call.unload = functools.partial(unload, self=self, form_uid=form_uid)
                    call.edit = functools.partial(
                        edit,
                        self=self,
                        query=chosen_inline_query,
                        form=form,
                        form_uid=form_uid,
                    )
                    call.form = {"id": form_uid, **form}

                    try:
                        return await button["handler"](
                            call,
                            query,
                            *button.get("args", []),
                            **button.get("kwargs", {}),
                        )
                    except Exception:
                        logger.exception(
                            "Exception while running chosen query watcher!"
                        )
                        return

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
        reply_markup = _normalize_markup(reply_markup)

        if always_allow is None:
            always_allow = []

        if not isinstance(text, str):
            logger.error("Invalid type for `text`")
            return False

        if not isinstance(message, (Message, int)):
            logger.error("Invalid type for `message`")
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

        if not isinstance(force_me, bool):
            logger.error("Invalid type for `force_me`")
            return False

        if not isinstance(always_allow, list):
            logger.error("Invalid type for `always_allow`")
            return False

        if not isinstance(ttl, int) and ttl:
            logger.error("Invalid type for `ttl`")
            return False

        form_uid = rand(30)

        self._forms[form_uid] = {
            "text": text,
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
            del self._forms[form_uid]
            await self._report_inline_error(message)
            return False

        self._forms[form_uid]["chat"] = utils.get_chat_id(m)
        self._forms[form_uid]["message_id"] = m.id
        if isinstance(message, Message):
            await message.delete()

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

        if not isinstance(caption, str) and not callable(caption):
            logger.error("Invalid type for `caption`")
            return False

        if not isinstance(message, (Message, int)):
            logger.error("Invalid type for `message`")
            return False

        if not isinstance(force_me, bool):
            logger.error("Invalid type for `force_me`")
            return False

        if always_allow and not isinstance(always_allow, list):
            logger.error("Invalid type for `always_allow`")
            return False

        if not always_allow:
            always_allow = []

        if not isinstance(ttl, int) and ttl:
            logger.error("Invalid type for `ttl`")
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
            del self._galleries[gallery_uid]
            del self._custom_map[btn_call_data]
            await self._report_inline_error(message)
            return False

        self._galleries[gallery_uid]["chat"] = utils.get_chat_id(m)
        self._galleries[gallery_uid]["message_id"] = m.id
        if isinstance(message, Message):
            await message.delete()

        return gallery_uid


if __name__ == "__main__":
    raise Exception("This file must be called as a module")
