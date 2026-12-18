"""
    █ █ ▀ █▄▀ ▄▀█ █▀█ ▀    ▄▀█ ▀█▀ ▄▀█ █▀▄▀█ ▄▀█
    █▀█ █ █ █ █▀█ █▀▄ █ ▄  █▀█  █  █▀█ █ ▀ █ █▀█

    Copyright 2022 t.me/hikariatama
    Licensed under the GNU GPLv3
    Modified by AtikD, 2026
"""

# meta pic: https://img.icons8.com/fluency/48/000000/chatbot.png

import difflib
import functools
import inspect
import re
from .. import loader, utils, main
from ..inline import handler_doc
from ..miniapp import ui
from telethon.tl.functions.channels import JoinChannelRequest
import logging

from telethon.tl.types import Message

logger = logging.getLogger(__name__)

MAX_FOUND = 15  # commands in search results
LONG_LIST = 10  # a longer list of modules is collapsed

# "<args> - description", ".command <args>" and "description" are all in use
ARGS = re.compile(r"^([<\[(].*?[>\])])(?:\s+[-–—]+\s+|\s*$)(.*)$")


@loader.tds
class HelpMod(loader.Module):
    """List of modules and commands"""

    strings = {
        "name": "Help",
        "not_found": "🚫 <b>Nothing found for</b> <code>{}</code>",
        "maybe": "\n🔍 <b>Maybe you need:</b> {}",
        "header": "📖 <b>Modules: {}, commands: {}</b>",
        "hidden": "\n👀 Hidden: {}, show: <code>{}help -f</code>",
        "hint": "\n<i>{}help [module, command or a word to search]</i>",
        "installed": "🔮 <b>Installed</b>",
        "core": "💻 <b>Built-in</b>",
        "undoc": "No description",
        "aliases": "Aliases: {}",
        "of_module": "📖 <b>Module:</b> <code>{}</code>",
        "found": "🔍 <b>Found for</b> <code>{}</code><b>: {}</b>",
        "more": "\n\n<i>And {} more, make the search more exact</i>",
        "no_mod": "🚫 <b>Specify module to hide</b>",
        "hidden_now": "👀 <b>Hidden now:</b> {}",
        "hidden_mod": "🙈 <b>Hidden:</b> {}",
        "shown_mod": "👀 <b>Shown again:</b> {}",
        "joined": "👩‍💼 <b>Joined the</b> <a href='https://t.me/GeekTGChat'>support chat</a>",
        "partial_access": "\n<i>Only the commands available to you are listed</i>",
        "p_shown": "Shown in .help",
        "p_shown_note": "A hidden module still works, it is only left out of the list, like .helphide",
    }

    strings_ru = {
        "_cls_doc": "Список модулей и команд",
        "_cmd_doc_help": (
            "[модуль, команда или слово для поиска] - Показать справку\n"
            "-f - вместе со скрытыми модулями"
        ),
        "_cmd_doc_helphide": "<модули> - Скрыть модули из списка или вернуть их\nНесколько модулей - через пробел",
        "_cmd_doc_support": "Вступить в чат поддержки GeekTG",
        "not_found": "🚫 <b>Ничего не найдено:</b> <code>{}</code>",
        "maybe": "\n🔍 <b>Возможно, вы искали:</b> {}",
        "header": "📖 <b>Модулей: {}, команд: {}</b>",
        "hidden": "\n👀 Скрыто: {}, показать: <code>{}help -f</code>",
        "hint": "\n<i>{}help [модуль, команда или слово для поиска]</i>",
        "installed": "🔮 <b>Установленные</b>",
        "core": "💻 <b>Встроенные</b>",
        "undoc": "Нет описания",
        "aliases": "Алиасы: {}",
        "of_module": "📖 <b>Модуль:</b> <code>{}</code>",
        "found": "🔍 <b>Найдено по запросу</b> <code>{}</code><b>: {}</b>",
        "more": "\n\n<i>И ещё {}, уточните запрос</i>",
        "no_mod": "🚫 <b>Укажите модуль, который нужно скрыть</b>",
        "hidden_now": "👀 <b>Сейчас скрыты:</b> {}",
        "hidden_mod": "🙈 <b>Скрыто:</b> {}",
        "shown_mod": "👀 <b>Снова видно:</b> {}",
        "joined": "👩‍💼 <b>Вступил в</b> <a href='https://t.me/GeekTGChat'>чат поддержки</a>",
        "partial_access": "\n<i>Показаны только доступные вам команды</i>",
        "p_shown": "Показывать в .help",
        "p_shown_note": "Скрытый модуль продолжает работать, его просто нет в списке, как в .helphide",
    }

    # ---------------------------------------------------------- mini app page

    miniapp_icon = "📖"

    def miniapp_page(self) -> list:
        """Which modules .help lists (same list as .helphide)"""
        hidden = set(self.get("hide", []))
        names = sorted(
            {
                str(m.strings["name"])
                for m in self.allmodules.modules
                if hasattr(m, "strings") and "name" in m.strings
            },
            key=str.lower,
        )
        return [
            ui.section(
                *[
                    ui.toggle(f"show:{name}", name, name not in hidden, functools.partial(self._p_show, name))
                    for name in names
                ],
                title=self.strings("p_shown"),
                note=self.strings("p_shown_note"),
            )
        ]

    def _p_show(self, name: str, shown: bool) -> None:
        hidden = [m for m in self.get("hide", []) if m != name]
        if not shown:
            hidden.append(name)
        self.set("hide", hidden)

    def get(self, *args) -> dict:
        return self._db.get(self.strings["name"], *args)

    def set(self, *args) -> None:
        return self._db.set(self.strings["name"], *args)

    # ------------------------------------------------------------------- data

    @staticmethod
    def _name(mod) -> str:
        try:
            return str(mod.strings["name"])
        except (AttributeError, KeyError, TypeError):
            return str(getattr(mod, "name", mod.__class__.__name__))

    def _prefix(self) -> str:
        return self._db.get(main.__name__, "command_prefix", False) or "."

    @staticmethod
    def _translated(mod, key: str):
        """The docstring in the current language: `__doc__` itself is set only
        at the start and is shared by all accounts"""
        try:
            return mod.strings(key)
        except Exception:  # no such key, or `strings` of an old module is a dict
            return None

    def _doc(self, mod, command: str, func) -> tuple:
        """(arguments, description) of a command"""
        doc = self._translated(mod, f"_cmd_doc_{command}") or inspect.getdoc(func) or ""
        first, _, rest = inspect.cleandoc(doc).partition("\n")
        usage = re.match(rf"^\W?{re.escape(command)}\b\s*(.*)$", first, re.I)
        if usage and first[:1] in (".", self._prefix()):
            first = usage[1]

        args = ""
        if match := ARGS.match(first):
            # "[a] [b] - text": take all the arguments up to the dash
            left, dash, right = first.partition(" - ")
            args, first = (left, right) if dash else (match[1], match[2])

        return args.strip(), f"{first}\n{rest}".strip()

    async def _available(self, message: Message) -> tuple:
        """([(module, {command: func}, {inline handler: func})], is something
        not available to the sender). Permissions are always respected"""
        found, partial = [], False
        # Without the bot (`--no-inline`, or it failed to start) inline
        # handlers don't work: they are neither listed nor counted
        inline_ready = getattr(getattr(self, "inline", None), "init_complete", False)
        for mod in self.allmodules.modules:
            if not hasattr(mod, "commands"):
                logger.error(f"Module {mod.__class__.__name__} is not inited yet")
                continue

            commands = {
                name: func
                for name, func in mod.commands.items()
                if await self.allmodules.check_security(message, func)
            }
            every = getattr(mod, "inline_handlers", {}) if inline_ready else {}
            handlers = {
                name: func
                for name, func in every.items()
                if self.inline.check_inline_security(func, message.sender_id)
            }
            partial = partial or len(commands) < len(mod.commands) or len(handlers) < len(every)
            if commands or handlers:
                found.append((mod, commands, handlers))

        found.sort(key=lambda item: self._name(item[0]).lower())
        return found, partial

    # ------------------------------------------------------------------ texts

    def _command(self, mod, command: str, func, short: bool = False) -> str:
        """Lines about one command"""
        args, text = self._doc(mod, command, func)
        if short:
            text = text.split("\n")[0]

        line = f"<code>{utils.escape_html(self._prefix() + command)}</code>"
        if args:
            line += f" {utils.escape_html(args)}"
        line += f"\n<i>{utils.escape_html(text or self.strings('undoc'))}</i>"

        aliases = [a for a, target in self.allmodules.aliases.items() if target.lower() == command.lower()]
        if aliases and not short:
            names = ", ".join(self._prefix() + alias for alias in sorted(aliases))
            line += "\n" + self.strings("aliases").format(utils.escape_html(names))
        return line

    def _module(self, mod, commands: dict, handlers: dict) -> str:
        """Everything about one module"""
        icon = "💻" if getattr(mod, "__origin__", None) == "<file>" else "🔮"
        blocks = [f"{icon} <b>{utils.escape_html(self._name(mod))}</b>"]
        if doc := self._translated(mod, "_cls_doc") or inspect.getdoc(mod):
            blocks[0] += f"\n{utils.escape_html(doc)}"

        blocks += [self._command(mod, name, func) for name, func in commands.items()]
        for name, func in handlers.items():
            blocks.append(
                f"🎹 <code>@{self.inline.bot_username} {utils.escape_html(name)}</code>\n"
                f"<i>{utils.escape_html(handler_doc(func).strip() or self.strings('undoc'))}</i>"
            )
        return "\n\n".join(blocks)

    def _group(self, title: str, items: list, collapsed: bool) -> str:
        """A titled list of modules in a quote"""
        lines = []
        for mod, commands, handlers in items:
            names = [*commands, *(f"🎹 {name}" for name in handlers)]
            lines.append(
                f"<b>{utils.escape_html(self._name(mod))}</b>: {utils.escape_html(', '.join(names))}"
            )
        tag = "blockquote expandable" if collapsed else "blockquote"
        return f"\n\n{title}\n<{tag}>" + "\n".join(lines) + "</blockquote>"

    def _overview(self, available: list, partial: bool, force: bool) -> str:
        """The answer to `.help` without arguments"""
        # The setting itself isn't cleaned up: modules may be not loaded yet
        hide = [] if force else self.get("hide", [])
        shown = [item for item in available if self._name(item[0]) not in hide]
        prefix = utils.escape_html(self._prefix())

        text = self.strings("header").format(len(shown), sum(len(item[1]) for item in shown))
        if len(shown) < len(available):
            text += self.strings("hidden").format(len(available) - len(shown), prefix)
        if partial:
            text += self.strings("partial_access")
        text += self.strings("hint").format(prefix)

        core = [item for item in shown if getattr(item[0], "__origin__", None) == "<file>"]
        installed = [item for item in shown if item not in core]
        if installed:
            text += self._group(self.strings("installed"), installed, len(installed) > LONG_LIST)
        if core:
            text += self._group(self.strings("core"), core, bool(installed) or len(core) > LONG_LIST)
        return text

    def _search(self, query: str, available: list) -> str:
        """Commands with the query in the name, description or module name"""
        needle = query.lower()
        by_name, by_text = [], []
        for mod, commands, _ in available:
            about = f"{self._name(mod)} {self._translated(mod, '_cls_doc') or inspect.getdoc(mod) or ''}"
            for name, func in commands.items():
                if needle in name.lower():
                    by_name.append((mod, name, func))
                elif needle in " ".join((about, *self._doc(mod, name, func))).lower():
                    by_text.append((mod, name, func))

        query = utils.escape_html(query)
        if found := by_name + by_text:
            text = self.strings("found").format(query, len(found))
            for item in found[:MAX_FOUND]:
                text += "\n\n" + self._command(*item, short=True)
            if len(found) > MAX_FOUND:
                text += self.strings("more").format(len(found) - MAX_FOUND)
            return text

        names = {}
        for mod, commands, _ in available:
            names[self._name(mod).lower()] = self._name(mod)
            names.update({name.lower(): self._prefix() + name for name in commands})
        text = self.strings("not_found").format(query)
        if close := difflib.get_close_matches(needle, names, n=3):
            text += self.strings("maybe").format(
                ", ".join(f"<code>{utils.escape_html(names[name])}</code>" for name in close)
            )
        return text

    # --------------------------------------------------------------- commands

    async def helphidecmd(self, message: Message) -> None:
        """<modules> - Hide modules from the list or show them again
        Split modules by spaces"""

        def listed(names):
            return ", ".join(f"<code>{utils.escape_html(name)}</code>" for name in names)

        current = list(self.get("hide", []))
        args = utils.get_args(message)
        if not args:
            text = self.strings("no_mod")
            if current:
                text += "\n" + self.strings("hidden_now").format(listed(current))
            await utils.answer(message, text)
            return

        known = {self._name(mod).lower(): self._name(mod) for mod in self.allmodules.modules}
        hidden, shown, unknown = [], [], []
        for arg in dict.fromkeys(arg.lower() for arg in args):
            if not (name := known.get(arg)):
                unknown.append(arg)
            elif name in current:
                current.remove(name)
                shown.append(name)
            else:
                current.append(name)
                hidden.append(name)

        if hidden or shown:
            self.set("hide", current)

        lines = []
        if hidden:
            lines.append(self.strings("hidden_mod").format(listed(hidden)))
        if shown:
            lines.append(self.strings("shown_mod").format(listed(shown)))
        if unknown:
            lines.append(self.strings("not_found").format(utils.escape_html(", ".join(unknown))))
        await utils.answer(message, "\n".join(lines))

    @loader.unrestricted
    async def helpcmd(self, message: Message) -> None:
        """[module, command or a word to search] - Show help
        -f - with hidden modules"""
        words = utils.get_args_raw(message).split()
        force = "-f" in words
        query = " ".join(word for word in words if word != "-f")
        available, partial = await self._available(message)

        if not query:
            await utils.answer(message, self._overview(available, partial, force))
            return

        for item in available:
            if query.lower() in (self._name(item[0]).lower(), item[0].__class__.__name__.lower()):
                await utils.answer(message, self._module(*item))
                return

        command = query.removeprefix(self._prefix()).lower()
        command = self.allmodules.aliases.get(command, command).lower()
        for mod, commands, _ in available:
            for name, func in commands.items():
                if name.lower() == command:
                    of_module = self.strings("of_module").format(utils.escape_html(self._name(mod)))
                    await utils.answer(message, f"{self._command(mod, name, func)}\n\n{of_module}")
                    return

        await utils.answer(message, self._search(query, available))

    async def supportcmd(self, message):
        """Joins the support GeekTG chat"""
        # Undecorated, so the dispatcher already limits it to OWNER|SUDO
        await self._client(JoinChannelRequest("https://t.me/GeekTGChat"))

        try:
            await self.inline.form(
                self.strings("joined", message),
                reply_markup=[
                    [{"text": "👩‍💼 Chat", "url": "https://t.me/GeekTGChat"}]
                ],
                ttl=10,
                message=message,
            )
        except Exception:
            await utils.answer(message, self.strings("joined", message))

    async def client_ready(self, client, db) -> None:
        self._client = client
        self._db = db
