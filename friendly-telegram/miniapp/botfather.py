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

"""Main mini app of the bot: its url is kept equal to the url of the panel

With a main mini app `t.me/<bot>?startapp=<payload>` opens a page right over any
chat, without a visit to the bot. Its url can be changed only in the menus of
BotFather, the Bot API has no method for it. The real value is asked from
Telegram itself: it returns the url that a client would open.
"""

import asyncio
import logging
import re
from urllib.parse import urlsplit

from telethon.errors import BadRequestError, BotResponseTimeoutError, YouBlockedUserError
from telethon.tl.functions.contacts import UnblockRequest
from telethon.tl.functions.messages import RequestMainWebViewRequest

from .. import utils

logger = logging.getLogger(__name__)

BOTFATHER = "@BotFather"
POLL = 1  # seconds
ATTEMPTS = 15  # polls to wait for an answer of BotFather
MAX_PAGES = 10  # of the bot list

# Buttons are found by meaning: their texts change, and an unknown screen must
# only stop the dialog
SETTINGS = re.compile(r"\bbot settings\b", re.I)
MINI_APP = re.compile(r"\bmini ?app\b", re.I)
EDIT_URL = re.compile(r"\b(url|link)\b", re.I)
ENABLE = re.compile(r"\benable\b", re.I)
NEXT_PAGE = re.compile(r"^\W*»\W*$")
NEVER = re.compile(r"\b(disable|delete|remove|revoke|transfer|turn off)\b", re.I)


class DialogError(Exception):
    """BotFather showed something unexpected"""


async def current_url(client, username):
    """Url of the bot's main mini app, None if there is no main mini app"""
    bot = await client.get_input_entity(username)
    try:
        found = await client(RequestMainWebViewRequest(peer=bot, bot=bot, platform="android"))
    except BadRequestError as e:  # BOT_INVALID and the like
        logger.debug(f"No main mini app: {e}")
        return None
    # The rest of the url is signed data of the user, it must not get anywhere
    url = urlsplit(found.url)
    return f"{url.scheme}://{url.netloc}{url.path}".rstrip("/")


async def ensure(client, username, url) -> bool:
    """Make `url` the main mini app of the bot. Does nothing if it already is"""
    try:
        before = await current_url(client, username)
        if before == url:
            logger.info("Main mini app of the bot is up to date")
            return True

        logger.info(f"Main mini app of the bot: {before or 'not set'}, changing to {url}")
        async with Dialog(client) as dialog:
            await dialog.set_url(username, url)
            for _ in range(5):
                await asyncio.sleep(POLL)
                if await current_url(client, username) == url:
                    logger.info("Main mini app of the bot is set")
                    return True
            raise DialogError(f"the url is still old, {dialog.describe()}")
    except DialogError as e:
        logger.warning(f"Can't set the main mini app in BotFather: {e}")
    except Exception:
        logger.exception("Can't set the main mini app in BotFather")
    return False


class Dialog:
    """Talk with BotFather. He both sends messages and edits the old ones, so
    the state is simply his newest message. Everything is deleted at the end"""

    def __init__(self, client):
        self._client = client
        self._start = 0  # id of the first message of the dialog
        self._sent = set()
        self._seen = set()
        self._screen = None

    async def __aenter__(self):
        await utils.mute(self._client, BOTFATHER)
        return self

    async def __aexit__(self, *_):
        try:
            await self._client.delete_messages(BOTFATHER, list(self._sent | self._seen))
        except Exception as e:
            logger.debug(f"Can't clean up the chat with BotFather: {e}")

    async def set_url(self, username, url):
        await self._send("/mybots")
        for _ in range(MAX_PAGES):
            if button := self._find(lambda text: text.lstrip("@").lower() == username.lower()):
                break
            if not (button := self._find(NEXT_PAGE.search)):
                raise DialogError(f"no such bot, {self.describe()}")
            await self._click(button)
        else:
            raise DialogError("the bot list is too long")

        await self._click(button)
        await self._press(SETTINGS)
        await self._press(MINI_APP)
        # The mini app is on: change its url; off: turn it on. Both ask for the url
        await self._click(self._find(EDIT_URL.search) or self._find(ENABLE.search))
        if not self._waits_for_text() and (button := self._find(ENABLE.search)):
            await self._click(button)  # a confirmation
        if not self._waits_for_text():
            raise DialogError(f"BotFather doesn't ask for the url, {self.describe()}")
        await self._send(url)

    def describe(self) -> str:
        """The current screen, for the log"""
        if self._screen is None:
            return "no answer"
        return f"screen: {self._screen.raw_text[:200]!r}, buttons: {[b.text for b in self._buttons()]}"

    def _buttons(self):
        return [button for row in self._screen.buttons or [] for button in row]

    def _waits_for_text(self) -> bool:
        """He asks to send something: at most a way back is offered"""
        return not any(b.text.strip() and not re.search(r"«|\bback\b|\bcancel\b", b.text, re.I) for b in self._buttons())

    def _find(self, matches):
        return next((b for b in self._buttons() if matches(b.text) and not NEVER.search(b.text)), None)

    async def _press(self, pattern):
        await self._click(self._find(pattern.search))

    async def _click(self, button):
        if button is None:
            raise DialogError(f"no button, {self.describe()}")
        try:
            await button.click()
        except BotResponseTimeoutError:
            pass  # the answer to the press itself is late, the screen is what matters
        await self._changed()

    async def _send(self, text):
        try:
            message = await self._client.send_message(BOTFATHER, text, link_preview=False)
        except YouBlockedUserError:
            await self._client(UnblockRequest(id=BOTFATHER))
            message = await self._client.send_message(BOTFATHER, text, link_preview=False)
        self._start = self._start or message.id
        self._sent.add(message.id)
        await self._changed()

    async def _changed(self):
        """Wait until the newest message of BotFather is another one or edited"""
        old = self._key(self._screen)
        for _ in range(ATTEMPTS):
            await asyncio.sleep(POLL)
            found = [m for m in await self._client.get_messages(BOTFATHER, limit=10, min_id=self._start) if not m.out]
            self._seen |= {m.id for m in found}
            if found and self._key(found[0]) != old:
                self._screen = found[0]
                return
        raise DialogError(f"no answer, {self.describe()}")

    @staticmethod
    def _key(message):
        if message is None:
            return None
        return message.id, message.raw_text, [b.text for row in message.buttons or [] for b in row]
