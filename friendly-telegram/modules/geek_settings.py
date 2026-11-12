"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
"""

# meta pic: https://img.icons8.com/pastel-glyph/344/sun-glasses--v2.png
# scope: inline
# scope: geektg_only
# meta developer: @hikariatama

import functools

from .. import loader, utils, main
from ..miniapp import ui
from telethon.tl.types import Message
from aiogram.types import CallbackQuery
import logging

logger = logging.getLogger(__name__)


@loader.tds
class GeekSettingsMod(loader.Module):
    """Advanced settings for GeekTG"""

    strings = {
        "name": "GeekSettings",
        "watchers": "👀 <b>Watchers:</b>\n\n<b>{}</b>",
        "mod404": "🚫 <b>Watcher {} not found</b>",
        "already_disabled": "👀 <b>Watcher {} is already disabled</b>",
        "disabled": "👀 <b>Watcher {} is now <u>disabled</u></b>",
        "enabled": "👀 <b>Watcher {} is now <u>enabled</u></b>",
        "args": "🚫 <b>You need to specify watcher name</b>",
        "user_nn": "🔰 <b>NoNick for this user is now {}</b>",
        "no_cmd": "🔰 <b>Please, specify command to toggle NoNick for</b>",
        "cmd_nn": "🔰 <b>NoNick for </b><code>{}</code><b> is now {}</b>",
        "cmd404": "🔰 <b>Command not found</b>",
        "inline_settings": "⚙️ <b>Here you can configure your GeekTG settings</b>",
        "confirm_update": "🪂 <b>Please, confirm that you want to update. Your userbot will be restarted</b>",
        "confirm_restart": "🔄 <b>Please, confirm that you want to restart</b>",
        "p_general": "General",
        "p_prefix": "Command prefix",
        "p_nonick_doc": "Run commands of sudo users from your own account",
        "p_grep_doc": "Filter command output with | grep",
        "p_inlinelogs_doc": "Send logs with inline buttons",
        "p_watchers": "Watchers",
        "p_watchers_note": "Watchers read incoming messages. Turning one on clears its chat and direction limits set with .watcher",
        "p_only": "Only: {}",
        "p_nonick_warn": "NoNick is on with the default prefix: you may get muted in chats, change the prefix",
        "p_nonick_cmds": "Commands without NoNick",
        "p_nonick_cmds_note": "These commands always run from the sender, like .nonickcmd",
        "p_nonick_users": "Users without NoNick",
        "p_nonick_users_note": "Commands of these users always run from them, like .nonickuser",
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
        "p_general": "Основное",
        "p_prefix": "Префикс команд",
        "p_nonick_doc": "Выполнять команды sudo-пользователей от вашего аккаунта",
        "p_grep_doc": "Фильтр вывода команд через | grep",
        "p_inlinelogs_doc": "Отправлять логи с инлайн-кнопками",
        "p_watchers": "Вотчеры",
        "p_watchers_note": "Вотчеры читают входящие сообщения. Включение снимает ограничения по чатам и направлению, заданные через .watcher",
        "p_only": "Только: {}",
        "p_nonick_warn": "NoNick включён со стандартным префиксом: в чатах могут замутить, смените префикс",
        "p_nonick_cmds": "Команды без NoNick",
        "p_nonick_cmds_note": "Эти команды всегда выполняются от отправителя, как в .nonickcmd",
        "p_nonick_users": "Пользователи без NoNick",
        "p_nonick_users_note": "Команды этих пользователей всегда выполняются от них, как в .nonickuser",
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
        return [
            str(_.__self__.__class__.strings["name"])
            for _ in self.allmodules.watchers
            if _.__self__.__class__.strings is not None
        ], self._db.get(main.__name__, "disabled_watchers", {})

    async def client_ready(self, client, db) -> None:
        self._db = db
        self._client = client

    async def watcherscmd(self, message: Message) -> None:
        """List current watchers"""
        watchers, disabled_watchers = self.get_watchers()
        watchers = [
            f"♻️ {_}" for _ in watchers if _ not in list(disabled_watchers.keys())
        ]
        watchers += [f"💢 {k} {v}" for k, v in disabled_watchers.items()]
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
            return await utils.answer(message, self.strings("mod404").format(args))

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
                self.strings("disabled").format(args) + " <b>in current chat</b>",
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
                self.strings("enabled").format(args) + " <b>in current chat</b>",
            )

        self._db.set(main.__name__, "disabled_watchers", disabled_watchers)

    async def watchercmd(self, message: Message) -> None:
        """<module> - Toggle global watcher rules
        Args:
        [-c - only in chats]
        [-p - only in pm]
        [-o - only out]
        [-i - only incoming]"""
        args = utils.get_args_raw(message)
        if not args:
            return await utils.answer(message, self.strings("args"))

        chats, pm, out, incoming = False, False, False, False

        if "-c" in args:
            args = args.replace("-c", "").replace("  ", " ").strip()
            chats = True

        if "-p" in args:
            args = args.replace("-p", "").replace("  ", " ").strip()
            pm = True

        if "-o" in args:
            args = args.replace("-o", "").replace("  ", " ").strip()
            out = True

        if "-i" in args:
            args = args.replace("-i", "").replace("  ", " ").strip()
            incoming = True

        if chats and pm:
            pm = False
        if out and incoming:
            incoming = False

        watchers, disabled_watchers = self.get_watchers()

        if args.lower() not in [_.lower() for _ in watchers]:
            return await utils.answer(message, self.strings("mod404").format(args))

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
        """Allow certain command to be executed without nickname"""
        reply = await message.get_reply_message()
        u = reply.sender_id
        if not isinstance(u, int):
            u = u.user_id

        nn = self._db.get(main.__name__, "nonickusers", [])
        if u not in nn:
            nn += [u]
            nn = list(set(nn))  # skipcq: PTC-W0018
            await utils.answer(message, self.strings("user_nn").format("on"))
        else:
            nn = list(set(nn) - {u})
            await utils.answer(message, self.strings("user_nn").format("off"))

        self._db.set(main.__name__, "nonickusers", nn)

    async def nonickcmdcmd(self, message: Message) -> None:
        args = utils.get_args_raw(message)
        if not args:
            return await utils.answer(message, self.strings("no_cmd"))

        if args not in self.allmodules.commands:
            return await utils.answer(message, self.strings("cmd404"))

        nn = self._db.get(main.__name__, "nonickcmds", [])
        if args not in nn:
            nn += [args]
            nn = list(set(nn))
            await utils.answer(
                message,
                self.strings("cmd_nn").format(
                    self._db.get(main.__name__, "command_prefix", ".") + args, "on"
                ),
            )
        else:
            nn = list(set(nn) - {args})
            await utils.answer(
                message,
                self.strings("cmd_nn").format(
                    self._db.get(main.__name__, "command_prefix", ".") + args,
                    "off",
                ),
            )

        self._db.set(main.__name__, "nonickcmds", nn)

    async def inline__setting(self, call: CallbackQuery, key: str, state: bool) -> None:
        self._db.set(main.__name__, key, state)

        if (
            key == "no_nickname"
            and state
            and self._db.get(main.__name__, "command_prefix", ".") == "."
        ):
            await call.answer(
                "Warning! You enabled NoNick with default prefix! You may get muted in GeekTG chats. Change prefix or disable NoNick!",
                show_alert=True,
            )
        else:
            await call.answer("Configuration value saved!")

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
                        {"text": "🪂 Update", "callback": self.inline__update},
                        {"text": "🚫 Cancel", "callback": self.inline__close},
                    ]
                ],
            )
            return

        await call.answer("You userbot is being updated...", show_alert=True)
        await call.delete()
        m = await self._client.send_message("me", ".update")
        await self.allmodules.commands["update"](m)

    async def inline__restart(
        self, call: CallbackQuery, confirm_required: bool = False
    ) -> None:
        if confirm_required:
            await call.edit(
                self.strings("confirm_restart"),
                reply_markup=[
                    [
                        {"text": "🔄 Restart", "callback": self.inline__restart},
                        {"text": "🚫 Cancel", "callback": self.inline__close},
                    ]
                ],
            )
            return

        await call.answer("You userbot is being restarted...", show_alert=True)
        await call.delete()
        m = await self._client.send_message("me", ".restart")
        await self.allmodules.commands["restart"](m)

    def _get_settings_markup(self) -> list:
        return [
            [
                (
                    {
                        "text": "✅ NoNick",
                        "callback": self.inline__setting,
                        "args": (
                            "no_nickname",
                            False,
                        ),
                    }
                    if self._db.get(main.__name__, "no_nickname", True)
                    else {
                        "text": "🚫 NoNick",
                        "callback": self.inline__setting,
                        "args": (
                            "no_nickname",
                            True,
                        ),
                    }
                ),
                (
                    {
                        "text": "✅ Grep",
                        "callback": self.inline__setting,
                        "args": (
                            "grep",
                            False,
                        ),
                    }
                    if self._db.get(main.__name__, "grep", True)
                    else {
                        "text": "🚫 Grep",
                        "callback": self.inline__setting,
                        "args": (
                            "grep",
                            True,
                        ),
                    }
                ),
                (
                    {
                        "text": "✅ InlineLogs",
                        "callback": self.inline__setting,
                        "args": (
                            "inlinelogs",
                            False,
                        ),
                    }
                    if self._db.get(main.__name__, "inlinelogs", True)
                    else {
                        "text": "🚫 InlineLogs",
                        "callback": self.inline__setting,
                        "args": (
                            "inlinelogs",
                            True,
                        ),
                    }
                ),
            ],
            [
                {
                    "text": "🔄 Restart",
                    "callback": self.inline__restart,
                    "args": (True,),
                },
                {"text": "🪂 Update", "callback": self.inline__update, "args": (True,)},
            ],
            [{"text": "😌 Close menu", "callback": self.inline__close}],
        ]

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "⚙️"

    async def miniapp_page(self) -> list:
        """Settings of `.settings`, `.watcher` and `.nonick*` in the panel
        (the prefix is on the page of Settings, like .setprefix)"""
        get = functools.partial(self._db.get, main.__name__)
        prefix = get("command_prefix", False) or "."
        remove = self.strings("p_remove")
        watchers, disabled = self.get_watchers()

        def flag(key, label, doc):
            return ui.toggle(
                key, label, get(key, True), functools.partial(self._miniapp_flag, key), doc=doc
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
                flag("no_nickname", "NoNick", self.strings("p_nonick_doc")),
                flag("grep", "Grep", self.strings("p_grep_doc")),
                flag("inlinelogs", "InlineLogs", self.strings("p_inlinelogs_doc")),
                ui.row(self.strings("p_prefix"), prefix, module="CoreMod"),
                title=self.strings("p_general"),
            ),
            ui.section(
                *watcher_toggles,
                title=self.strings("p_watchers"),
                note=self.strings("p_watchers_note"),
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
                note=self.strings("p_nonick_cmds_note"),
            ),
            ui.section(
                *[
                    ui.item(f"nnuser:{user}", await ui.name_of(self._client, user), str(user), remove,
                            functools.partial(self._miniapp_nonick, "nonickusers", user, False))
                    for user in nonick_users
                ],
                ui.input("nnuser_add", self.strings("p_user"), "", self._miniapp_nonick_user,
                         placeholder=self.strings("p_user_ph"), submit=self.strings("p_add")),
                title=self.strings("p_nonick_users"),
                note=self.strings("p_nonick_users_note"),
            ),
        ]

    def _miniapp_nonick(self, key: str, value, add: bool) -> None:
        current = set(self._db.get(main.__name__, key, []))
        if add:
            current.add(value)
        else:
            current.discard(value)
        self._db.set(main.__name__, key, list(current))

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
