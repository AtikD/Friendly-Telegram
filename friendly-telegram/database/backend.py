import asyncio
import logging


from telethon.tl.custom import Message as CustomMessage
from telethon.tl.functions.channels import CreateChannelRequest, EditTitleRequest
from telethon.tl.types import Message
import json
import os
import time

from .. import utils

# Database `config-<user_id>.json` is stored in the repo root
ORIGIN = os.path.dirname(utils.get_base_dir())

logger = logging.getLogger(__name__)


class CloudBackend:
    def __init__(self, client):
        self._client = client
        self._me = None
        self._assets = None
        self._anti_double_asset_lock = asyncio.Lock()
        # Saves run in a thread: never two of them at once on the same tmp file
        self._write_lock = asyncio.Lock()
        self._assets_already_exists = False

    async def init(self):
        self._me = await self._client.get_me(True)
        self._db_path = os.path.join(ORIGIN, f"config-{self._me.user_id}.json")

    async def _find_asset_channel(self):
        async for dialog in self._client.iter_dialogs(None, ignore_migrated=True):
            if (
                dialog.name == f"friendly-{self._me.user_id}-assets"
                and dialog.is_channel
            ):
                members = await self._client.get_participants(dialog, limit=2)
                if len(members) != 1:
                    continue
                logger.debug(f"Found asset chat! It is {dialog.id}.")
                return dialog.entity

    async def _make_asset_channel(self):
        async with self._anti_double_asset_lock:
            if self._assets_already_exists:
                return await self._find_asset_channel()
            self._assets_already_exists = True
            return (
                await self._client(
                    CreateChannelRequest(
                        f"friendly-{self._me.user_id}-assets",
                        "// Don't touch",
                        megagroup=True,
                    )
                )
            ).chats[0]

    async def do_download(self):
        """
        Attempt to download the database.
        Return the database (as unparsed JSON) or None
        """

        is_base_saved = False
        try:
            with open(self._db_path, "r", encoding="utf-8") as f:
                parsed = json.loads(f.read())

            if not isinstance(parsed, dict):
                # `null` or `[]` is valid JSON, but not a database: the same
                # as a corrupted file
                raise ValueError("The database is not a JSON object")

            data = json.dumps(parsed)
            is_base_saved = True
        except FileNotFoundError:
            data = "{}"
        except OSError:
            # Unreadable (e.g. owned by another user) is not corrupted: starting
            # with an empty database would lose every setting, so stop instead
            logger.critical(
                f"Can't read database {self._db_path}, fix its owner and permissions"
            )
            raise
        except ValueError:  # Invalid JSON or encoding
            # Never overwrite a broken database with an empty one silently:
            # keep it for manual recovery
            broken = f"{self._db_path}.broken-{int(time.time())}"
            os.replace(self._db_path, broken)
            logger.critical(
                f"Database {self._db_path} is corrupted, moved it to {broken}. "
                "Starting with an empty database"
            )
            data = "{}"

        if not is_base_saved:
            chat = [
                chat
                async for chat in self._client.iter_dialogs(None, ignore_migrated=True)
                if chat.name == f"friendly-{self._me.user_id}-data" and chat.is_channel
            ]
            if not chat:
                await self.do_upload(data)
                return data
            await self._client(
                EditTitleRequest(channel=chat[0], title=f"old-{self._me.user_id}-data")
            )
            logger.info("Syncing database...")
            msgs = self._client.iter_messages(entity=chat[0], reverse=True)

            data = ""
            lastdata = ""

            async for msg in msgs:
                if isinstance(msg, Message):
                    data += lastdata
                    lastdata = msg.message
                else:
                    logger.debug(f"Found service message {msg}")
            await self.do_upload(data)

        return data

    async def do_upload(self, data):
        """
        Attempt to upload the database.
        Return True or throw
        """

        # Disk I/O and fsync don't block the event loop. The lock keeps the
        # order of saves: the last serialized data is written last
        async with self._write_lock:
            await utils.run_sync(self._write, data)

        return True

    def _write(self, data):
        # Write to a temporary file and atomically replace the database, so a
        # crash or a full disk in the middle of writing can't corrupt it.
        # The database holds the bot token, so it is readable only by owner
        data = self._pretty(data)
        tmp = f"{self._db_path}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data or "{}")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self._db_path)

    @staticmethod
    def _pretty(data):
        # Human-readable file: indented, non-ASCII (Cyrillic, emoji) kept as is.
        # Data that isn't valid JSON (legacy channel migration) is written raw
        try:
            return json.dumps(json.loads(data or "{}"), indent=2, ensure_ascii=False) + "\n"
        except ValueError:
            return data

    async def store_asset(self, message):
        if not self._assets:
            self._assets = await self._find_asset_channel()

        if not self._assets:
            self._assets = await self._make_asset_channel()

        return (
            (await self._client.send_message(self._assets, message)).id
            if isinstance(message, (Message, CustomMessage))
            else (
                await self._client.send_message(
                    self._assets, file=message, force_document=True
                )
            ).id
        )

    async def fetch_asset(self, id_):
        if not self._assets:
            self._assets = await self._find_asset_channel()

        if not self._assets:
            return None

        ret = await self._client.get_messages(self._assets, ids=[id_])

        if not ret:
            return None

        return ret[0]
