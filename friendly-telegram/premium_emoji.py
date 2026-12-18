#    Friendly Telegram (telegram userbot)
#    Copyright (C) 2026 AtikD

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

"""Premium (custom) emoji in the messages of the userbot

`HTMLParser` is the parse mode of the client. It understands the tag of Hikka
modules, `<emoji document_id=...>`, and, if the account has Telegram Premium,
replaces usual emoji in the replies of the core modules with the animated ones.
Without Premium Telegram itself shows the usual emoji from inside of a tag.
"""

import asyncio
import contextlib
import contextvars
import logging
import re

from telethon.extensions import html
from telethon.tl.functions.messages import GetStickerSetRequest
from telethon.tl.types import (
    DocumentAttributeCustomEmoji,
    InputStickerSetShortName,
    MessageEntityCode,
    MessageEntityCustomEmoji,
    MessageEntityPre,
)

logger = logging.getLogger(__name__)

# Packs of Telegram, the first one with the emoji wins. The main pack has no
# 🚫, ⚠️, ⚙️ and some others, the second one adds them
PACKS = ("RestrictedEmoji", "NewsEmoji")
MAX_ENTITIES = 100  # in a message, Telegram drops the rest with the formatting

VARIATION = "\ufe0f"
# An emoji next to these is only a part of a longer one
JOINER = "\u200d"
CONTINUES = f"[{JOINER}{VARIATION}\u20e3\U0001f3fb-\U0001f3ff]"

# Symbols of the BMP shown as emoji even without U+FE0F (Emoji_Presentation in
# Unicode's emoji-data.txt). Other single BMP symbols (©, ↩, ▪, ➡, ❤) are text
# by default and are emoji only with U+FE0F
_PRESENTATION_RANGES = (
    (0x231A, 0x231B), (0x23E9, 0x23EC), (0x23F0, 0x23F0), (0x23F3, 0x23F3),
    (0x25FD, 0x25FE), (0x2614, 0x2615), (0x2648, 0x2653), (0x267F, 0x267F),
    (0x2693, 0x2693), (0x26A1, 0x26A1), (0x26AA, 0x26AB), (0x26BD, 0x26BE),
    (0x26C4, 0x26C5), (0x26CE, 0x26CE), (0x26D4, 0x26D4), (0x26EA, 0x26EA),
    (0x26F2, 0x26F3), (0x26F5, 0x26F5), (0x26FA, 0x26FA), (0x26FD, 0x26FD),
    (0x2705, 0x2705), (0x270A, 0x270B), (0x2728, 0x2728), (0x274C, 0x274C),
    (0x274E, 0x274E), (0x2753, 0x2755), (0x2757, 0x2757), (0x2795, 0x2797),
    (0x27B0, 0x27B0), (0x27BF, 0x27BF), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50),
    (0x2B55, 0x2B55),
)


def _text_default(emoji):
    """A single BMP symbol that is an emoji only with U+FE0F"""
    if len(emoji) != 1 or ord(emoji) >= 0x10000:
        return False
    code = ord(emoji)
    return not any(first <= code <= last for first, last in _PRESENTATION_RANGES)


HIKKA_OPEN = re.compile(r"<emoji\s+document_id\s*=\s*[\"']?(\d+)[\"']?\s*>", re.I)
HIKKA_CLOSE = re.compile(r"</emoji\s*>", re.I)

_core_reply = contextvars.ContextVar("core_reply", default=False)


@contextlib.contextmanager
def core_replies(enabled):
    """Messages sent inside are replies of a core module"""
    token = _core_reply.set(enabled)
    try:
        yield
    finally:
        _core_reply.reset(token)


def normalize(text):
    """Turn the tags of Hikka into the ones of Telegram"""
    if not isinstance(text, str) or "<emoji" not in text.lower():
        return text

    return HIKKA_CLOSE.sub("</tg-emoji>", HIKKA_OPEN.sub(r'<tg-emoji emoji-id="\1">', text))


def _utf16_len(text):
    """Offsets of entities are in UTF-16 units"""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


class HTMLParser:
    """Parse mode for Telethon"""

    unparse = staticmethod(html.unparse)

    def __init__(self):
        self._ids = {}
        self._pattern = None
        self._task = None

    def start(self, client):
        """Load the emoji in the background: until then replies keep usual emoji"""
        if self._task is None or self._task.done():
            self._task = asyncio.ensure_future(self.load(client))
        return self._task

    async def load(self, client):
        """Get the animated emoji, if the account has Premium"""
        try:
            if not getattr(await client.get_me(), "premium", False):
                return

            ids = {}
            for name in PACKS:
                pack = await client(GetStickerSetRequest(InputStickerSetShortName(name), hash=0))
                for document in pack.documents:
                    for attribute in document.attributes:
                        if isinstance(attribute, DocumentAttributeCustomEmoji):
                            ids.setdefault(attribute.alt.replace(VARIATION, ""), document.id)
            self.set_emoji(ids)
            logger.info(f"Premium emoji loaded: {len(self._ids)}")
        except Exception as e:
            logger.warning(f"Can't load premium emoji, usual ones are used: {e}")

    def set_emoji(self, ids):
        """`ids`: {emoji: document id}"""
        ids = {emoji.replace(VARIATION, ""): id_ for emoji, id_ in ids.items()}
        self._ids = {emoji: id_ for emoji, id_ in ids.items() if emoji and not emoji.isascii()}
        if not self._ids:
            self._pattern = None
            return

        # The variation selector is optional in texts, except after a symbol
        # that is text by default (plain © stays text). The longest emoji wins
        variants = "|".join(
            re.escape(emoji) + VARIATION
            if _text_default(emoji)
            else "".join(re.escape(char) + VARIATION + "?" for char in emoji)
            for emoji in sorted(self._ids, key=len, reverse=True)
        )
        self._pattern = re.compile(f"(?<!{JOINER})(?:{variants})(?!{CONTINUES})")

    def parse(self, text):
        text, entities = html.parse(normalize(text))
        if text and self._pattern and _core_reply.get():
            entities = self._add_emoji(text, entities)
        return text, entities

    def _add_emoji(self, text, entities):
        # Emoji can't be inside of code, and the chosen ones stay
        taken = [
            (e.offset, e.offset + e.length)
            for e in entities
            if isinstance(e, (MessageEntityCode, MessageEntityPre, MessageEntityCustomEmoji))
        ]
        added = []
        for match in self._pattern.finditer(text):
            if len(entities) + len(added) >= MAX_ENTITIES:
                break
            start = _utf16_len(text[: match.start()])
            length = _utf16_len(match[0])
            if any(start < end and begin < start + length for begin, end in taken):
                continue
            id_ = self._ids[match[0].replace(VARIATION, "")]
            added.append(MessageEntityCustomEmoji(start, length, document_id=id_))

        return sorted(entities + added, key=lambda e: e.offset)
