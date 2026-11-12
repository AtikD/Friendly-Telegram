"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
"""

from .. import loader, utils
from ..miniapp import ui
import asyncio
from datetime import datetime
import io
import json

from telethon.tl.types import Message


@loader.tds
class BackuperMod(loader.Module):
    """Backup everything and anything"""

    strings = {
        "name": "Backuper",
        "backup_caption": "☝️ <b>This is your database backup. Do not give it to anyone, it contains personal info.</b>",
        "reply_to_file": "🚫 <b>Reply to .{} file</b>",
        "db_restored": "🔄 <b>Database updated, restarting...</b>",
        "modules_backup": "🗃 <b>Backup mods ({})</b>",
        "notes_backup": "🗃 <b>Backup notes ({})</b>",
        "mods_restored": "✅ <b>Modes restored, restarting</b>",
        "notes_restored": "✅ <b>Notes restored</b>",
        "p_title": "Back up to Saved Messages",
        "p_db": "Database",
        "p_mods": "List of installed modules",
        "p_notes": "Notes",
        "p_sent": "Sent to Saved Messages",
        "p_db_confirm": "Send the database to Saved Messages? It holds the bot token and your settings, don't share it",
        "p_note": "To restore, reply to a backup file with .restoredb, .restoremods or .restorenotes",
    }

    strings_ru = {
        "backup_caption": "☝️ <b>Это резервная копия базы. Никому её не отдавайте, в ней личные данные.</b>",
        "modules_backup": "🗃 <b>Копия списка модулей ({})</b>",
        "notes_backup": "🗃 <b>Копия заметок ({})</b>",
        "p_title": "Копия в «Избранное»",
        "p_db": "База данных",
        "p_mods": "Список установленных модулей",
        "p_notes": "Заметки",
        "p_sent": "Отправлено в «Избранное»",
        "p_db_confirm": "Отправить базу в «Избранное»? В ней токен бота и ваши настройки, никому её не пересылайте",
        "p_note": "Чтобы восстановить, ответьте на файл копии командой .restoredb, .restoremods или .restorenotes",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🗄"

    def miniapp_page(self) -> list:
        s = self.strings
        return [
            ui.section(
                ui.button("db", s("p_db"), self._p_backup_db, confirm=s("p_db_confirm")),
                ui.button("mods", s("p_mods"), self._p_backup_mods),
                ui.button("notes", s("p_notes"), self._p_backup_notes),
                title=s("p_title"),
                note=s("p_note"),
            )
        ]

    async def _p_send(self, data, extension: str, caption: str) -> str:
        file = io.BytesIO(json.dumps(data).encode("utf-8"))
        file.name = f"ftg-{extension}-backup-{datetime.now().strftime('%d-%m-%Y-%H-%M')}.{extension}"
        await self._client.send_file("me", file, caption=caption)
        return self.strings("p_sent")

    async def _p_backup_db(self) -> str:
        return await self._p_send(self._db, "db", self.strings("backup_caption"))

    async def _p_backup_mods(self) -> str:
        loaded = self._db.get("friendly-telegram.modules.loader", "loaded_modules", [])
        return await self._p_send(
            {"loaded": loaded, "unloaded": []}, "mods", self.strings("modules_backup").format(len(loaded))
        )

    async def _p_backup_notes(self) -> str:
        notes = self._db.get("friendly-telegram.modules.notes", "notes", [])
        return await self._p_send(notes, "notes", self.strings("notes_backup").format(len(notes)))

    async def client_ready(self, client, db):
        self._db = db
        self._client = client

    # Database holds the bot token and security groups, module list leads to
    # code loading: backups and restores are owner-only
    @loader.owner
    async def backupdbcmd(self, message: Message) -> None:
        """Create database backup [will be sent in pm]"""
        txt = io.BytesIO(json.dumps(self._db).encode("utf-8"))
        txt.name = f"ftg-db-backup-{datetime.now().strftime('%d-%m-%Y-%H-%M')}.db"
        await self._client.send_file("me", txt, caption=self.strings("backup_caption"))
        await message.delete()

    @loader.owner
    async def restoredbcmd(self, message: Message) -> None:
        """Restore database from file"""
        reply = await message.get_reply_message()
        if not reply or not reply.media:
            await utils.answer(
                message, self.strings("reply_to_file", message).format("db")
            )
            await asyncio.sleep(3)
            await message.delete()
            return

        file = await message.client.download_file(reply.media)
        decoded_text = json.loads(file.decode("utf-8"))
        self._db.clear()
        self._db.update(**decoded_text)
        self._db.save()
        await utils.answer(message, self.strings("db_restored", message))
        await self.allmodules.commands["restart"](await message.respond("_"))

    @loader.owner
    async def backupmodscmd(self, message: Message) -> None:
        """Create backup of mods"""
        data = json.dumps(
            {
                "loaded": self._db.get(
                    "friendly-telegram.modules.loader", "loaded_modules", []
                ),
                "unloaded": [],
            }
        )
        txt = io.BytesIO(data.encode("utf-8"))
        txt.name = f"ftg-mods-{datetime.now().strftime('%d-%m-%Y-%H-%M')}.mods"
        await self._client.send_file(
            utils.get_chat_id(message),
            txt,
            caption=self.strings("modules_backup", message).format(
                len(
                    self._db.get(
                        "friendly-telegram.modules.loader", "loaded_modules", []
                    )
                )
            ),
        )
        await message.delete()

    @loader.owner
    async def restoremodscmd(self, message: Message) -> None:
        """<reply to file> - Restore mods from backup"""
        reply = await message.get_reply_message()
        if not reply or not reply.media:
            await utils.answer(
                message, self.strings("reply_to_file", message).format("mods")
            )
            await asyncio.sleep(3)
            await message.delete()
            return

        file = await message.client.download_file(reply.media)
        decoded_text = json.loads(file.decode("utf-8"))
        self._db.set(
            "friendly-telegram.modules.loader", "loaded_modules", decoded_text["loaded"]
        )
        self._db.set(
            "friendly-telegram.modules.loader",
            "unloaded_modules",
            decoded_text["unloaded"],
        )
        self._db.save()
        await utils.answer(message, self.strings("mods_restored", message))
        await self.allmodules.commands["restart"](await message.respond("_"))

    async def backupnotescmd(self, message: Message) -> None:
        """Create the backup of notes"""
        data = json.dumps(self._db.get("friendly-telegram.modules.notes", "notes", []))
        txt = io.BytesIO(data.encode("utf-8"))
        txt.name = f"ftg-notes-{datetime.now().strftime('%d-%m-%Y-%H-%M')}.notes"
        await self._client.send_file(
            utils.get_chat_id(message),
            txt,
            caption=self.strings("notes_backup", message).format(
                len(self._db.get("friendly-telegram.modules.notes", "notes", []))
            ),
        )
        await message.delete()

    async def restorenotescmd(self, message: Message) -> None:
        """<reply to file> - Restore notes from backup"""
        reply = await message.get_reply_message()
        if not reply or not reply.media:
            await utils.answer(
                message, self.strings("reply_to_file", message).format("notes")
            )
            await asyncio.sleep(3)
            await message.delete()
            return

        file = await message.client.download_file(reply.media)
        decoded_text = json.loads(file.decode("utf-8"))
        self._db.set("friendly-telegram.modules.notes", "notes", decoded_text)
        self._db.save()
        await utils.answer(message, self.strings("notes_restored", message))
