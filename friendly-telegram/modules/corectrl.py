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

import functools

import telethon
from telethon.tl.types import Message

from .. import loader, main, utils
from ..miniapp import ui


@loader.tds
class CoreMod(loader.Module):
    """Control core userbot settings"""

    strings = {
        "name": "Settings",
        "too_many_args": "🚫 <b>Too many args</b>",
        "blacklisted": "✅ <b>Chat {} blacklisted from userbot</b>",
        "unblacklisted": "✅ <b>Chat {} unblacklisted from userbot</b>",
        "user_blacklisted": "✅ <b>User {} blacklisted from userbot</b>",
        "user_unblacklisted": "✅ <b>User {} unblacklisted from userbot</b>",
        "what_prefix": "❓ <b>What should the prefix be set to?</b>",
        "prefix_incorrect": "🚫 <b>Prefix must be one symbol in length</b>",
        "prefix_set": (
            "✅ <b>Command prefix updated.\n"
            "Type</b> <code>{newprefix}setprefix {oldprefix}</code>"
            "<b>to change it back</b>"
        ),
        "alias_created": "✅ <b>Alias created. Access it with</b> <code>{}</code>",
        "aliases": "<b>Aliases:</b>\n",
        "alias_inactive": "<i>(inactive: no such command now)</i>",
        "no_command": "🚫 <b>Command</b> <code>{}</code> <b>does not exist</b>",
        "alias_args": "🚫 <b>You must provide a command and the alias for it</b>",
        "delalias_args": "🚫 <b>You must provide the alias name</b>",
        "alias_removed": "✅ <b>Alias</b> <code>{}</code> <b>removed.</b>",
        "no_alias": "<b>🚫 Alias</b> <code>{}</code> <b>does not exist</b>",
        "no_pack": "<b>❓ What translation pack should be added?</b>",
        "bad_pack": "<b>🚫 Invalid translation pack specified</b>",
        "trnsl_saved": "<b>✅ Translation pack added</b>",
        "packs_cleared": "<b>✅ Translations cleared</b>",
        "lang_set": "<b>✅ Language changed</b>",
        "db_cleared": "<b>✅ Database cleared</b>",
        "who_user": "❓ <b>Specify a user: id or reply to their message</b>",
        "geek": (
            "🕶 <b>Congrats! You are Geek!</b>\n\n"
            "<b>GeekTG version: {}.{}.{}</b>"
        ),
    }

    # Texts of the page in the control panel (mini app): "p_" keys
    strings.update(
        {
            "p_general": "General",
            "p_prefix": "Command prefix",
            "p_prefix_doc": "One character, like {prefix}setprefix",
            "p_prefix_bad": "Prefix must be exactly one character",
            "p_prefix_set": "Prefix is now {}",
            "p_version": "Version",
            "p_aliases": "Aliases",
            "p_aliases_note": "An alias is another name for a command, like {prefix}addalias",
            "p_alias_new": "New alias",
            "p_alias_ph": "alias command, e.g. h help",
            "p_alias_bad": "Enter two words: the alias and the command",
            "p_alias_no_cmd": "Command {} not found",
            "p_alias_added": "Alias {} added",
            "p_alias_inactive": "Inactive: no such command now",
            "p_chats": "Chats where the userbot is off",
            "p_chats_note": "Commands and watchers don't work there, like {prefix}blacklist",
            "p_chat_new": "Chat id",
            "p_chat_ph": "-1001234567890",
            "p_chat_bad": "Enter a numeric chat id",
            "p_users": "Users who can't run commands",
            "p_users_note": "Like {prefix}blacklistuser",
            "p_user_new": "User",
            "p_user_ph": "id or @username",
            "p_user_self": "You can't block yourself",
            "p_translations": "Translation packs",
            "p_translations_note": "Channels with translations, like {prefix}addtrnsl. New packs are loaded after a restart",
            "p_packs": "Packs",
            "p_pack_new": "Channel",
            "p_pack_bad": "This is not a channel with a translation pack",
            "p_pack_added": "Pack added, restart the userbot to load it",
            "p_packs_clear": "Remove all packs",
            "p_packs_clear_confirm": "Remove all translation packs?",
            "p_cleardb": "Clear the database",
            "p_cleardb_confirm": (
                "Clear the whole database? All settings, module lists, aliases and "
                "security groups will be lost. This can't be undone"
            ),
            "p_cleardb_note": "Factory reset, like {prefix}cleardb. Restart the userbot after it",
            "p_cleared": "Database cleared, restart the userbot",
            "p_add": "Add",
            "p_block": "Block",
            "p_remove": "Remove",
            "p_unblock": "Unblock",
            "p_user_not_found": "Can't find {}",
            "p_not_user": "{} is not a user",
            "p_user_empty": "Enter a user id or @username",
        }
    )

    strings_ru = {
        "_cls_doc": "Основные настройки юзербота",
        "_cmd_doc_ftgver": "Показать версию GeekTG",
        "_cmd_doc_blacklist": "[id] - Отключить юзербота в чате",
        "_cmd_doc_unblacklist": "[id] - Снова включить юзербота в чате",
        "_cmd_doc_blacklistuser": "[id] - Запретить пользователю выполнять команды",
        "_cmd_doc_unblacklistuser": "[id] - Снова разрешить пользователю доступные ему команды",
        "_cmd_doc_setprefix": "<символ> - Сменить префикс команд",
        "_cmd_doc_aliases": "Показать все алиасы",
        "_cmd_doc_addalias": "<алиас> <команда> - Добавить алиас для команды",
        "_cmd_doc_delalias": "<алиас> - Удалить алиас",
        "_cmd_doc_addtrnsl": "<пакет> - Добавить пакет перевода\nПосле этого нужен перезапуск",
        "_cmd_doc_cleartrnsl": "Удалить все пакеты перевода",
        "_cmd_doc_setlang": (
            "[языки] - Сменить язык юзербота и панели\n"
            "Коды ISO 639-1 через пробел, по порядку предпочтения\n"
            "Без аргументов переводы отключаются"
        ),
        "_cmd_doc_cleardb": "Очистить всю базу: полный сброс настроек",
        "too_many_args": "🚫 <b>Слишком много аргументов</b>",
        "blacklisted": "✅ <b>Юзербот выключен в чате {}</b>",
        "unblacklisted": "✅ <b>Юзербот снова работает в чате {}</b>",
        "user_blacklisted": "✅ <b>Пользователю {} запрещены команды юзербота</b>",
        "user_unblacklisted": "✅ <b>Пользователю {} снова разрешены команды юзербота</b>",
        "alias_created": "✅ <b>Алиас создан. Используйте его так:</b> <code>{}</code>",
        "aliases": "<b>Алиасы:</b>\n",
        "alias_inactive": "<i>(не работает: такой команды сейчас нет)</i>",
        "no_command": "🚫 <b>Команды</b> <code>{}</code> <b>не существует</b>",
        "alias_args": "🚫 <b>Укажите команду и алиас для неё</b>",
        "delalias_args": "🚫 <b>Укажите имя алиаса</b>",
        "alias_removed": "✅ <b>Алиас</b> <code>{}</code> <b>удалён.</b>",
        "no_alias": "<b>🚫 Алиаса</b> <code>{}</code> <b>не существует</b>",
        "no_pack": "<b>❓ Какой языковой пакет добавить?</b>",
        "bad_pack": "<b>🚫 Неверный языковой пакет</b>",
        "trnsl_saved": "<b>✅ Языковой пакет добавлен</b>",
        "packs_cleared": "<b>✅ Переводы удалены</b>",
        "db_cleared": "<b>✅ База данных очищена</b>",
        "who_user": "❓ <b>Укажите пользователя: ID или ответом на его сообщение</b>",
        "geek": (
            "🕶 <b>Поздравляем! Вы — Geek!</b>\n\n"
            "<b>Версия GeekTG: {}.{}.{}</b>"
        ),
        "what_prefix": "❓ <b>Какой префикс поставить?</b>",
        "prefix_incorrect": "🚫 <b>Префикс должен быть одним символом</b>",
        "prefix_set": (
            "✅ <b>Префикс команд изменён.\n"
            "Чтобы вернуть прежний, отправьте</b> <code>{newprefix}setprefix {oldprefix}</code>"
        ),
        "lang_set": "<b>✅ Язык изменён</b>",
        "p_general": "Основное",
        "p_prefix": "Префикс команд",
        "p_prefix_doc": "Один символ, как в {prefix}setprefix",
        "p_prefix_bad": "Префикс должен быть ровно одним символом",
        "p_prefix_set": "Префикс теперь {}",
        "p_version": "Версия",
        "p_aliases": "Алиасы",
        "p_aliases_note": "Алиас — другое имя команды, как в {prefix}addalias",
        "p_alias_new": "Новый алиас",
        "p_alias_ph": "алиас команда: h help",
        "p_alias_bad": "Введите два слова: алиас и команду",
        "p_alias_no_cmd": "Команда {} не найдена",
        "p_alias_added": "Алиас {} добавлен",
        "p_alias_inactive": "Не работает: такой команды сейчас нет",
        "p_chats": "Чаты, где юзербот выключен",
        "p_chats_note": "Там не работают команды и вотчеры, как в {prefix}blacklist",
        "p_chat_new": "ID чата",
        "p_chat_bad": "Введите числовой ID чата",
        "p_users": "Пользователи без доступа к командам",
        "p_users_note": "Как в {prefix}blacklistuser",
        "p_user_new": "Пользователь",
        "p_user_ph": "ID или @username",
        "p_user_self": "Нельзя заблокировать себя",
        "p_translations": "Языковые пакеты",
        "p_translations_note": "Каналы с переводами, как в {prefix}addtrnsl. Новые пакеты загрузятся после перезапуска",
        "p_packs": "Пакетов",
        "p_pack_new": "Канал",
        "p_pack_bad": "Это не канал с языковым пакетом",
        "p_pack_added": "Пакет добавлен, перезапустите юзербот, чтобы он загрузился",
        "p_packs_clear": "Удалить все пакеты",
        "p_packs_clear_confirm": "Удалить все языковые пакеты?",
        "p_cleardb": "Очистить базу данных",
        "p_cleardb_confirm": (
            "Очистить всю базу? Пропадут все настройки, списки модулей, алиасы "
            "и группы доступа. Отменить нельзя"
        ),
        "p_cleardb_note": "Сброс к заводским настройкам, как {prefix}cleardb. После него перезапустите юзербот",
        "p_cleared": "База очищена, перезапустите юзербот",
        "p_add": "Добавить",
        "p_block": "Заблокировать",
        "p_remove": "Убрать",
        "p_unblock": "Разблокировать",
        "p_user_not_found": "Не удалось найти {}",
        "p_not_user": "{} — не пользователь",
        "p_user_empty": "Введите ID пользователя или @username",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🛠"

    async def miniapp_page(self) -> list:
        """Prefix, aliases, blacklists, translation packs and database reset"""
        prefix = utils.get_prefix(self._db)

        def s(key):
            # Notes name commands: with the prefix that is set
            return self.strings(key).replace("{prefix}", prefix)

        chats = sorted(set(self._db.get(main.__name__, "blacklist_chats", [])), key=str)
        users = sorted(set(self._db.get(main.__name__, "blacklist_users", [])), key=str)
        packs = self._db.get(main.__name__, "langpacks", [])
        remove = s("p_remove")

        return [
            ui.section(
                ui.input("prefix", s("p_prefix"), prefix, self._p_prefix, doc=s("p_prefix_doc"), max_length=1),
                ui.row(s("p_version"), ".".join(map(str, main.__version__))),
                title=s("p_general"),
            ),
            ui.section(
                *[
                    ui.item(f"alias:{alias}", f"{alias} → {prefix}{cmd}", None if active else s("p_alias_inactive"),
                            action=remove, on_action=functools.partial(self._p_del_alias, alias))
                    for alias, (cmd, active) in self._aliases().items()
                ],
                ui.input("alias_add", s("p_alias_new"), "", self._p_add_alias, placeholder=s("p_alias_ph"), submit=s("p_add")),
                title=s("p_aliases"),
                note=s("p_aliases_note"),
            ),
            ui.section(
                *[
                    ui.item(f"chat:{chat}", chat, action=s("p_unblock"),
                            on_action=functools.partial(self._p_set_list, "blacklist_chats", chat, False))
                    for chat in chats
                ],
                ui.input("chat_add", s("p_chat_new"), "", self._p_block_chat, placeholder=s("p_chat_ph"), submit=s("p_block")),
                title=s("p_chats"),
                note=s("p_chats_note"),
            ),
            ui.section(
                *[
                    ui.item(f"user:{user}", name, str(user), s("p_unblock"),
                            functools.partial(self._p_set_list, "blacklist_users", user, False))
                    for user, name in zip(users, await ui.names_of(self._client, users))
                ],
                ui.input("user_add", s("p_user_new"), "", self._p_block_user, placeholder=s("p_user_ph"), submit=s("p_block")),
                title=s("p_users"),
                note=s("p_users_note"),
            ),
            ui.section(
                ui.row(s("p_packs"), len(packs)),
                ui.input("pack_add", s("p_pack_new"), "", self._p_add_pack, placeholder="@channel", submit=s("p_add")),
                ui.button("packs_clear", s("p_packs_clear"), self._p_clear_packs, style="danger",
                          confirm=s("p_packs_clear_confirm")) if packs else None,
                title=s("p_translations"),
                note=s("p_translations_note"),
            ),
            ui.section(
                ui.button("cleardb", s("p_cleardb"), self._p_clear_db, style="danger", confirm=s("p_cleardb_confirm")),
                note=s("p_cleardb_note"),
            ),
        ]

    def _p_prefix(self, value: str) -> str:
        value = value.strip()
        if len(value) != 1:
            raise ui.UIError(self.strings("p_prefix_bad"))

        self._db.set(main.__name__, "command_prefix", value)
        return self.strings("p_prefix_set").format(value)

    def _p_add_alias(self, value: str) -> str:
        parts = value.split()
        if len(parts) != 2:
            raise ui.UIError(self.strings("p_alias_bad"))

        prefix = self._db.get(main.__name__, "command_prefix", False) or "."
        alias, cmd = parts[0], parts[1][len(prefix):] if parts[1].startswith(prefix) else parts[1]
        if not self.allmodules.add_alias(alias, cmd):
            raise ui.UIError(self.strings("p_alias_no_cmd").format(cmd))

        self._save_alias(alias, cmd)
        return self.strings("p_alias_added").format(alias)

    def _p_del_alias(self, alias: str) -> None:
        self.allmodules.remove_alias(alias)
        self._save_alias(alias, None)

    def _save_alias(self, alias: str, cmd: str = None) -> None:
        """Remember an alias (`cmd=None`: forget it), `_client_ready2` restores
        them on start. In lower case, as `Modules.add_alias` keeps them"""
        alias = alias.lower().strip()
        saved = self._db.get(__name__, "aliases") or {}
        current = {a: c for a, c in saved.items() if a.lower().strip() != alias}
        if cmd is not None:
            current[alias] = cmd
        self._db.set(__name__, "aliases", current)

    def _p_set_list(self, key: str, value, add: bool) -> None:
        """Add `value` to or remove it from a list in `friendly-telegram.main`
        without duplicates. Shared by the page and the (un)blacklist commands"""
        current = set(self._db.get(main.__name__, key, []))
        if add:
            current.add(value)
        else:
            current.discard(value)
        self._db.set(main.__name__, key, list(current))

    def _p_block_chat(self, value: str) -> None:
        try:
            # Stored like `utils.get_chat_id`: without -100 of channels
            chat = telethon.utils.resolve_id(int(value.strip()))[0]
        except ValueError:
            raise ui.UIError(self.strings("p_chat_bad"))

        self._p_set_list("blacklist_chats", chat, True)

    async def _p_block_user(self, value: str) -> None:
        user = await ui.resolve_user(
            self._client,
            value,
            empty=self.strings("p_user_empty"),
            not_found=self.strings("p_user_not_found"),
            not_user=self.strings("p_not_user"),
        )
        if user.id == (await self._client.get_me(True)).user_id:
            raise ui.UIError(self.strings("p_user_self"))

        self._p_set_list("blacklist_users", user.id, True)

    async def _p_add_pack(self, value: str) -> str:
        value = value.strip()
        try:
            pack = await self._client.get_entity(int(value) if value.lstrip("-").isdigit() else value)
        except Exception:
            raise ui.UIError(self.strings("p_pack_bad"))

        if not isinstance(pack, telethon.tl.types.Channel) or pack.megagroup:
            raise ui.UIError(self.strings("p_pack_bad"))

        packs = list(self._db.get(main.__name__, "langpacks", []))
        if pack.id not in packs:
            self._db.set(main.__name__, "langpacks", packs + [pack.id])
        return self.strings("p_pack_added")

    def _p_clear_packs(self) -> None:
        self._db.set(main.__name__, "langpacks", [])

    def _p_clear_db(self) -> str:
        self._db.clear()
        self._db.save()
        return self.strings("p_cleared")

    async def client_ready(self, client, db):
        self._db = db
        self._client = client

    async def blacklistcommon(self, message: Message):
        """Chat id or "<chat id>.<module>" from the args, None after an error reply"""
        args = utils.get_args(message)

        if len(args) > 2:
            await utils.answer(message, self.strings("too_many_args", message))
            return None

        chatid = None
        module = None

        if args:
            try:
                # Stored like `utils.get_chat_id`: without -100 of channels
                chatid = telethon.utils.resolve_id(int(args[0]))[0]
            except ValueError:
                module = args[0]

        if len(args) == 2:
            module = args[1]

        if chatid is None:
            chatid = utils.get_chat_id(message)

        module = self.allmodules.get_classname(module)
        return f"{str(chatid)}.{module}" if module else chatid

    async def ftgvercmd(self, message: Message) -> None:
        """Get GeekTG version"""
        await utils.answer(message, self.strings("geek").format(*main.__version__))

    async def blacklistcmd(self, message: Message) -> None:
        """.blacklist [id]
        Blacklist the bot from operating somewhere"""
        chatid = await self.blacklistcommon(message)
        if chatid is None:
            return

        self._p_set_list("blacklist_chats", chatid, True)
        await utils.answer(
            message, self.strings("blacklisted", message).format(utils.escape_html(str(chatid)))
        )

    async def unblacklistcmd(self, message: Message) -> None:
        """.unblacklist [id]
        Unblacklist the bot from operating somewhere"""
        chatid = await self.blacklistcommon(message)
        if chatid is None:
            return

        self._p_set_list("blacklist_chats", chatid, False)
        await utils.answer(
            message, self.strings("unblacklisted", message).format(utils.escape_html(str(chatid)))
        )

    async def getuser(self, message: Message):
        """User id from the args, the reply or the PM, None after an error reply"""
        try:
            return int(utils.get_args(message)[0])
        except (ValueError, IndexError):
            reply = await message.get_reply_message()

            if reply and reply.sender_id is not None:
                return reply.sender_id

            if message.is_private:
                return message.to_id.user_id

            await utils.answer(message, self.strings("who_user", message))
            return None

    async def blacklistusercmd(self, message: Message) -> None:
        """.blacklistuser [id]
        Prevent this user from running any commands"""
        user = await self.getuser(message)
        if user is None:
            return

        self._p_set_list("blacklist_users", user, True)
        await utils.answer(
            message, self.strings("user_blacklisted", message).format(user)
        )

    async def unblacklistusercmd(self, message: Message) -> None:
        """.unblacklistuser [id]
        Allow this user to run permitted commands"""
        user = await self.getuser(message)
        if user is None:
            return

        self._p_set_list("blacklist_users", user, False)
        await utils.answer(
            message, self.strings("user_unblacklisted", message).format(user)
        )

    @loader.owner
    async def setprefixcmd(self, message: Message) -> None:
        """Sets command prefix"""
        args = utils.get_args_raw(message)

        if not args:
            await utils.answer(message, self.strings("what_prefix", message))
            return

        if len(args) != 1:
            await utils.answer(message, self.strings("prefix_incorrect", message))
            return

        oldprefix = self._db.get(main.__name__, "command_prefix", ".")
        self._db.set(main.__name__, "command_prefix", args)
        await utils.answer(
            message,
            self.strings("prefix_set", message).format(
                newprefix=utils.escape_html(args[0]),
                oldprefix=utils.escape_html(oldprefix),
            ),
        )

    @loader.owner
    async def aliasescmd(self, message: Message) -> None:
        """Print all your aliases"""
        string = self.strings("aliases", message)

        string += "\n".join(
            f"\n{utils.escape_html(alias)}: {utils.escape_html(cmd)}"
            + ("" if active else " " + self.strings("alias_inactive", message))
            for alias, (cmd, active) in self._aliases().items()
        )

        await utils.answer(message, string)

    def _aliases(self) -> dict:
        """{alias: (command, works)}: the working ones and the saved ones,
        whose command is missing now (its module is unloaded or failed)"""
        found = {alias: (cmd, True) for alias, cmd in self.allmodules.aliases.items()}
        for alias, cmd in (self._db.get(__name__, "aliases") or {}).items():
            found.setdefault(alias.lower().strip(), (cmd, False))

        return dict(sorted(found.items()))

    @loader.owner
    async def addaliascmd(self, message: Message) -> None:
        """Set an alias for a command"""
        args = utils.get_args(message)

        if len(args) != 2:
            await utils.answer(message, self.strings("alias_args", message))
            return

        alias, cmd = args
        ret = self.allmodules.add_alias(alias, cmd)

        if ret:
            self._save_alias(alias, cmd)
            await utils.answer(
                message,
                self.strings("alias_created", message).format(utils.escape_html(alias)),
            )
        else:
            await utils.answer(
                message,
                self.strings("no_command", message).format(utils.escape_html(cmd)),
            )

    @loader.owner
    async def delaliascmd(self, message: Message) -> None:
        """Remove an alias for a command"""
        args = utils.get_args(message)

        if len(args) != 1:
            await utils.answer(message, self.strings("delalias_args", message))
            return

        alias = args[0]
        # A saved alias of a missing command isn't active, but can be deleted
        ret = self.allmodules.remove_alias(alias) or alias.lower().strip() in self._aliases()

        if ret:
            self._save_alias(alias, None)
            await utils.answer(
                message,
                self.strings("alias_removed", message).format(utils.escape_html(alias)),
            )
        else:
            await utils.answer(
                message,
                self.strings("no_alias", message).format(utils.escape_html(alias)),
            )

    @loader.owner
    async def addtrnslcmd(self, message: Message) -> None:
        """Add a translation pack
        .addtrnsl <pack>
        Restart required after use"""
        args = utils.get_args(message)

        if len(args) != 1:
            await utils.answer(message, self.strings("no_pack", message))
            return

        try:
            await self._p_add_pack(args[0])  # same checks and storage as the page
        except ui.UIError:
            await utils.answer(message, self.strings("bad_pack", message))
            return

        await utils.answer(message, self.strings("trnsl_saved", message))

    @loader.owner
    async def cleartrnslcmd(self, message: Message) -> None:
        """Remove all translation packs"""
        self._p_clear_packs()
        await utils.answer(message, self.strings("packs_cleared", message))

    async def setlangcmd(self, message: Message) -> None:
        """Change the preferred language used for translations
        Specify the language as space separated list of
        ISO 639-1 language codes in order of preference
        With no parameters, all translations are disabled
        The control panel uses the same language"""
        langs = utils.get_args(message)
        self._db.set(main.__name__, "language", langs)
        # Applied at once: all modules share this translator
        if getattr(self, "babel", None) is not None:
            self.babel.set_preferred_languages(langs)
        await utils.answer(message, self.strings("lang_set", message))

    @loader.owner
    async def cleardbcmd(self, message: Message) -> None:
        """Clears the entire database, effectively performing a factory reset"""
        self._p_clear_db()
        await utils.answer(message, self.strings("db_cleared", message))

    async def _client_ready2(self, client, db):  # skipcq: PYL-W0613
        # Aliases of missing commands stay in the database: their module may
        # have failed to download only this time
        for alias, cmd in (db.get(__name__, "aliases") or {}).items():
            self.allmodules.add_alias(alias, cmd)
