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

"""Utility functions to help modules do stuff"""

import asyncio
import functools
import importlib.util
import io
import json
import logging
import os
import random
import shlex
import shutil
import string
import sys
from urllib.parse import urlsplit

import telethon
from telethon.tl.custom.message import Message
from telethon.tl.functions.account import UpdateNotifySettingsRequest
from telethon.tl.types import (
    InputPeerNotifySettings,
    PeerUser,
    PeerChat,
    PeerChannel,
    MessageEntityMentionName,
    User,
    MessageMediaWebPage,
)

import git

REPO_URL = "https://github.com/AtikD/Friendly-Telegram"


def get_prefix(db) -> str:
    """The command prefix (`.setprefix`), "." by default. For texts that
    name a command: `.format(prefix=...)` of a `{prefix}update`"""
    prefix = db.get("friendly-telegram.main", "command_prefix", False) or "."
    return prefix[0] if isinstance(prefix, list) else prefix


def read_config() -> dict:
    """`config.json` of the repo root as a dict. A missing or broken file is
    `{}`: it holds only process-level settings, and a broken one mustn't
    stop every start"""
    path = os.path.join(os.path.dirname(get_base_dir()), "config.json")
    try:
        with open(path, "r") as f:
            config = json.load(f)
    except FileNotFoundError:
        return {}
    except (ValueError, OSError) as e:
        logging.warning(f"{path} is unreadable ({e}), using defaults")
        return {}

    if not isinstance(config, dict):
        logging.warning(f"{path} is not a JSON object, using defaults")
        return {}

    return config


def is_url(text: str) -> bool:
    """Whether the text is an http(s) link"""
    try:
        parsed = urlsplit(text)
    except ValueError:  # e.g. "http://[": a broken IPv6 address
        return False

    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def get_platform_name():
    """Get the name of the platform we're running on"""
    return "🪟 Windows" if os.name == "nt" else "📻 VDS"


def get_args(message):
    """Get arguments from message (str or Message), return list of arguments"""
    try:
        message = message.message
    except AttributeError:
        pass

    if not message:
        return False

    message = message.split(maxsplit=1)

    if len(message) <= 1:
        return []

    message = message[1]

    try:
        split = shlex.split(message)
    except ValueError:
        return message  # Cannot split, let's assume that it's just one long message

    return list(filter(lambda x: len(x) > 0, split))


def get_args_raw(message):
    """Get the parameters to the command as a raw string (not split)"""
    try:
        message = message.message
    except AttributeError:
        pass

    if not message:
        return False

    args = message.split(maxsplit=1)

    if len(args) > 1:
        return args[1]

    return ""


def get_args_split_by(message, sep):
    """Split args with a specific sep"""
    raw = get_args_raw(message)
    mess = raw.split(sep)

    return [section.strip() for section in mess if section]


def get_chat_id(message):
    """Get the chat ID, but without -100 if its a channel"""
    return telethon.utils.resolve_id(message.chat_id)[0]


def rand(length):
    """Generate a random string of given length"""
    return "".join(
        [random.choice(string.ascii_letters + string.digits) for _ in range(length)]
    )


def get_version_raw():
    """Get the version of the userbot"""
    from . import main  # Lazy import: `main` imports `utils` itself

    return ".".join(list(map(str, list(main.__version__))))


@functools.lru_cache(maxsize=None)
def _git_info():
    try:
        # Repo of the userbot itself, not of the current working directory
        repo = git.Repo(os.path.dirname(get_base_dir()))
        ver = repo.head.commit.hexsha  # Checked out commit, not the first branch
    except Exception:
        ver = ""
    return ver, f"{REPO_URL}/commit/{ver}" if ver else ""


# What git says when `origin` can't be read without credentials: the repo is
# private, gone, or the SSH key / token is missing
_GIT_NO_ACCESS = (
    "could not read username",
    "terminal prompts disabled",
    "authentication failed",
    "repository not found",
    "permission denied (publickey)",
    "the requested url returned error: 403",
)


def git_no_access(error: Exception) -> bool:
    """`True` if a git error means no access to `origin`"""
    text = str(getattr(error, "stderr", "") or error).lower()
    return any(marker in text for marker in _GIT_NO_ACCESS)


def get_git_info():
    """[commit hash, link to it] of the running build. Cached: an update
    always restarts the process"""
    return list(_git_info())


def get_uv():
    """Get command to run uv: list of args or `None` if uv is not installed"""
    if uv := shutil.which("uv"):
        return [uv]

    if importlib.util.find_spec("uv") is not None:
        return [sys.executable, "-m", "uv"]

    return None


def get_entity_id(entity):
    return telethon.utils.get_peer_id(entity)


def escape_html(text):
    """Pass all untrusted/potentially corrupt input here"""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def emoji(document_id, fallback):
    """HTML of a premium emoji. `fallback` is the usual emoji, it is shown
    if the account has no Telegram Premium"""
    return f'<tg-emoji emoji-id="{int(document_id)}">{fallback}</tg-emoji>'


def escape_quotes(text):
    """Escape quotes to html quotes"""
    return escape_html(text).replace('"', "&quot;")


def get_base_dir():
    """Get directory of the `friendly-telegram` package"""
    return get_dir(__file__)


def get_dir(mod):
    """Get directory of given module"""
    return os.path.abspath(os.path.dirname(os.path.abspath(mod)))


async def get_user(message):
    """Get user who sent message, searching if not found easily"""
    try:
        return await message.client.get_entity(message.sender_id)
    except ValueError:  # Not in database. Lets go looking for them.
        logging.debug("user not in session cache. searching...")

    if isinstance(message.peer_id, PeerUser):
        try:
            await message.client.get_dialogs()
        except telethon.errors.BotMethodInvalidError:
            return None

        return await message.client.get_entity(message.sender_id)

    if isinstance(message.peer_id, (PeerChannel, PeerChat)):
        async for user in message.client.iter_participants(
            message.peer_id, aggressive=True
        ):
            if user.id == message.sender_id:
                return user

        logging.critical("WTF! user isn't in the group where they sent the message")
        return None

    logging.critical("WTF! `peer_id` is not a user, chat or channel")
    return None


def run_sync(func, *args, **kwargs):
    """Run a non-async function in a new thread and return an awaitable"""
    # Returning a coro
    return asyncio.get_running_loop().run_in_executor(
        None, functools.partial(func, *args, **kwargs)
    )


def run_async(loop, coro):
    """Run an async function as a non-async function, blocking till it's done"""
    return asyncio.run_coroutine_threadsafe(coro, loop).result()


def censor(
    obj, to_censor=None, replace_with="redacted_{count}_chars"
):  # pylint: disable=W0102
    # Safe to disable W0102 because we don't touch to_censor, mutably or immutably.
    """May modify the original object, but don't rely on it"""
    if to_censor is None:
        to_censor = ["phone"]

    for k, v in vars(obj).items():
        if k in to_censor:
            setattr(obj, k, replace_with.format(count=len(v)))
        elif k[0] != "_" and hasattr(v, "__dict__"):
            setattr(obj, k, censor(v, to_censor, replace_with))

    return obj


def relocate_entities(entities, offset, text=None):
    """Move all entities by offset (truncating at text)"""
    length = len(text) if text is not None else 0  # TODO: refactor about text=None

    for ent in entities.copy() if entities else ():
        ent.offset += offset
        if ent.offset < 0:
            ent.length += ent.offset
            ent.offset = 0
        if text is not None and ent.offset + ent.length > length:
            ent.length = length - ent.offset
        if ent.length <= 0:
            entities.remove(ent)

    return entities


async def answer(message, response, **kwargs):
    """Use this to give the response to a command"""
    if isinstance(message, list):
        delete_job = asyncio.ensure_future(
            message[0].client.delete_messages(message[0].input_chat, message[1:])
        )
        message = message[0]
    else:
        delete_job = None

    if (
        await message.client.is_bot()
        and isinstance(response, str)
        and len(response) > 4096
    ):
        kwargs.setdefault("asfile", True)

    kwargs.setdefault("link_preview", False)

    edit = message.out

    if not edit:
        kwargs.setdefault(
            "reply_to",
            getattr(message, "reply_to_msg_id", None),
        )

    parse_mode = telethon.utils.sanitize_parse_mode(
        kwargs.pop("parse_mode", message.client.parse_mode)
    )
    if parse_mode is telethon.extensions.html:
        parse_mode = message.client.parse_mode  # HTML too, with premium emoji

    if isinstance(response, str) and not kwargs.pop("asfile", False):
        # `| grep` of the dispatcher: lines are chosen in the HTML, before
        # parsing, so the formatting stays
        grep = getattr(message, "_grep", None)
        if grep is not None:
            response = grep(response)
        txt, ent = parse_mode.parse(response)

        if len(txt) > 4096:
            file = io.BytesIO(txt.encode("utf-8"))
            file.name = "command_result.txt"

            ret = [
                await message.client.send_file(
                    message.peer_id,
                    file,
                    caption="<b>📤 Command output seems to be too long, so it's sent in file.</b>",  # noqa: E501
                ),
            ]

            if message.out:
                await message.delete()

            return ret

        send = message.edit if edit else message.respond
        # Already filtered by `| grep` above
        send = getattr(send, "_grep_original", send)
        ret = [await send(txt, parse_mode=lambda t: (t, ent), **kwargs)]
    elif isinstance(response, Message):
        # Only an own message can be edited (a sudo user's command can't)
        if edit and message.media is None and (
            response.media is None or isinstance(response.media, MessageMediaWebPage)
        ):
            ret = (
                await message.edit(
                    response.message,
                    parse_mode=lambda t: (t, response.entities or []),
                    link_preview=isinstance(response.media, MessageMediaWebPage),
                ),
            )
        else:
            ret = (await message.respond(response, **kwargs),)
    else:
        if isinstance(response, bytes):
            response = io.BytesIO(response)

        if isinstance(response, str):
            response = io.BytesIO(response.encode("utf-8"))

        if name := kwargs.pop("filename", None):
            response.name = name

        if message.media is not None and edit:
            ret = (await message.edit(file=response, **kwargs),)
        else:
            kwargs.setdefault(
                "reply_to",
                getattr(message, "reply_to_msg_id", None),
            )
            ret = (await message.client.send_file(message.chat_id, response, **kwargs),)

    if delete_job:
        await delete_job

    return ret


async def get_target(message, arg_no=0):
    if any(
        isinstance(ent, MessageEntityMentionName) for ent in (message.entities or [])
    ):
        e = sorted(
            filter(lambda x: isinstance(x, MessageEntityMentionName), message.entities),
            key=lambda x: x.offset,
        )[0]
        return e.user_id

    if len(get_args(message)) > arg_no:
        user = get_args(message)[arg_no]
    elif message.is_reply:
        return (await message.get_reply_message()).sender_id
    elif hasattr(message.peer_id, "user_id"):
        user = message.peer_id.user_id
    else:
        return None

    try:
        ent = await message.client.get_entity(user)
    except ValueError:
        return None
    else:
        if isinstance(ent, User):
            return ent.id


async def mute(client, peer):
    """Turn off notifications of a chat forever. A failure is only logged"""
    try:
        await client(
            UpdateNotifySettingsRequest(
                peer=peer,
                settings=InputPeerNotifySettings(mute_until=2**31 - 1),
            )
        )
    except Exception as e:
        logging.warning(f"Can't mute {peer}: {e}")


def merge(a, b):
    """Merge with replace dictionary a to dictionary b"""
    for key in a:
        if key in b:
            if isinstance(a[key], dict) and isinstance(b[key], dict):
                b[key] = merge(a[key], b[key])
            elif isinstance(a[key], list) and isinstance(b[key], list):
                b[key] = list(set(b[key] + a[key]))
            else:
                b[key] = a[key]
        else:
            b[key] = a[key]

    return b
