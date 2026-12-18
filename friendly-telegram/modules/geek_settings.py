"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
"""

# meta developer: @hikariatama

import functools

from .. import loader, utils, main
from ..miniapp import ui
from telethon.tl.types import Message
from aiogram.types import CallbackQuery
import logging

logger = logging.getLogger(__name__)

# key in `friendly-telegram.main` -> (label, default); defaults are the ones
# the readers use (dispatcher.py), so the menu and the panel show the real state
FLAGS = {
    "no_nickname": ("NoNick", False),
    "grep": ("Grep", False),
    "inlinelogs": ("InlineLogs", True),
}


@loader.tds
class GeekSettingsMod(loader.Module):
    """Advanced settings for GeekTG"""

    strings = {
        "name": "GeekSettings",
        "watchers": "👀 <b>Watchers:</b>\n\n<b>{}</b>",
        "mod404": "🚫 <b>Watcher {} not found</b>",
        "disabled": "👀 <b>Watcher {} is now <u>disabled</u></b>",
        "enabled": "👀 <b>Watcher {} is now <u>enabled</u></b>",
        "in_chat": " <b>in current chat</b>",
        "args": "🚫 <b>You need to specify watcher name</b>",
        "user_nn": "🔰 <b>NoNick for this user is now {}</b>",
        "no_reply": "🔰 <b>Reply to a message of the user</b>",
        "no_cmd": "🔰 <b>Please, specify command to toggle NoNick for</b>",
        "cmd_nn": "🔰 <b>NoNick for </b><code>{}</code><b> is now {}</b>",
        "cmd404": "🔰 <b>Command not found</b>",
        "inline_settings": "⚙️ <b>Here you can configure your GeekTG settings</b>",
        "confirm_update": "🪂 <b>Please, confirm that you want to update. Your userbot will be restarted</b>",
        "confirm_restart": "🔄 <b>Please, confirm that you want to restart</b>",
        "saved": "Configuration value saved!",
        "updating": "Your userbot is being updated...",
        "restarting": "Your userbot is being restarted...",
        "state_on": "on",
        "state_off": "off",
        "btn_update": "🪂 Update",
        "btn_restart": "🔄 Restart",
        "btn_cancel": "🚫 Cancel",
        "btn_close": "😌 Close menu",
        "p_general": "General",
        "p_prefix": "Command prefix",
        "p_nonick_doc": "In groups, accept commands of other users (sudo, support) without @username after the command",
        "p_grep_doc": "Filter command output with | grep",
        "p_inlinelogs_doc": "Send logs with inline buttons",
        "p_watchers": "Watchers",
        "p_watchers_note": "Watchers read incoming messages. Turning one on clears its chat and direction limits set with {prefix}watcher",
        "p_only": "Only: {}",
        "p_nonick_warn": "NoNick is on with the default prefix: you may get muted in chats, change the prefix",
        "p_nonick_cmds": "Commands without @username",
        "p_nonick_cmds_note": "Exceptions while NoNick is off: in groups these commands of other users work without @username, like {prefix}nonickcmd",
        "p_nonick_users": "Users without @username",
        "p_nonick_users_note": "Exceptions while NoNick is off: in groups commands of these users work without @username, like {prefix}nonickuser",
        "p_command": "Command",
        "p_user": "User",
        "p_user_ph": "id or @username",
        "p_no_cmd": "Command {} not found",
        "p_add": "Add",
        "p_remove": "Remove",
        "p_user_not_found": "Can't find {}",
        "p_not_user": "{} is not a user",
        "p_user_empty": "Enter a user id or @username",
    }

    strings_ru = {
        "_cls_doc": "Дополнительные настройки юзербота",
        "_cmd_doc_watchers": "Показать вотчеры",
        "_cmd_doc_watcherbl": "<модуль> - Включить или выключить вотчер в этом чате",
        "_cmd_doc_watcher": (
            "<модуль> [-c] [-p] [-o] [-i] - Где работает вотчер модуля\n"
            "-c - только в чатах\n"
            "-p - только в личке\n"
            "-o - только исходящие\n"
            "-i - только входящие"
        ),
        "_cmd_doc_nonickuser": (
            "<ответ> - Вкл/выкл: команды этого пользователя работают без @username, даже если NoNick выключен"
        ),
        "_cmd_doc_nonickcmd": (
            "<команда> - Вкл/выкл: эта команда работает без @username, даже если NoNick выключен"
        ),
        "_cmd_doc_settings": "Открыть меню настроек",
        "watchers": "👀 <b>Вотчеры:</b>\n\n<b>{}</b>",
        "mod404": "🚫 <b>Вотчер {} не найден</b>",
        "disabled": "👀 <b>Вотчер {} теперь <u>выключен</u></b>",
        "enabled": "👀 <b>Вотчер {} теперь <u>включён</u></b>",
        "in_chat": " <b>в этом чате</b>",
        "args": "🚫 <b>Укажите имя вотчера</b>",
        "user_nn": "🔰 <b>NoNick для этого пользователя: {}</b>",
        "no_reply": "🔰 <b>Ответьте на сообщение пользователя</b>",
        "no_cmd": "🔰 <b>Укажите команду, для которой переключить NoNick</b>",
        "cmd_nn": "🔰 <b>NoNick для </b><code>{}</code><b>: {}</b>",
        "cmd404": "🔰 <b>Команда не найдена</b>",
        "inline_settings": "⚙️ <b>Здесь можно настроить GeekTG</b>",
        "confirm_update": "🪂 <b>Подтвердите обновление. Юзербот будет перезапущен</b>",
        "confirm_restart": "🔄 <b>Подтвердите перезапуск</b>",
        "saved": "Настройка сохранена!",
        "updating": "Юзербот обновляется...",
        "restarting": "Юзербот перезапускается...",
        "state_on": "вкл",
        "state_off": "выкл",
        "btn_update": "🪂 Обновить",
        "btn_restart": "🔄 Перезапустить",
        "btn_cancel": "🚫 Отмена",
        "btn_close": "😌 Закрыть меню",
        "p_general": "Основное",
        "p_prefix": "Префикс команд",
        "p_nonick_doc": "В группах принимать команды других пользователей (sudo, support) без @username после команды",
        "p_grep_doc": "Фильтр вывода команд через | grep",
        "p_inlinelogs_doc": "Отправлять логи с инлайн-кнопками",
        "p_watchers": "Вотчеры",
        "p_watchers_note": "Вотчеры читают входящие сообщения. Включение снимает ограничения по чатам и направлению, заданные через {prefix}watcher",
        "p_only": "Только: {}",
        "p_nonick_warn": "NoNick включён со стандартным префиксом: в чатах могут замутить, смените префикс",
        "p_nonick_cmds": "Команды без @username",
        "p_nonick_cmds_note": "Исключения при выключенном NoNick: в группах эти команды других пользователей работают без @username, как в {prefix}nonickcmd",
        "p_nonick_users": "Пользователи без @username",
        "p_nonick_users_note": "Исключения при выключенном NoNick: в группах команды этих пользователей работают без @username, как в {prefix}nonickuser",
        "p_command": "Команда",
        "p_user": "Пользователь",
        "p_user_ph": "ID или @username",
        "p_no_cmd": "Команда {} не найдена",
        "p_add": "Добавить",
        "p_remove": "Убрать",
        "p_user_not_found": "Не удалось найти {}",
        "p_not_user": "{} — не пользователь",
        "p_user_empty": "Введите ID пользователя или @username",
    }

    def get_watchers(self) -> tuple:
        owners = [self.allmodules.owner_of(_) for _ in self.allmodules.watchers]
        return [
            str(_.__class__.strings["name"])
            for _ in owners
            if _ is not None and _.__class__.strings is not None
        ], self._db.get(main.__name__, "disabled_watchers", {})

    async def client_ready(self, client, db) -> None:
        self._db = db
        self._client = client

    async def watcherscmd(self, message: Message) -> None:
        """List current watchers"""
        watchers, disabled_watchers = self.get_watchers()
        watchers = [
            f"♻️ {utils.escape_html(_)}" for _ in watchers if _ not in list(disabled_watchers.keys())
        ]
        watchers += [f"💢 {utils.escape_html(k)} {utils.escape_html(str(v))}" for k, v in disabled_watchers.items()]
        await utils.answer(
            message, self.strings("watchers").format("\n".join(watchers))
        )

    async def watcherblcmd(self, message: Message) -> None:
        """<module> - Toggle watcher in current chat"""
        args = utils.get_args_raw(message)
        if not args:
            return await utils.answer(message, self.strings("args"))

        watchers, disabled_watchers = self.get_watchers()

        if args.lower() not in [_.lower() for _ in watchers]:
            return await utils.answer(message, self.strings("mod404").format(utils.escape_html(args)))

        args = [_ for _ in watchers if _.lower() == args.lower()][0]

        current_bl = [
            v for k, v in disabled_watchers.items() if k.lower() == args.lower()
        ]
        current_bl = current_bl[0] if current_bl else []

        chat = utils.get_chat_id(message)
        if chat not in current_bl:
            if args in disabled_watchers:
                for k, _ in disabled_watchers.items():
                    if k.lower() == args.lower():
                        disabled_watchers[k].append(chat)
                        break
            else:
                disabled_watchers[args] = [chat]

            await utils.answer(
                message,
                self.strings("disabled").format(args) + self.strings("in_chat"),
            )
        else:
            for k in disabled_watchers.copy():
                if k.lower() == args.lower():
                    disabled_watchers[k].remove(chat)
                    if not disabled_watchers[k]:
                        del disabled_watchers[k]
                    break

            await utils.answer(
                message,
                self.strings("enabled").format(args) + self.strings("in_chat"),
            )

        self._db.set(main.__name__, "disabled_watchers", disabled_watchers)

    async def watchercmd(self, message: Message) -> None:
        """<module> - Toggle global watcher rules
        Args:
        [-c - only in chats]
        [-p - only in pm]
        [-o - only out]
        [-i - only incoming]"""
        words = utils.get_args_raw(message).split()
        chats, pm, out, incoming = (flag in words for flag in ("-c", "-p", "-o", "-i"))
        args = " ".join(word for word in words if word not in ("-c", "-p", "-o", "-i"))
        if not args:
            return await utils.answer(message, self.strings("args"))

        if chats and pm:
            pm = False
        if out and incoming:
            incoming = False

        watchers, disabled_watchers = self.get_watchers()

        if args.lower() not in [_.lower() for _ in watchers]:
            return await utils.answer(message, self.strings("mod404").format(utils.escape_html(args)))

        args = [_ for _ in watchers if _.lower() == args.lower()][0]

        if chats or pm or out or incoming:
            disabled_watchers[args] = [
                *(["only_chats"] if chats else []),
                *(["only_pm"] if pm else []),
                *(["out"] if out else []),
                *(["in"] if incoming else []),
            ]
            self._db.set(main.__name__, "disabled_watchers", disabled_watchers)
            await utils.answer(
                message,
                self.strings("enabled").format(args)
                + f" (<code>{disabled_watchers[args]}</code>)",
            )
            return

        if args in disabled_watchers and "*" in disabled_watchers[args]:
            await utils.answer(message, self.strings("enabled").format(args))
            del disabled_watchers[args]
            self._db.set(main.__name__, "disabled_watchers", disabled_watchers)
            return

        disabled_watchers[args] = ["*"]
        self._db.set(main.__name__, "disabled_watchers", disabled_watchers)
        await utils.answer(message, self.strings("disabled").format(args))

    async def nonickusercmd(self, message: Message) -> None:
        """<reply> - Toggle: commands of this user work without @username even with NoNick off"""
        reply = await message.get_reply_message()
        if reply is None or reply.sender_id is None:
            return await utils.answer(message, self.strings("no_reply"))

        on = self._nonick_toggle("nonickusers", reply.sender_id)
        await utils.answer(
            message, self.strings("user_nn").format(self.strings("state_on" if on else "state_off"))
        )

    async def nonickcmdcmd(self, message: Message) -> None:
        """<command> - Toggle: this command works without @username even with NoNick off"""
        args = utils.get_args_raw(message)
        if not args:
            return await utils.answer(message, self.strings("no_cmd"))

        # With or without the prefix, in any case: like the panel's field
        prefix = self._db.get(main.__name__, "command_prefix", False) or "."
        args = (args[len(prefix):] if args.startswith(prefix) else args).lower()
        if args not in self.allmodules.commands:
            return await utils.answer(message, self.strings("cmd404"))

        on = self._nonick_toggle("nonickcmds", args)
        await utils.answer(
            message,
            self.strings("cmd_nn").format(
                utils.escape_html(prefix + args), self.strings("state_on" if on else "state_off")
            ),
        )

    async def inline__setting(self, call: CallbackQuery, key: str, state: bool) -> None:
        warning = self._miniapp_flag(key, state)
        if warning:
            await call.answer(warning, show_alert=True)
        else:
            await call.answer(self.strings("saved"))

        await call.edit(
            self.strings("inline_settings"), reply_markup=self._get_settings_markup()
        )

    async def inline__close(self, call: CallbackQuery) -> None:
        await call.delete()

    async def inline__update(
        self, call: CallbackQuery, confirm_required: bool = False
    ) -> None:
        if confirm_required:
            await call.edit(
                self.strings("confirm_update"),
                reply_markup=[
                    [
                        {"text": self.strings("btn_update"), "callback": self.inline__update},
                        {"text": self.strings("btn_cancel"), "callback": self.inline__close},
                    ]
                ],
            )
            return

        await call.answer(self.strings("updating"), show_alert=True)
        await call.delete()
        m = await self._client.send_message("me", f"{utils.get_prefix(self._db)}update")
        await self.allmodules.commands["update"](m)

    async def inline__restart(
        self, call: CallbackQuery, confirm_required: bool = False
    ) -> None:
        if confirm_required:
            await call.edit(
                self.strings("confirm_restart"),
                reply_markup=[
                    [
                        {"text": self.strings("btn_restart"), "callback": self.inline__restart},
                        {"text": self.strings("btn_cancel"), "callback": self.inline__close},
                    ]
                ],
            )
            return

        await call.answer(self.strings("restarting"), show_alert=True)
        await call.delete()
        m = await self._client.send_message("me", f"{utils.get_prefix(self._db)}restart")
        await self.allmodules.commands["restart"](m)

    def _flag(self, key: str) -> bool:
        return self._db.get(main.__name__, key, FLAGS[key][1])

    def _get_settings_markup(self) -> list:
        return [
            [
                {
                    "text": ("✅ " if self._flag(key) else "🚫 ") + label,
                    "callback": self.inline__setting,
                    "args": (key, not self._flag(key)),
                }
                for key, (label, _) in FLAGS.items()
            ],
            [
                {
                    "text": self.strings("btn_restart"),
                    "callback": self.inline__restart,
                    "args": (True,),
                },
                {"text": self.strings("btn_update"), "callback": self.inline__update, "args": (True,)},
            ],
            [{"text": self.strings("btn_close"), "callback": self.inline__close}],
        ]

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "⚙️"

    async def miniapp_page(self) -> list:
        """Settings of `.settings`, `.watcher` and `.nonick*` in the panel
        (the prefix is on the page of Settings, like .setprefix)"""
        get = functools.partial(self._db.get, main.__name__)
        prefix = utils.get_prefix(self._db)
        remove = self.strings("p_remove")
        watchers, disabled = self.get_watchers()

        def flag(key, doc):
            return ui.toggle(
                key, FLAGS[key][0], self._flag(key), functools.partial(self._miniapp_flag, key), doc=doc
            )

        watcher_toggles = []
        for name in sorted(set(watchers), key=str.lower):
            rules = disabled.get(name, [])
            partial_rules = [r for r in rules if r != "*"]
            watcher_toggles.append(
                ui.toggle(
                    f"watcher:{name}",
                    name,
                    "*" not in rules,
                    functools.partial(self._miniapp_watcher, name),
                    doc=self.strings("p_only").format(", ".join(partial_rules)) if partial_rules else None,
                )
            )

        nonick_cmds = sorted(set(get("nonickcmds", [])))
        nonick_users = sorted(set(get("nonickusers", [])), key=str)

        return [
            ui.section(
                flag("no_nickname", self.strings("p_nonick_doc")),
                flag("grep", self.strings("p_grep_doc")),
                flag("inlinelogs", self.strings("p_inlinelogs_doc")),
                ui.row(self.strings("p_prefix"), prefix, module="CoreMod"),
                title=self.strings("p_general"),
            ),
            ui.section(
                *watcher_toggles,
                title=self.strings("p_watchers"),
                note=self.strings("p_watchers_note").replace("{prefix}", prefix),
            )
            if watcher_toggles
            else None,
            ui.section(
                *[
                    ui.item(f"nncmd:{cmd}", prefix + cmd, action=remove,
                            on_action=functools.partial(self._miniapp_nonick, "nonickcmds", cmd, False))
                    for cmd in nonick_cmds
                ],
                ui.input("nncmd_add", self.strings("p_command"), "", self._miniapp_nonick_command,
                         placeholder="help", submit=self.strings("p_add")),
                title=self.strings("p_nonick_cmds"),
                note=self.strings("p_nonick_cmds_note").replace("{prefix}", prefix),
            ),
            ui.section(
                *[
                    ui.item(f"nnuser:{user}", name, str(user), remove,
                            functools.partial(self._miniapp_nonick, "nonickusers", user, False))
                    for user, name in zip(nonick_users, await ui.names_of(self._client, nonick_users))
                ],
                ui.input("nnuser_add", self.strings("p_user"), "", self._miniapp_nonick_user,
                         placeholder=self.strings("p_user_ph"), submit=self.strings("p_add")),
                title=self.strings("p_nonick_users"),
                note=self.strings("p_nonick_users_note").replace("{prefix}", prefix),
            ),
        ]

    def _miniapp_nonick(self, key: str, value, add: bool) -> None:
        """Add `value` to or remove it from the `nonickcmds`/`nonickusers` list"""
        current = set(self._db.get(main.__name__, key, []))
        if add:
            current.add(value)
        else:
            current.discard(value)
        self._db.set(main.__name__, key, list(current))

    def _nonick_toggle(self, key: str, value) -> bool:
        """Toggle `value` in a NoNick exemption list, return whether it is there now"""
        on = value not in self._db.get(main.__name__, key, [])
        self._miniapp_nonick(key, value, on)
        return on

    # Not "..._cmd": every method ending in "cmd" becomes a userbot command
    def _miniapp_nonick_command(self, value: str) -> None:
        prefix = self._db.get(main.__name__, "command_prefix", False) or "."
        cmd = value.strip()
        cmd = cmd[len(prefix):] if cmd.startswith(prefix) else cmd
        if cmd not in self.allmodules.commands:
            raise ui.UIError(self.strings("p_no_cmd").format(cmd))
        self._miniapp_nonick("nonickcmds", cmd, True)

    async def _miniapp_nonick_user(self, value: str) -> None:
        user = await ui.resolve_user(
            self._client,
            value,
            empty=self.strings("p_user_empty"),
            not_found=self.strings("p_user_not_found"),
            not_user=self.strings("p_not_user"),
        )
        self._miniapp_nonick("nonickusers", user.id, True)

    def _miniapp_flag(self, key: str, value: bool) -> str:
        """Set a flag of FLAGS, return a warning or None (shared with .settings)"""
        self._db.set(main.__name__, key, value)
        if key == "no_nickname" and value and (self._db.get(main.__name__, "command_prefix", False) or ".") == ".":
            return self.strings("p_nonick_warn")

        return None

    def _miniapp_watcher(self, name: str, value: bool) -> None:
        _, disabled = self.get_watchers()
        if value:
            disabled.pop(name, None)
        else:
            disabled[name] = ["*"]

        self._db.set(main.__name__, "disabled_watchers", disabled)

    @loader.owner
    async def settingscmd(self, message: Message) -> None:
        """Show settings menu"""
        await self.inline.form(
            self.strings("inline_settings"),
            message=message,
            reply_markup=self._get_settings_markup(),
        )
