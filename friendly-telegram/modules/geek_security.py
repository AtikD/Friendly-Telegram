"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█
    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
"""

import functools
from types import FunctionType
from typing import List, Union
from telethon.tl.types import Message, User
from .. import loader, utils, main, security
from ..miniapp import ui
from telethon.utils import get_display_name

import logging
import aiogram
from ..security import (
    OWNER,
    SUDO,
    SUPPORT,
    GROUP_OWNER,
    GROUP_ADMIN_ADD_ADMINS,
    GROUP_ADMIN_CHANGE_INFO,
    GROUP_ADMIN_BAN_USERS,
    GROUP_ADMIN_DELETE_MESSAGES,
    GROUP_ADMIN_PIN_MESSAGES,
    GROUP_ADMIN_INVITE_USERS,
    GROUP_ADMIN,
    GROUP_MEMBER,
    PM,
    DEFAULT_PERMISSIONS,
)

logger = logging.getLogger(__name__)


def chunks(lst: list, n: int) -> List[list]:
    return [lst[i : i + n] for i in range(0, len(lst), n)]


@loader.tds
class GeekSecurityMod(loader.Module):
    """Control security settings"""

    strings = {
        "name": "GeekSecurity",
        "no_command": "🚫 <b>Command </b><code>{}</code><b> not found!</b>",
        "permissions": "🔐 <b>Here you can configure permissions for </b><code>{}{}</code>",
        "close_menu": "🙈 Close this menu",
        "global": "🔐 <b>Here you can configure global bounding mask. If the permission is excluded here, it is excluded everywhere!</b>",
        "owner": "🤴 Owner",
        "sudo": "🤵 Sudo",
        "support": "💁‍♂️ Support",
        "group_owner": "🧛‍♂️ Group owner",
        "group_admin_add_admins": "👨‍💻 Admin (add admins)",
        "group_admin_change_info": "👨‍💻 Admin (change info)",
        "group_admin_ban_users": "👨‍💻 Admin (ban)",
        "group_admin_delete_messages": "👨‍💻 Admin (delete msgs)",
        "group_admin_pin_messages": "👨‍💻 Admin (pin)",
        "group_admin_invite_users": "👨‍💻 Admin (invite)",
        "group_admin": "👨‍💻 Admin (any)",
        "group_member": "👥 In group",
        "pm": "🤙 In PM",
        "owner_list": "🤴 <b>Users in group </b><code>owner</code><b>:</b>\n\n{}",
        "sudo_list": "🤵‍♀️ <b>Users in group </b><code>sudo</code><b>:</b>\n\n{}",
        "support_list": "🙋‍♂️ <b>Users in group </b><code>support</code><b>:</b>\n\n{}",
        "no_owner": "🤴 <b>There is no users in group </b><code>owner</code>",
        "no_sudo": "🤵‍♀️ <b>There is no users in group </b><code>sudo</code>",
        "no_support": "🙋‍♂️ <b>There is no users in group </b><code>support</code>",
        "owner_added": '🤴 <b><a href="tg://user?id={}">{}</a> added to group </b><code>owner</code>',
        "sudo_added": '🤵‍♀️ <b><a href="tg://user?id={}">{}</a> added to group </b><code>sudo</code>',
        "support_added": '🙋‍♂️ <b><a href="tg://user?id={}">{}</a> added to group </b><code>support</code>',
        "owner_removed": '🤴 <b><a href="tg://user?id={}">{}</a> removed from group </b><code>owner</code>',
        "sudo_removed": '🤵‍♀️ <b><a href="tg://user?id={}">{}</a> removed from group </b><code>sudo</code>',
        "support_removed": '🙋‍♂️ <b><a href="tg://user?id={}">{}</a> removed from group </b><code>support</code>',
        "no_user": "🚫 <b>Specify user to permit</b>",
        "group_usage": (
            "❓ <b>Usage:</b>\n<code>{prefix}{group}</code> - the list\n"
            "<code>{prefix}{group} add &lt;user&gt;</code> - add\n"
            "<code>{prefix}{group} rm &lt;user&gt;</code> - remove\n"
            "The user is an id, @username or a reply to their message"
        ),
        "owners_only": "🚫 <b>Only owners can change the groups</b>",
        "not_a_user": "🚫 <b>Specified entity is not a user</b>",
        "li": '⦿ <b><a href="tg://user?id={}">{}</a></b>',
        "warning": (
            '⚠️ <b>Please, confirm, that you want to add <a href="tg://user?id={}">{}</a> '
            "to group </b><code>{}</code><b>!\n"
            "This action may reveal personal info and grant "
            "full or partial access to userbot to this user</b>"
        ),
        "cancel": "🚫 Cancel",
        "confirm": "👑 Confirm",
        "self": "🚫 <b>You can't promote/demote yourself!</b>",
        "perm_set": "Security value set!",
        "mask_set": "Bounding mask value set!",
        "p_you": "you, always an owner",
        "p_owner_note": "Full access, including code execution. Like {prefix}owner add",
        "p_sudo_note": "Most commands, but not the owner-only ones. Like {prefix}sudo add",
        "p_support_note": (
            "Only commands allowed for support, and only after Support is turned on "
            "in Allowed globally below. Like {prefix}support add"
        ),
        "p_user": "Add user",
        "p_user_ph": "id or @username",
        "p_add": "Add",
        "p_remove": "Remove",
        "p_add_confirm": "Add this user to the group {}? It gives access to your userbot",
        "p_remove_confirm": "Remove this user from the group?",
        "p_added": "{} added to the group {}",
        "p_self": "You can't add or remove yourself",
        "p_global": "Allowed globally",
        "p_global_note": "Bounding mask, like {prefix}security: a group turned off here can't run any command",
        "p_owner_mask": "Owner can't be turned off: you would lose access to your commands",
        "p_user_not_found": "Can't find {}",
        "p_not_user": "{} is not a user",
        "p_user_empty": "Enter a user id or @username",
    }

    strings_ru = {
        "_cls_doc": "Права доступа к командам",
        "_cmd_doc_security": "[команда] - Настроить, кому доступна команда",
        "_cmd_doc_owner": "[add|rm <пользователь>] - Владельцы: полный доступ, включая выполнение кода. Без аргументов — список",
        "_cmd_doc_sudo": "[add|rm <пользователь>] - Sudo: большинство команд, кроме доступных только владельцу. Без аргументов — список",
        "_cmd_doc_support": "[add|rm <пользователь>] - Поддержка: только разрешённые для неё команды. Без аргументов — список",
        "group_usage": (
            "❓ <b>Как пользоваться:</b>\n<code>{prefix}{group}</code> — список\n"
            "<code>{prefix}{group} add &lt;пользователь&gt;</code> — добавить\n"
            "<code>{prefix}{group} rm &lt;пользователь&gt;</code> — убрать\n"
            "Пользователь — ID, @username или ответ на его сообщение"
        ),
        "owners_only": "🚫 <b>Менять группы может только владелец</b>",
        "no_command": "🚫 <b>Команда </b><code>{}</code><b> не найдена!</b>",
        "permissions": "🔐 <b>Здесь можно настроить права для </b><code>{}{}</code>",
        "close_menu": "🙈 Закрыть меню",
        "global": "🔐 <b>Здесь настраивается общая маска. Если право выключено здесь, оно выключено везде!</b>",
        "owner_list": "🤴 <b>Пользователи в группе </b><code>owner</code><b>:</b>\n\n{}",
        "sudo_list": "🤵‍♀️ <b>Пользователи в группе </b><code>sudo</code><b>:</b>\n\n{}",
        "support_list": "🙋‍♂️ <b>Пользователи в группе </b><code>support</code><b>:</b>\n\n{}",
        "no_owner": "🤴 <b>В группе </b><code>owner</code><b> нет пользователей</b>",
        "no_sudo": "🤵‍♀️ <b>В группе </b><code>sudo</code><b> нет пользователей</b>",
        "no_support": "🙋‍♂️ <b>В группе </b><code>support</code><b> нет пользователей</b>",
        "owner_added": '🤴 <b><a href="tg://user?id={}">{}</a> добавлен в группу </b><code>owner</code>',
        "sudo_added": '🤵‍♀️ <b><a href="tg://user?id={}">{}</a> добавлен в группу </b><code>sudo</code>',
        "support_added": '🙋‍♂️ <b><a href="tg://user?id={}">{}</a> добавлен в группу </b><code>support</code>',
        "owner_removed": '🤴 <b><a href="tg://user?id={}">{}</a> убран из группы </b><code>owner</code>',
        "sudo_removed": '🤵‍♀️ <b><a href="tg://user?id={}">{}</a> убран из группы </b><code>sudo</code>',
        "support_removed": '🙋‍♂️ <b><a href="tg://user?id={}">{}</a> убран из группы </b><code>support</code>',
        "no_user": "🚫 <b>Укажите пользователя</b>",
        "not_a_user": "🚫 <b>Указанный объект — не пользователь</b>",
        "warning": (
            '⚠️ <b>Подтвердите, что хотите добавить <a href="tg://user?id={}">{}</a> '
            "в группу </b><code>{}</code><b>!\n"
            "Это может раскрыть личные данные и дать этому пользователю "
            "полный или частичный доступ к юзерботу</b>"
        ),
        "cancel": "🚫 Отмена",
        "confirm": "👑 Подтвердить",
        "self": "🚫 <b>Нельзя повысить или понизить самого себя!</b>",
        "perm_set": "Права сохранены!",
        "mask_set": "Общая маска сохранена!",
        "owner": "🤴 Владелец",
        "sudo": "🤵 Sudo",
        "support": "💁‍♂️ Поддержка",
        "group_owner": "🧛‍♂️ Владелец группы",
        "group_admin_add_admins": "👨‍💻 Админ (назначает админов)",
        "group_admin_change_info": "👨‍💻 Админ (меняет инфо)",
        "group_admin_ban_users": "👨‍💻 Админ (баны)",
        "group_admin_delete_messages": "👨‍💻 Админ (удаление)",
        "group_admin_pin_messages": "👨‍💻 Админ (закрепы)",
        "group_admin_invite_users": "👨‍💻 Админ (приглашения)",
        "group_admin": "👨‍💻 Админ (любой)",
        "group_member": "👥 Участник группы",
        "pm": "🤙 В личке",
        "p_you": "вы, всегда владелец",
        "p_owner_note": "Полный доступ, включая выполнение кода. Как {prefix}owner add",
        "p_sudo_note": "Большинство команд, кроме доступных только владельцу. Как {prefix}sudo add",
        "p_support_note": (
            "Только команды для поддержки, и только после включения «Поддержка» "
            "в «Разрешено глобально» ниже. Как {prefix}support add"
        ),
        "p_user": "Добавить пользователя",
        "p_user_ph": "ID или @username",
        "p_add": "Добавить",
        "p_remove": "Убрать",
        "p_add_confirm": "Добавить пользователя в группу {}? Это даёт доступ к вашему юзерботу",
        "p_remove_confirm": "Убрать пользователя из группы?",
        "p_added": "{} добавлен в группу {}",
        "p_self": "Нельзя добавить или убрать себя",
        "p_global": "Разрешено глобально",
        "p_global_note": "Общая маска, как в {prefix}security: выключенная здесь группа не может выполнять никакие команды",
        "p_owner_mask": "Владельца выключить нельзя: вы потеряете доступ к своим командам",
        "p_user_not_found": "Не удалось найти {}",
        "p_not_user": "{} — не пользователь",
        "p_user_empty": "Введите ID пользователя или @username",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "🔐"

    async def miniapp_page(self) -> list:
        """Security groups and the global bounding mask"""
        prefix = utils.get_prefix(self._db)

        def s(key):
            # Notes name commands: with the prefix that is set
            return self.strings(key).replace("{prefix}", prefix)

        me = (await self._client.get_me(True)).user_id
        sections = []

        groups = {
            group: sorted(set(self._db.get(security.__name__, group, [])) - {me}, key=str)
            for group in ("owner", "sudo", "support")
        }
        everyone = [me] + [user for users in groups.values() for user in users]
        names = dict(zip(everyone, await ui.names_of(self._client, everyone)))

        for group, users in groups.items():
            items = []
            if group == "owner":
                items.append(ui.item("owner:me", names[me], s("p_you")))

            for user in users:
                items.append(
                    ui.item(
                        f"{group}:{user}",
                        names[user],
                        str(user),
                        s("p_remove"),
                        functools.partial(self._p_remove, group, user),
                        confirm=s("p_remove_confirm"),
                    )
                )

            sections.append(
                ui.section(
                    *items,
                    ui.input(
                        f"{group}_add",
                        s("p_user"),
                        "",
                        functools.partial(self._p_add, group),
                        placeholder=s("p_user_ph"),
                        submit=s("p_add"),
                        confirm=s("p_add_confirm").format(group),
                    ),
                    title=s(group),
                    note=s(f"p_{group}_note"),
                )
            )

        mask = self._db.get(security.__name__, "bounding_mask", DEFAULT_PERMISSIONS)
        sections.append(
            ui.section(
                *[
                    ui.toggle(f"mask:{group}", s(group), allowed, functools.partial(self._p_mask, group))
                    for group, allowed in self._perms_map(mask).items()
                ],
                title=s("p_global"),
                note=s("p_global_note"),
            )
        )
        return sections

    def _p_reload(self) -> None:
        # Rights are cached by the dispatcher: apply the change at once
        dispatcher = getattr(self._client, "dispatcher", None)
        if dispatcher is not None:
            dispatcher.security._reload_rights()  # skipcq: PYL-W0212

    async def _p_add(self, group: str, value: str) -> str:
        user = await ui.resolve_user(
            self._client,
            value,
            empty=self.strings("p_user_empty"),
            not_found=self.strings("p_user_not_found"),
            not_user=self.strings("p_not_user"),
        )
        if user.id == (await self._client.get_me(True)).user_id:
            raise ui.UIError(self.strings("p_self"))

        self._set_member(group, user.id, True)
        return self.strings("p_added").format(get_display_name(user), group)

    def _p_remove(self, group: str, user: int) -> None:
        self._set_member(group, user, False)

    def _set_member(self, group: str, user: int, member: bool) -> None:
        """Add to or remove from a group. Shared by the page and the commands"""
        users = set(self._db.get(security.__name__, group, [])) - {user}
        if member:
            users.add(user)
        self._db.set(security.__name__, group, list(users))
        self._p_reload()
        # Owners have the Panel button in the bot's menu
        miniapp = getattr(self.allmodules, "miniapp", None)
        if group == "owner" and miniapp is not None:
            miniapp.owners_changed(self._client)

    def _switch_bit(self, mask: int, group: str, allowed: bool) -> int:
        """`mask` with the bit of `group` set or cleared. Shared by the page and
        the .security buttons: OWNER can't be masked off (raises ui.UIError)"""
        if group == "owner" and not allowed:
            raise ui.UIError(self.strings("p_owner_mask"))

        bit = security.BITMAP[group.upper()]
        return mask | bit if allowed else mask & ~bit

    def _set_global_bit(self, group: str, allowed: bool) -> None:
        mask = self._db.get(security.__name__, "bounding_mask", DEFAULT_PERMISSIONS)
        self._db.set(security.__name__, "bounding_mask", self._switch_bit(mask, group, allowed))

    def _p_mask(self, group: str, allowed: bool) -> None:
        self._set_global_bit(group, allowed)

    def _prefix(self) -> str:
        return utils.escape_html(self._db.get(main.__name__, "command_prefix", False) or ".")

    async def client_ready(self, client, db) -> None:
        self._db = db
        self._client = client

        self._me = (await client.get_me()).id

    async def inline__switch_perm(
        self, call: aiogram.types.CallbackQuery, command: str, group: str, level: bool
    ) -> None:
        cmd = self.allmodules.commands[command]
        key = f"{cmd.__module__}.{cmd.__name__}"
        try:
            mask = self._switch_bit(self._command_mask(cmd), group, level)
        except ui.UIError as e:
            return await call.answer(str(e), show_alert=True)

        masks = self._db.get(security.__name__, "masks", {})
        masks[key] = mask
        self._db.set(security.__name__, "masks", masks)

        await call.answer(self.strings("perm_set"))
        await call.edit(
            self.strings("permissions").format(self._prefix(), command),
            reply_markup=self._build_markup(cmd),
        )

    async def inline__switch_perm_bm(
        self, call: aiogram.types.CallbackQuery, group: str, level: bool
    ) -> None:
        try:
            self._set_global_bit(group, level)
        except ui.UIError as e:
            return await call.answer(str(e), show_alert=True)

        await call.answer(self.strings("mask_set"))
        await call.edit(
            self.strings("global"), reply_markup=self._build_markup_global()
        )

    @staticmethod
    async def inline_close(call: aiogram.types.CallbackQuery) -> None:
        await call.delete()

    def _build_markup(self, command: FunctionType) -> List[List[dict]]:
        perms = self._get_current_perms(command)
        buttons = [
            {
                "text": f"{'✅' if level else '🚫'} {self.strings[group]}",
                "callback": self.inline__switch_perm,
                "args": (command.__name__[:-3], group, not level),
            }
            for group, level in perms.items()
        ]

        return chunks(buttons, 2) + [
            [{"text": self.strings("close_menu"), "callback": self.inline_close}]
        ]

    def _build_markup_global(self) -> List[List[dict]]:
        perms = self._get_current_bm()
        buttons = [
            {
                "text": f"{'✅' if level else '🚫'} {self.strings[group]}",
                "callback": self.inline__switch_perm_bm,
                "args": (group, not level),
            }
            for group, level in perms.items()
        ]

        return chunks(buttons, 2) + [
            [{"text": self.strings("close_menu"), "callback": self.inline_close}]
        ]

    def _get_current_bm(self) -> dict:
        return self._perms_map(
            self._db.get(security.__name__, "bounding_mask", DEFAULT_PERMISSIONS)
        )

    @staticmethod
    def _perms_map(perms: int) -> dict:
        return {
            "owner": bool(perms & OWNER),
            "sudo": bool(perms & SUDO),
            "support": bool(perms & SUPPORT),
            "group_owner": bool(perms & GROUP_OWNER),
            "group_admin_add_admins": bool(perms & GROUP_ADMIN_ADD_ADMINS),
            "group_admin_change_info": bool(perms & GROUP_ADMIN_CHANGE_INFO),
            "group_admin_ban_users": bool(perms & GROUP_ADMIN_BAN_USERS),
            "group_admin_delete_messages": bool(perms & GROUP_ADMIN_DELETE_MESSAGES),
            "group_admin_pin_messages": bool(perms & GROUP_ADMIN_PIN_MESSAGES),
            "group_admin_invite_users": bool(perms & GROUP_ADMIN_INVITE_USERS),
            "group_admin": bool(perms & GROUP_ADMIN),
            "group_member": bool(perms & GROUP_MEMBER),
            "pm": bool(perms & PM),
        }

    def _command_mask(self, command: FunctionType) -> int:
        """Stored mask of a command, or its decorator's, or the default one"""
        return self._db.get(security.__name__, "masks", {}).get(
            f"{command.__module__}.{command.__name__}",
            getattr(
                command, "security", self._client.dispatcher.security._default
            ),  # skipcq: PYL-W0212
        )

    def _get_current_perms(self, command: FunctionType) -> dict:
        return self._perms_map(self._command_mask(command))

    @loader.owner
    async def securitycmd(self, message: Message) -> None:
        """[command] - Configure command's security settings"""
        args = utils.get_args_raw(message).lower().strip()
        if args and args not in self.allmodules.commands:
            await utils.answer(message, self.strings("no_command").format(utils.escape_html(args)))
            return

        if not args:
            await self.inline.form(
                self.strings("global"),
                reply_markup=self._build_markup_global(),
                message=message,
                ttl=5 * 60,
            )
            return

        cmd = self.allmodules.commands[args]

        await self.inline.form(
            self.strings("permissions").format(self._prefix(), args),
            reply_markup=self._build_markup(cmd),
            message=message,
            ttl=5 * 60,
        )

    async def _resolve_user(self, message: Message, args: str) -> None:
        """The user in `args` (id or @username) or of the replied message"""
        reply = await message.get_reply_message()

        if not args and not reply:
            await utils.answer(message, self.strings("no_user"))
            return

        user = None

        if args:
            try:
                if str(args).isdigit():
                    args = int(args)

                user = await self._client.get_entity(args)
            except Exception:
                pass

        if user is None:
            if reply is None or reply.sender_id is None:
                await utils.answer(message, self.strings("no_user"))
                return

            user = await self._client.get_entity(reply.sender_id)

        if not isinstance(user, User):
            await utils.answer(message, self.strings("not_a_user"))
            return

        if user.id == self._me:
            await utils.answer(message, self.strings("self"))
            return

        return user

    async def _add_to_group(
        self,
        message: Union[Message, "aiogram.types.CallbackQuery"],  # noqa: F821
        group: str,
        confirmed: bool = False,
        user: int = None,
        args: str = "",
    ) -> None:
        if user is None:
            user = await self._resolve_user(message, args)
            if not user:
                return

        if isinstance(user, int):
            user = await self._client.get_entity(user)

        if not confirmed:
            await self.inline.form(
                self.strings("warning").format(
                    user.id, utils.escape_html(get_display_name(user)), group
                ),
                message=message,
                ttl=10 * 60,
                reply_markup=[
                    [
                        {
                            "text": self.strings("cancel"),
                            "callback": self.inline_close,
                        },
                        {
                            "text": self.strings("confirm"),
                            "callback": self._add_to_group,
                            "args": (group, True, user.id),
                        },
                    ]
                ],
            )
            return

        self._set_member(group, user.id, True)

        m = self.strings(f"{group}_added").format(
            user.id,
            utils.escape_html(get_display_name(user)),
        )

        if isinstance(message, Message):
            await utils.answer(
                message,
                m,
            )
        else:
            await message.edit(m)

    async def _remove_from_group(self, message: Message, group: str, args: str) -> None:
        user = await self._resolve_user(message, args)
        if not user:
            return

        self._set_member(group, user.id, False)

        m = self.strings(f"{group}_removed").format(
            user.id,
            utils.escape_html(get_display_name(user)),
        )

        await utils.answer(message, m)

    async def _list_group(self, message: Message, group: str) -> None:
        _resolved_users = []
        for user in self._db.get(security.__name__, group, []) + (
            [self._me] if group == "owner" else []
        ):
            try:
                _resolved_users += [await self._client.get_entity(user)]
            except Exception:
                pass

        if _resolved_users:
            await utils.answer(
                message,
                self.strings(f"{group}_list").format(
                    "\n".join(
                        [
                            self.strings("li").format(
                                i.id, utils.escape_html(get_display_name(i))
                            )
                            for i in _resolved_users
                        ]
                    )
                ),
            )
        else:
            await utils.answer(message, self.strings(f"no_{group}"))

    def _is_owner(self, user_id: int) -> bool:
        return user_id == self._me or user_id in self._db.get(security.__name__, "owner", [])

    async def _group_command(self, message: Message, group: str) -> None:
        """`add <user>`, `rm <user>` or the list. Lists are for owner and
        sudo, changes only for owners: otherwise `sudo` could add itself to
        `owner` and get owner-only commands like `.eval` (code execution)"""
        action, _, args = utils.get_args_raw(message).strip().partition(" ")
        action = action.lower()
        if action in ("", "list"):
            await self._list_group(message, group)
            return

        if action not in ("add", "rm"):
            await utils.answer(message, self.strings("group_usage", message).format(
                prefix=utils.escape_html(utils.get_prefix(self._db)), group=group,
            ))
            return

        if not self._is_owner(message.sender_id):
            await utils.answer(message, self.strings("owners_only", message))
            return

        if action == "add":
            await self._add_to_group(message, group, args=args.strip())
        else:
            await self._remove_from_group(message, group, args.strip())

    async def ownercmd(self, message: Message) -> None:
        """[add|rm <user>] - Owners: full access, including code execution. Without arguments: the list"""
        await self._group_command(message, "owner")

    async def sudocmd(self, message: Message) -> None:
        """[add|rm <user>] - Sudo: most commands, but not the owner-only ones. Without arguments: the list"""
        await self._group_command(message, "sudo")

    async def supportcmd(self, message: Message) -> None:
        """[add|rm <user>] - Support: only commands allowed for support. Without arguments: the list"""
        await self._group_command(message, "support")
