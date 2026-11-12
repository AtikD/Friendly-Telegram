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

import asyncio
import atexit
import functools
import logging
import os
import sys
import uuid
import telethon

import git
from git import Repo, GitCommandError
from telethon.tl.types import Message

from .. import loader, miniapp, utils

logger = logging.getLogger(__name__)

# Changes in these files require dependencies reinstallation
DEPENDENCY_FILES = {"pyproject.toml", "uv.lock"}


@loader.tds
class UpdaterMod(loader.Module):
    """Updates itself"""

    strings = {
        "name": "Updater",
        "source": "ℹ️ <b>Read the source code from</b> <a href='{}'>here</a>",
        "restarting_caption": "🔄 <b>Restarting...</b>",
        "downloading": "🔄 <b>Downloading updates...</b>",
        "downloaded": (
            "✅ <b>Downloaded successfully.\n"
            "Please type</b>"
            "<code>.restart</code> <b>to restart the bot.</b>"
        ),
        "already_updated": "✅ <b>Already up to date!</b>",
        "installing": "🔁 <b>Installing updates...</b>",
        "success": "✅ <b>Restart successful!</b>",
        "origin_cfg_doc": "Git origin URL, for where to update from",
        "update_failed": (
            "🚫 <b>Update failed: can't pull from git.</b>\n"
            "<code>{}</code>"
        ),
        "deps_failed": (
            "⚠️ <b>Code is updated, but dependencies were not installed.</b>\n"
            "Run <code>uv sync</code> in the userbot directory, then restart it."
        ),
    }

    def __init__(self):
        self.config = loader.ModuleConfig(
            "GIT_ORIGIN_URL",
            utils.REPO_URL,
            lambda m: self.strings("origin_cfg_doc", m),
        )

    @loader.owner
    async def restartcmd(self, message: Message) -> None:
        """Restarts the userbot"""
        msg = (
            await utils.answer(message, self.strings("restarting_caption", message))
        )[0]
        await self.restart_common(msg)

    async def prerestart_common(self, message: Message) -> None:
        logger.debug(f"Self-update. {sys.executable} -m {utils.get_base_dir()}")

        check = str(uuid.uuid4())
        await self._db.set(__name__, "selfupdatecheck", check)
        await asyncio.sleep(3)
        if self._db.get(__name__, "selfupdatecheck", "") != check:
            raise ValueError("An update is already in progress!")
        self._db.set(__name__, "selfupdatechat", utils.get_chat_id(message))
        await self._db.set(__name__, "selfupdatemsg", message.id)

    async def restart_common(self, message: Message) -> None:
        await self.prerestart_common(message)
        atexit.register(functools.partial(restart, *sys.argv[1:]))
        [handler] = logging.getLogger().handlers
        handler.setLevel(logging.CRITICAL)
        for client in self.allclients:
            # Terminate main loop of all running clients
            # Won't work if not all clients are ready
            if client is not message.client:
                await client.disconnect()
        await message.client.disconnect()

    @loader.owner
    async def downloadcmd(self, message: Message) -> None:
        """Downloads userbot updates"""
        message = await utils.answer(message, self.strings("downloading", message))
        await self.download_common()
        await utils.answer(message, self.strings("downloaded", message))

    async def download_common(self) -> bool:
        """Pull updates from git. Returns `True` if dependencies changed"""
        return await utils.run_sync(self._pull)

    def _pull(self) -> bool:
        root = os.path.dirname(utils.get_base_dir())
        try:
            repo = Repo(root)
        except git.exc.InvalidGitRepositoryError:
            # Installed without git (e.g. from archive): turn it into a clone
            repo = Repo.init(root)
            origin = repo.create_remote("origin", self.config["GIT_ORIGIN_URL"])
            origin.fetch()
            repo.create_head("master", origin.refs.master)
            repo.heads.master.set_tracking_branch(origin.refs.master)
            repo.heads.master.checkout(True)
            return True

        r = repo.remote("origin").pull()
        new_commit = repo.head.commit
        return any(
            d.b_path in DEPENDENCY_FILES
            for info in r
            if info.old_commit
            for d in new_commit.diff(info.old_commit)
        )

    @staticmethod
    async def req_common() -> bool:
        """Install dependencies from uv.lock into the environment of the
        running interpreter. `--inexact` keeps packages, installed by
        modules (`# requires: ...`). Returns `True` on success"""
        logger.debug("Installing new requirements...")
        uv = utils.get_uv()
        if uv is None:
            logger.error(
                "uv is not installed, so dependencies are not updated. "
                "Install uv (https://docs.astral.sh/uv/) and run `uv sync`"
            )
            return False

        try:
            proc = await asyncio.create_subprocess_exec(
                *uv,
                "sync",
                "--frozen",
                "--inexact",
                cwd=os.path.dirname(utils.get_base_dir()),
                env={**os.environ, "UV_PROJECT_ENVIRONMENT": sys.prefix},
            )
            rc = await proc.wait()
        except OSError:
            logger.exception("Req install failed")
            return False

        if rc != 0:
            logger.error(f"`uv sync` failed with code {rc}")

        return rc == 0

    @loader.owner
    async def updatecmd(self, message: Message, hard: bool = False) -> None:
        """Downloads userbot updates"""
        if hard:
            # Local changes break `git pull`, so drop them and try once more
            await utils.run_sync(
                Repo(os.path.dirname(utils.get_base_dir())).git.reset, "--hard", "HEAD"
            )

        try:
            msgs = await utils.answer(message, self.strings("downloading", message))
        except telethon.errors.rpcerrorlist.MessageNotModifiedError:
            msgs = [message]

        try:
            req_update = await self.download_common()
        except GitCommandError as e:
            if not hard:
                return await self.updatecmd(msgs[0], True)

            return await utils.answer(
                msgs,
                self.strings("update_failed", message).format(
                    utils.escape_html(str(e).strip())
                ),
            )

        try:
            message = (await utils.answer(msgs, self.strings("installing", message)))[0]
        except telethon.errors.rpcerrorlist.MessageNotModifiedError:
            message = msgs[0]

        if req_update and not await self.req_common():
            # Restart with old dependencies may break the userbot
            return await utils.answer(message, self.strings("deps_failed", message))

        await self.restart_common(message)

    @loader.unrestricted
    async def sourcecmd(self, message: Message) -> None:
        """Links the source code of this project"""
        await utils.answer(
            message,
            self.strings("source", message).format(self.config["GIT_ORIGIN_URL"]),
        )

    async def client_ready(self, client, db):
        self._db = db
        self._me = await client.get_me()
        self._client = client

        if (
            db.get(__name__, "selfupdatechat") is not None
            and db.get(__name__, "selfupdatemsg") is not None
        ):
            try:
                await self.update_complete(client)
            except Exception:
                logger.exception("Failed to complete update!")

        self._db.set(__name__, "selfupdatechat", None)
        self._db.set(__name__, "selfupdatemsg", None)

    async def update_complete(self, client):
        logger.debug("Self update successful! Edit message")
        msg = self.strings("success")

        await client.edit_message(
            self._db.get(__name__, "selfupdatechat"),
            self._db.get(__name__, "selfupdatemsg"),
            msg,
        )


def restart(*argv):
    # `execl` keeps children alive, so stop the mini app tunnel explicitly
    miniapp.kill_all()
    os.execl(  # skipcq: BAN-B606
        sys.executable,  # skipcq: BAN-B606
        sys.executable,  # skipcq: BAN-B606
        "-m",  # skipcq: BAN-B606
        os.path.relpath(utils.get_base_dir()),  # skipcq: BAN-B606
        *argv,  # skipcq: BAN-B606
    )  # skipcq: BAN-B606
