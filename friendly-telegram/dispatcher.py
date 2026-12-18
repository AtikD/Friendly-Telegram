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
import collections
import copy
import logging
import re
import traceback

import telethon
from telethon import types
from telethon.extensions import html

from . import utils, main, security, loader
from .premium_emoji import core_replies


def _decrement_ratelimit(delay, data, key, severity):
    def inner():
        value = data.get(key, 0) - severity
        if value > 0:
            data[key] = value
        else:
            data.pop(key, None)  # Don't keep every chat and user forever

    asyncio.get_running_loop().call_later(delay, inner)


def _split_grep(text):
    """Split `<command> | grep <pattern> [-v <excluded>]` (or `| grep -v
    <excluded>`) into (command, found, pattern, excluded). The last `| grep`
    counts, so the command's own arguments may contain one"""
    found = None
    for found in re.finditer(r"\s*\|\s*grep\s+", text):
        pass

    if found is None:
        return text, False, "", ""

    pattern, excluded = text[found.end():], ""
    exclusion = re.search(r"(?:^|\s)-v\s+", pattern)
    if exclusion:
        pattern, excluded = pattern[: exclusion.start()], pattern[exclusion.end():]

    return text[: found.start()], True, pattern.strip(), excluded.strip()


def _grepped(method, process):
    """`method` (`edit`/`reply`/`respond` of a message) that keeps only the
    lines chosen by `| grep`. `process` filters HTML. `utils.answer` filters
    before parsing and calls `_grep_original` itself"""

    async def wrapper(text=None, *args, **kwargs):
        if isinstance(text, str):
            parse_mode = kwargs.pop("parse_mode", None)
            if callable(parse_mode):
                # Already parsed text: back to HTML, so formatting stays
                text = html.unparse(*parse_mode(text))
            # The client's parse mode: HTML, with premium emoji
            text = process(text)
        return await method(text, *args, **kwargs)

    wrapper._grep_original = method
    return wrapper


class CommandDispatcher:
    def __init__(self, modules, db, no_nickname=False):
        self._modules = modules
        self._db = db
        self.security = security.SecurityManager(db)
        self.no_nickname = no_nickname
        self._ratelimit_storage_user = collections.defaultdict(int)
        self._ratelimit_storage_chat = collections.defaultdict(int)
        self._ratelimit_max_user = db.get(__name__, "ratelimit_max_user", 30)
        self._ratelimit_max_chat = db.get(__name__, "ratelimit_max_chat", 100)
        self.check_security = self.security.check

    async def init(self, client):
        await self.security.init(client)
        me = await client.get_me()
        self._me = me.id
        self._cached_username = me.username.lower() if me.username else str(me.id)

    async def _handle_ratelimit(self, message, func):
        if await self.security.check(
            message, security.OWNER | security.SUDO | security.SUPPORT
        ):
            return True
        func = getattr(func, "__func__", func)
        ret = True
        chat = self._ratelimit_storage_chat[message.chat_id]
        if message.sender_id:
            user = self._ratelimit_storage_user[message.sender_id]
            severity = (5 if getattr(func, "ratelimit", False) else 2) * (
                (user + chat) // 30 + 1
            )
            user += severity
            self._ratelimit_storage_user[message.sender_id] = user
            if user > self._ratelimit_max_user:
                ret = False

            _decrement_ratelimit(
                self._ratelimit_max_user * severity,
                self._ratelimit_storage_user,
                message.sender_id,
                severity,
            )
        else:
            severity = (5 if getattr(func, "ratelimit", False) else 2) * (
                chat // 15 + 1
            )

        chat += severity
        self._ratelimit_storage_chat[message.chat_id] = chat

        if chat > self._ratelimit_max_chat:
            ret = False

        _decrement_ratelimit(
            self._ratelimit_max_chat * severity,
            self._ratelimit_storage_chat,
            message.chat_id,
            severity,
        )

        return ret

    async def handle_command(self, event):
        """Handle all commands"""
        if not hasattr(event, "message") or not hasattr(event.message, "message"):
            return

        # Fix bug when after reacting message command gets executed
        if getattr(event, "reactions", False):
            return

        # Empty string evaluates to False, so the `or` activates
        prefix = self._db.get(main.__name__, "command_prefix", False) or "."
        if isinstance(prefix, list):
            prefix = prefix[0]
            self._db.set(main.__name__, "command_prefix", prefix)

        change = loader.LAYOUT_SWITCH

        if event.message.message.startswith(prefix):
            translated = False
        elif event.message.message.startswith(str.translate(prefix, change)):
            prefix = str.translate(prefix, change)
            translated = True
        else:
            return

        logging.debug("Incoming command!")

        if event.sticker or event.dice or event.audio:
            logging.debug("Ignoring invisible or potentially forwarded command.")
            return

        if event.via_bot_id:
            logging.debug("Ignoring inline bot.")
            return

        # The command is handled before watchers, which get the same message
        # object (`handle_incoming`), so change only a copy: text, entities
        # and `edit`/`reply` (grep) of the original stay untouched
        message = copy.copy(event.message)
        if message.entities:
            message.entities = [copy.copy(ent) for ent in message.entities]

        blacklist_chats = self._db.get(main.__name__, "blacklist_chats", [])
        whitelist_chats = self._db.get(main.__name__, "whitelist_chats", [])
        whitelist_modules = self._db.get(main.__name__, "whitelist_modules", [])

        if utils.get_chat_id(message) in blacklist_chats or (
            whitelist_chats and utils.get_chat_id(message) not in whitelist_chats
        ):
            logging.debug("Message is blacklisted")
            return

        if (
            message.out
            and len(message.message) > len(prefix)
            and message.message[: len(prefix) * 2] == prefix * 2
            and message.message != len(message.message) // len(prefix) * prefix
        ):
            # Allow escaping commands using .'s
            entities = utils.relocate_entities(
                message.entities, -len(prefix), message.message
            )
            await message.edit(
                message.message[len(prefix) :], parse_mode=lambda s: (s, entities or ())
            )
            return

        # Not the message itself: a log record would keep it alive in the buffer
        logging.debug("Command message %s in chat %s", message.id, message.chat_id)
        # Make sure we don't get confused about spaces or other stuff in the prefix
        message.message = message.message[len(prefix) :]

        if translated:
            message.message = str.translate(message.message, change)

        if not message.message:
            return  # Message is just the prefix

        utils.relocate_entities(message.entities, -len(prefix))

        try:
            initiator = event.sender_id
        except Exception:
            initiator = 0

        command = message.message.split(maxsplit=1)[0]
        tag = command.split("@", maxsplit=1)

        if len(tag) == 2:
            if tag[1] == "me":
                if not message.out:
                    return
            elif tag[1].lower() != self._cached_username:
                return
        elif (
            event.mentioned
            and event.message is not None
            and event.message.message is not None
            and "@" + self._cached_username not in event.message.message
        ):
            pass
        elif (
            not event.is_private
            and not self.no_nickname
            and not event.out
            and not self._db.get(main.__name__, "no_nickname", False)
            and command not in self._db.get(main.__name__, "nonickcmds", [])
            and initiator not in self._db.get(main.__name__, "nonickusers", [])
        ):
            logging.debug("Ignoring message without nickname")
            return

        txt, func = self._modules.dispatch(tag[0])

        if func is not None:
            if not await self._handle_ratelimit(message, func):
                return

            if not await self.security.check(message, func):
                return

            # An alias or `cmd@name` is replaced by the command's real name
            # of another length: the formatting of the arguments moves too
            shift = len(txt) - len(command)
            if shift:
                for ent in message.entities or ():
                    if ent.offset >= len(command):
                        ent.offset += shift
                    elif ent.offset + ent.length > len(command):
                        ent.length += shift

            message.message = txt + message.message[len(command) :]

            # Not `func.__self__`: a `@staticmethod` command has none
            owner = self._modules.owner_of(func)
            module_name = func.__module__ if owner is None else owner.__module__

            if f"{utils.get_chat_id(message)}.{module_name}" in blacklist_chats:
                logging.debug("Command is blacklisted in chat")
                return

            if (
                whitelist_modules
                and f"{utils.get_chat_id(message)}.{module_name}"
                not in whitelist_modules
            ):  # noqa
                logging.debug("Command is not whitelisted in chat")
                return

            if self._db.get(main.__name__, "grep", False):
                if "||grep" in message.text or "|| grep" in message.text:
                    message.raw_text = message.raw_text.replace(
                        "||grep", "|grep"
                    ).replace("|| grep", "| grep")
                    message.text = message.text.replace("||grep", "|grep").replace(
                        "|| grep", "| grep"
                    )
                    message.message = message.message.replace(
                        "||grep", "|grep"
                    ).replace("|| grep", "| grep")
                else:
                    grep, ungrep = _split_grep(message.raw_text)[1:]
                    command_html, in_html = _split_grep(message.text)[:2]

                    if (grep or ungrep) and in_html:
                        # The setter parses the HTML back into the message
                        message.text = command_html
                    else:
                        grep = ungrep = ""

                    if grep or ungrep:
                        # Lines are matched as HTML with the tags removed,
                        # which is escaped text
                        grep = utils.escape_html(grep)
                        ungrep = utils.escape_html(ungrep)

                        def process_text(text):
                            res = []

                            for line in text.split("\n"):
                                if (
                                    grep
                                    and grep in re.sub("<.*?>", "", line)
                                    and (
                                        not ungrep
                                        or ungrep not in re.sub("<.*?>", "", line)
                                    )
                                ):
                                    # Underline the matches, but never inside
                                    # a tag (`| grep b` and `<b>`)
                                    res.append(
                                        re.sub(
                                            "(<[^>]*>)|" + re.escape(grep),
                                            lambda m: m.group(1) or f"<u>{m.group(0)}</u>",
                                            line,
                                        )
                                    )

                                if (
                                    not grep
                                    and ungrep
                                    and ungrep not in re.sub("<.*?>", "", line)
                                ):
                                    res.append(line)

                            cont = (
                                (f"contain <b>{grep}</b>" if grep else "")
                                + (" and" if grep and ungrep else "")
                                + (
                                    (" do not contain <b>" + ungrep + "</b>")
                                    if ungrep
                                    else ""
                                )
                            )

                            if res:
                                text = f"<i>💬 Lines that {cont}:</i>\n" + (
                                    "\n".join(res)
                                )
                            else:
                                text = f"💬 <i>No lines that {cont}</i>"

                            return text

                        message._grep = process_text
                        for name in ("edit", "reply", "respond"):
                            setattr(
                                message,
                                name,
                                _grepped(getattr(message, name), process_text),
                            )

            try:
                # `<file>`: shipped with the userbot, see `Modules.register_module`
                with core_replies(getattr(owner, "__origin__", None) == "<file>"):
                    await func(message)
            except Exception:
                logging.exception("Command failed")
                txt = f"<b>🚫 Command</b> <code>{prefix}{utils.escape_html(message.message)}</code><b> failed!</b>"
                if self._db.get(main.__name__, "inlinelogs", True):
                    # Without `Traceback (most recent call last):`
                    exc = traceback.format_exc().partition("\n")[2]
                    txt += f"\n\n<b>⛑ Traceback:</b>\n<code>{utils.escape_html(exc)}</code>"
                send = message.edit if message.out else message.reply
                try:
                    # Not through `| grep`: the error must be seen
                    await getattr(send, "_grep_original", send)(txt)
                except Exception:
                    pass

    async def handle_incoming(self, event):
        """Handle all incoming messages"""
        # No log record for every message here and in `handle_deleted`: they
        # push errors out of the log buffer
        message = getattr(event, "message", event)
        blacklist_chats = self._db.get(main.__name__, "blacklist_chats", [])
        whitelist_chats = self._db.get(main.__name__, "whitelist_chats", [])
        whitelist_modules = self._db.get(main.__name__, "whitelist_modules", [])
        chat_id = utils.get_chat_id(message)

        if chat_id in blacklist_chats or (
            whitelist_chats and chat_id not in whitelist_chats
        ):
            logging.debug("Message is blacklisted")
            return

        bl = self._db.get(main.__name__, "disabled_watchers", {})
        is_message = isinstance(message, types.Message)
        watchers = []

        for func in self._modules.watchers:
            owner = self._modules.owner_of(func)
            if owner is None:  # unloaded meanwhile
                continue

            modname = str(owner.__class__.strings["name"])
            if modname in bl and (
                # Switched off everywhere: also for `ChatAction` events,
                # which have no message to check the other rules against
                "*" in bl[modname]
                or is_message
                and (
                    chat_id in bl[modname]
                    or "only_chats" in bl[modname]
                    and message.is_private
                    or "only_pm" in bl[modname]
                    and not message.is_private
                    or "out" in bl[modname]
                    and not message.out
                    or "in" in bl[modname]
                    and message.out
                )
            ):
                logging.debug(f"Ignored watcher of module {modname}")
                continue

            if f"{chat_id}.{owner.__module__}" in blacklist_chats:
                logging.debug("Command is blacklisted in chat")
                continue

            if (
                whitelist_modules
                and f"{chat_id}.{owner.__module__}" not in whitelist_modules
            ):
                logging.debug("Command is not whitelisted in chat")
                continue

            watchers.append(self._run_watcher(func, message))

        # Concurrently, so one slow watcher doesn't hold up the others
        if watchers:
            await asyncio.gather(*watchers)

    @staticmethod
    async def _run_watcher(func, message):
        try:
            await func(message)
        except Exception as e:
            logging.exception(f"Error running watcher {e}")

    async def handle_deleted(self, event):
        """Handle deleted messages and pass them to modules' `deleted_watcher`

        `event` is `telethon.events.MessageDeleted.Event`:
            - `event.deleted_ids` - list of deleted message ids
            - `event.chat_id` - id of channel / supergroup, where messages were
              deleted. Telegram doesn't send it for private chats and basic
              groups, so it is `None` there
        """
        chat_id = (
            telethon.utils.resolve_id(event.chat_id)[0]
            if event.chat_id is not None
            else None
        )

        blacklist_chats = self._db.get(main.__name__, "blacklist_chats", [])
        whitelist_chats = self._db.get(main.__name__, "whitelist_chats", [])

        if chat_id is not None and (
            chat_id in blacklist_chats
            or whitelist_chats
            and chat_id not in whitelist_chats
        ):
            logging.debug("Deleted messages are in blacklisted chat")
            return

        bl = self._db.get(main.__name__, "disabled_watchers", {})

        for func in self._modules.deleted_watchers:
            owner = self._modules.owner_of(func)
            if owner is None:  # unloaded meanwhile
                continue

            modname = str(owner.__class__.strings["name"])
            if modname in bl and (
                "*" in bl[modname] or chat_id is not None and chat_id in bl[modname]
            ):
                logging.debug(f"Ignored deleted watcher of module {modname}")
                continue

            try:
                await func(event)
            except Exception as e:
                logging.exception(f"Error running deleted watcher {e}")
