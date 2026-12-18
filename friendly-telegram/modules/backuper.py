"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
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
        "bad_file": "🚫 <b>This is not a .{} backup, nothing was changed</b>",
        "db_restored": "🔄 <b>Database updated, restarting...</b>",
        "modules_backup": "🗃 <b>Backup mods ({})</b>",
        "notes_backup": "🗃 <b>Backup notes ({})</b>",
        "mods_restored": "✅ <b>Mods restored, restarting</b>",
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
        "_cls_doc": "Резервные копии базы, модулей и заметок",
        "_cmd_doc_backupdb": "Сделать копию базы (придёт в личку)",
        "_cmd_doc_restoredb": "<ответ на файл> - Восстановить базу из файла",
        "_cmd_doc_backupmods": "Сделать копию списка модулей",
        "_cmd_doc_restoremods": "<ответ на файл> - Восстановить модули из копии",
        "_cmd_doc_backupnotes": "Сделать копию заметок",
        "_cmd_doc_restorenotes": "<ответ на файл> - Восстановить заметки из копии",
        "backup_caption": "☝️ <b>Это резервная копия базы. Никому её не отдавайте, в ней личные данные.</b>",
        "reply_to_file": "🚫 <b>Ответьте на файл .{}</b>",
        "bad_file": "🚫 <b>Это не копия .{}, ничего не изменено</b>",
        "db_restored": "🔄 <b>База обновлена, перезапускаюсь...</b>",
        "mods_restored": "✅ <b>Модули восстановлены, перезапускаюсь</b>",
        "notes_restored": "✅ <b>Заметки восстановлены</b>",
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

    async def _p_send(self, data, extension: str, caption: str, chat="me") -> str:
        """Send `data` as a JSON backup file. Shared by the page and the commands"""
        file = io.BytesIO(json.dumps(data).encode("utf-8"))
        file.name = f"ftg-{extension}-backup-{datetime.now().strftime('%d-%m-%Y-%H-%M')}.{extension}"
        await self._client.send_file(chat, file, caption=caption)
        return self.strings("p_sent")

    async def _p_backup_db(self) -> str:
        # Always to Saved Messages: it holds the bot token
        return await self._p_send(self._db, "db", self.strings("backup_caption"))

    async def _p_backup_mods(self, chat="me") -> str:
        loaded = self._db.get("friendly-telegram.modules.loader", "loaded_modules", [])
        # Unloaded core modules: a restore must not load them back
        unloaded = self._db.get("friendly-telegram.modules.loader", "unloaded_modules", [])
        return await self._p_send(
            {"loaded": list(loaded), "unloaded": list(unloaded)}, "mods", self.strings("modules_backup").format(len(loaded)), chat
        )

    async def _p_backup_notes(self, chat="me") -> str:
        notes = self._db.get("friendly-telegram.modules.notes", "notes", [])
        return await self._p_send(notes, "notes", self.strings("notes_backup").format(len(notes)), chat)

    @staticmethod
    async def _read_backup(reply):
        """Parsed JSON of the backup file, `None` if it isn't JSON"""
        try:
            return json.loads((await reply.client.download_file(reply.media)).decode("utf-8"))
        except ValueError:  # Not JSON or not UTF-8
            return None

    async def client_ready(self, client, db):
        self._db = db
        self._client = client

    # Database holds the bot token and security groups, module list leads to
    # code loading: backups and restores are owner-only
    @loader.owner
    async def backupdbcmd(self, message: Message) -> None:
        """Create database backup [will be sent in pm]"""
        await self._p_backup_db()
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

        data = await self._read_backup(reply)
        # A database is a dict of owners, each a dict of keys. Anything else
        # (notes or mods backup, broken file) must not replace it
        if (
            not isinstance(data, dict)
            or not data
            or not all(isinstance(v, dict) for v in data.values())
        ):
            await utils.answer(message, self.strings("bad_file", message).format("db"))
            return

        self._db.clear()
        self._db.update(**data)
        self._db.save()
        await utils.answer(message, self.strings("db_restored", message))
        await self.allmodules.commands["restart"](await message.respond("_"))

    @loader.owner
    async def backupmodscmd(self, message: Message) -> None:
        """Create backup of mods"""
        await self._p_backup_mods(utils.get_chat_id(message))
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

        data = await self._read_backup(reply)
        if not isinstance(data, dict) or not all(
            isinstance(data.get(key), list)
            and all(isinstance(x, str) for x in data[key])
            for key in ("loaded", "unloaded")
        ):
            await utils.answer(message, self.strings("bad_file", message).format("mods"))
            return

        self._db.set(
            "friendly-telegram.modules.loader", "loaded_modules", data["loaded"]
        )
        self._db.set(
            "friendly-telegram.modules.loader", "unloaded_modules", data["unloaded"]
        )
        self._db.save()
        await utils.answer(message, self.strings("mods_restored", message))
        await self.allmodules.commands["restart"](await message.respond("_"))

    async def backupnotescmd(self, message: Message) -> None:
        """Create the backup of notes"""
        await self._p_backup_notes(utils.get_chat_id(message))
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

        data = await self._read_backup(reply)
        if not isinstance(data, (dict, list)):  # What .backupnotes saves
            await utils.answer(message, self.strings("bad_file", message).format("notes"))
            return

        self._db.set("friendly-telegram.modules.notes", "notes", data)
        self._db.save()
        await utils.answer(message, self.strings("notes_restored", message))
