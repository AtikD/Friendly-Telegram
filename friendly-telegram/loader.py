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

"""Loads modules from disk and dispatches stuff, and stores state"""

import ast
import asyncio
import functools
import importlib
import importlib.util
import inspect
import logging
import os
import re
import shutil
import sys

from . import utils, security, inline
from .translations.dynamic import Strings


class LoadError(Exception):
    def __init__(self, error_message):  # skipcq: PYL-W0231
        self._error = error_message

    def __str__(self) -> str:
        return self._error


class ModUnload(Exception):
    """Silent module unloading."""
    def __init__(self, error_message):  # skipcq: PYL-W0231
        self._error = error_message

    def __str__(self) -> str:
        return self._error


def use_fs_for_modules():
    return bool(utils.read_config().get("use_fs_for_modules", False))


def test(*args, **kwargs):
    return lambda func: func


owner = security.owner
sudo = security.sudo
support = security.support
group_owner = security.group_owner
group_admin_add_admins = security.group_admin_add_admins
group_admin_change_info = security.group_admin_change_info
group_admin_ban_users = security.group_admin_ban_users
group_admin_delete_messages = security.group_admin_delete_messages
group_admin_pin_messages = security.group_admin_pin_messages
group_admin_invite_users = security.group_admin_invite_users
group_admin = security.group_admin
group_member = security.group_member
pm = security.pm
unrestricted = security.unrestricted

MODULES_NAME = "modules"
# Keys for layout switch: a command typed with the wrong keyboard layout
ru_keys = """ёйцукенгшщзхъфывапролджэячсмитьбю.Ё"№;%:?ЙЦУКЕНГ
ШЩЗХЪФЫВАПРОЛДЖЭ/ЯЧСМИТЬБЮ, """
en_keys = """`qwertyuiop[]asdfghjkl;'zxcvbnm,./~@#$%^&QWERTYUIOP{
}ASDFGHJKL:"|ZXCVBNM<>? """
# RU <-> EN, shared with the dispatcher (prefix)
LAYOUT_SWITCH = str.maketrans(ru_keys + en_keys, en_keys + ru_keys)


LOADED_MODULES_DIR = os.path.join(utils.get_base_dir(), "loaded_modules")
if not os.path.isdir(LOADED_MODULES_DIR):
    os.mkdir(LOADED_MODULES_DIR, mode=0o755)


def _pid_alive(pid: int) -> bool:
    if os.name == "nt":
        return _pid_alive_windows(pid)

    try:
        os.kill(pid, 0)  # signal 0 only checks that the process exists
    except ProcessLookupError:
        return False
    except OSError:
        return True  # exists, but belongs to another user

    return True


def _pid_alive_windows(pid: int) -> bool:
    """On Windows `os.kill(pid, 0)` terminates the process, so ask the OS"""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

    process_query_limited_information, still_active, error_access_denied = 0x1000, 259, 5
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        # Exists, but belongs to another user (e.g. a system process)
        return ctypes.get_last_error() == error_access_denied

    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def _packages_dir() -> str:
    """Third-party package modules (archives) are unpacked here: a package
    needs real files, its submodules are imported from disk, maybe lazily.
    Nothing in it outlives the process. Each process has its own folder (a
    `--setup` or a second checkout run must not wipe the running bot's
    files), `os.execl` restart keeps the pid, so the own folder is cleared
    too, and the folders of dead processes are removed"""
    root = os.path.join(LOADED_MODULES_DIR, ".packages")
    if os.path.isdir(root):
        for name in os.listdir(root):
            if not name.isdigit() or int(name) == os.getpid() or not _pid_alive(int(name)):
                shutil.rmtree(os.path.join(root, name), ignore_errors=True)

    return os.path.join(root, str(os.getpid()))


PACKAGES_DIR = _packages_dir()


def is_package(path: str) -> bool:
    """A module may be a folder with `__init__.py` (a package)"""
    return os.path.isfile(os.path.join(path, "__init__.py"))


def find_modules(directory: str) -> list:
    """Modules of a folder: `name.py` files and `name/` packages. Names
    starting with "_" or "." are skipped, they are helpers of other modules"""
    found = []
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if name[0] in "_.":
            continue

        if (len(name) > 3 and name.endswith(".py") and os.path.isfile(path)) or is_package(path):
            found.append(path)

    return found


def remove_saved(cls_name: str) -> None:
    """Remove the copy of a module in `loaded_modules` (`use_fs_for_modules`):
    `Name.py` or the `Name/` package"""
    path = os.path.join(LOADED_MODULES_DIR, cls_name)
    if os.path.isfile(path + ".py"):
        os.remove(path + ".py")
        logging.debug(f"Removed {cls_name} file")

    if is_package(path):
        shutil.rmtree(path)
        logging.debug(f"Removed {cls_name} package")


def module_spec(module_name: str, path: str):
    """Import spec of a module file or a package folder. A package gets
    `__path__`, so `from . import helpers` finds its other files"""
    if os.path.isdir(path):
        return importlib.util.spec_from_file_location(
            module_name, os.path.join(path, "__init__.py"), submodule_search_locations=[path]
        )

    return importlib.util.spec_from_file_location(module_name, path)


def translatable_docstring(cls):
    """Decorator that makes triple-quote docstrings translatable"""

    @functools.wraps(cls.config_complete)
    def config_complete(self, *args, **kwargs):
        for command_, func_ in get_commands(cls).items():
            try:
                func_.__doc__ = self.strings[f"_cmd_doc_{command_}"]
            except AttributeError:
                func_.__func__.__doc__ = self.strings[f"_cmd_doc_{command_}"]
        self.__doc__ = self.strings["_cls_doc"]
        return self.config_complete._old_(self, *args, **kwargs)

    config_complete._old_ = cls.config_complete
    cls.config_complete = config_complete

    for command, func in get_commands(cls).items():
        cls.strings["_cmd_doc_" + command] = inspect.getdoc(func)

    cls.strings["_cls_doc"] = inspect.getdoc(cls)

    return cls


tds = translatable_docstring  # Shorter name for modules to use


def ratelimit(func):
    """
    Decorator that causes ratelimiting
    for this command to be enforced more strictly
    """
    func.ratelimit = True
    return func


class ModuleConfig(dict):
    """Like a dict but contains doc for each key"""

    def __init__(self, *entries):
        keys = []
        values = []
        defaults = []
        docstrings = []
        for i, entry in enumerate(entries):
            if i % 3 == 0:
                keys.append(entry)
            elif i % 3 == 1:
                values.append(entry)
                defaults.append(entry)
            else:
                docstrings.append(entry)

        super().__init__(zip(keys, values))
        self._docstrings = dict(zip(keys, docstrings))
        self._defaults = dict(zip(keys, defaults))

    def getdoc(self, key, message=None):
        """Get the documentation by key"""
        ret = self._docstrings[key]
        if callable(ret):
            try:
                ret = ret(message)
            except TypeError:  # Invalid number of params
                logging.debug("%s using legacy doc trnsl", key)
                ret = ret()

        return ret

    def getdef(self, key):
        """Get the default value by key"""
        return self._defaults[key]


class Module:
    strings = {"name": "Unknown"}

    def config_complete(self):
        """Will be called when module.config is populated"""

    async def client_ready(self, client, db):
        """Will be called after client is ready (after config_loaded)"""

    async def on_unload(self):
        """Will be called after unloading / reloading module"""

    # Called after client_ready, for internal use only.
    # Must not be used by non-core modules
    async def _client_ready2(self, client, db):
        pass


def get_commands(mod):
    """Introspect the module to get its commands"""
    # https://stackoverflow.com/a/34452/5509575
    return {
        method_name[:-3]: getattr(mod, method_name)
        for method_name in dir(mod)
        if callable(getattr(mod, method_name))
        and len(method_name) > 3
        and method_name[-3:] == "cmd"
    }


def get_inline_handlers(mod):
    """Introspect the module to get its inline handlers"""
    return {
        method_name[:-15]: getattr(mod, method_name)
        for method_name in dir(mod)
        if callable(getattr(mod, method_name))
        and len(method_name) > 15
        and method_name[-15:] == "_inline_handler"
    }


BOT_COMMAND_RE = re.compile(r"[a-z0-9_]{1,32}")


def get_bot_commands(mod):
    """Introspect the module to get commands of the inline bot:
    `<name>_bot_command` methods, `<name>` as Telegram allows it"""
    return {
        method_name[:-12]: getattr(mod, method_name)
        for method_name in dir(mod)
        if callable(getattr(mod, method_name))
        and method_name.endswith("_bot_command")
        and BOT_COMMAND_RE.fullmatch(method_name[:-12])
    }


def get_callback_handlers(mod):
    """Introspect the module to get its callback handlers"""
    return {
        method_name[:-17]: getattr(mod, method_name)
        for method_name in dir(mod)
        if callable(getattr(mod, method_name))
        and len(method_name) > 17
        and method_name[-17:] == "_callback_handler"
    }


class Modules:
    """Stores all registered modules"""

    def __init__(self, use_inline=True):
        self.commands = {}
        self.aliases = {}
        self.modules = []  # skipcq: PTC-W0052
        self.watchers = []
        self.deleted_watchers = []
        self._log_handlers = []
        self.client = None
        self.use_inline = use_inline

    def register_all(self, mods=None):  # skipcq: PYL-W0613
        """Load all modules in the module directory"""

        cached = []
        if not mods:
            mods = find_modules(os.path.join(utils.get_base_dir(), MODULES_NAME))

            if use_fs_for_modules():
                cached = find_modules(LOADED_MODULES_DIR)
                mods += cached

        logging.debug(mods)

        for mod in mods:
            try:
                name = os.path.basename(mod.rstrip(os.sep))
                if not os.path.isdir(mod):
                    name = name[:-3]

                module_name = f"{__package__}.{MODULES_NAME}.{name}"
                logging.debug(module_name)
                spec = module_spec(module_name, mod)
                # `<file>` means shipped with the userbot (`.help`, premium
                # emoji). A saved third-party module gets its path, like
                # `.loadmod <path>`, so it isn't saved again either
                self.register_module(spec, module_name, mod if mod in cached else "<file>")
            except BaseException as e:
                logging.exception("Failed to load module %s due to %s:", mod, e)

    def register_module(self, spec, module_name, origin="<file>"):
        """Register single module from importlib spec"""

        # The previous version (and its package files: `from . import x`
        # would take them from `sys.modules` instead of the new files) is
        # put back if the new one fails, it keeps working
        previous = {
            name: mod
            for name, mod in sys.modules.items()
            if name == module_name or name.startswith(module_name + ".")
        }
        for name in previous:
            del sys.modules[name]

        try:
            module = importlib.util.module_from_spec(spec)
            sys.modules[
                module_name
            ] = module  # Do this early for the benefit of RaphielGang compat layer
            spec.loader.exec_module(module)
            ret = None

            for key, value in vars(module).items():
                if key.endswith("Mod") and isinstance(value, type) and issubclass(value, Module):
                    if value.__module__.startswith(module_name + "."):
                        # The class lives in a file of the package: the module
                        # is still known (unload, DB of the loader) by the package
                        value.__module__ = module_name

                    ret = value()

            if ret is None:
                ret = module.register(module_name)
                if not isinstance(ret, Module):
                    raise TypeError(f"Instance is not a Module, it is {type(ret)}")
        except BaseException:
            for name in [name for name in sys.modules if name == module_name or name.startswith(module_name + ".")]:
                del sys.modules[name]

            sys.modules.update(previous)
            raise

        if hasattr(module, "__version__"):
            ret.__version__ = module.__version__

        ret.__origin__ = origin
        ret._py_module = module  # see `_release`
        self.complete_registration(ret)

        cls_name = ret.__class__.__name__

        if use_fs_for_modules() and origin == "<string>":
            # A module loaded again is a new version: the saved one is replaced
            path = os.path.join(LOADED_MODULES_DIR, cls_name)
            try:
                remove_saved(cls_name)

                if spec.submodule_search_locations:
                    shutil.copytree(
                        spec.submodule_search_locations[0], path,
                        ignore=shutil.ignore_patterns("__pycache__"),
                    )
                else:
                    with open(path + ".py", "w") as f:
                        f.write(spec.loader.data.decode("utf-8"))

                logging.debug(f"Saved {cls_name} to file")
            except Exception:
                # The module itself works, only the copy for the next start is missing
                logging.exception(f"Can't save {cls_name} to file")

        return ret

    def owner_of(self, func):
        """The module instance a command or a watcher belongs to, or None.
        A `@staticmethod` one is a plain function without `__self__`"""
        owner = getattr(func, "__self__", None)
        if owner is not None:
            return owner

        for module in self.modules:
            if (
                func in getattr(module, "commands", {}).values()
                or func is getattr(module, "watcher", None)
                or func is getattr(module, "deleted_watcher", None)
            ):
                return module

        return None

    def register_commands(self, instance):
        """Register commands from instance"""
        for command, func in instance.commands.items():
            # Commands are case-insensitive: the key is always in lower case
            key = command.lower()
            if key in self.commands:
                old = self.owner_of(self.commands[key])
                if old is not None and old.__class__.__name__ != instance.__class__.__name__:
                    logging.debug("Duplicate command %s", command)

                logging.debug("Replacing command for %r", self.commands[key])

            if not func.__doc__:
                logging.debug("Missing docs for %s", command)

            self.commands[key] = func

    def register_watcher(self, instance):
        """Register watcher from instance"""
        try:
            if instance.watcher:
                for watcher in self.watchers.copy():
                    if (
                        self.owner_of(watcher).__class__.__name__
                        == instance.__class__.__name__
                    ):
                        logging.debug("Removing watcher for update %r", watcher)
                        self.watchers.remove(watcher)
                self.watchers += [instance.watcher]
        except AttributeError:
            pass

        deleted_watcher = getattr(instance, "deleted_watcher", None)
        if callable(deleted_watcher):
            for watcher in self.deleted_watchers.copy():
                if (
                    self.owner_of(watcher).__class__.__name__
                    == instance.__class__.__name__
                ):
                    logging.debug("Removing deleted watcher for update %r", watcher)
                    self.deleted_watchers.remove(watcher)

            self.deleted_watchers += [deleted_watcher]

    def complete_registration(self, instance):
        """Complete registration of instance"""
        instance.allmodules = self
        instance.geektg = True
        instance.log = self.log  # Like botlog from PP
        # The old version stops answering now and finishes its `on_unload`
        # before the new `client_ready` (`send_ready_one` waits for it). If
        # the new version fails, the module is gone: it was unloaded already
        instance._replaced = [
            self.remove_instance(module, aliases=False)
            for module in self.modules.copy()
            if module.__class__.__name__ == instance.__class__.__name__
        ]

        self.modules += [instance]

    def remove_instance(self, module, aliases=True) -> asyncio.Future:
        """Forget a module instance: its commands, watchers, inline forms and
        (with `aliases`) the aliases of its commands. A new version of the
        module keeps the aliases. Returns the task of `_release`. Removing
        it again does nothing: `on_unload` is called once"""
        if getattr(module, "_removal", None) is not None:
            return module._removal

        logging.debug("Removing module %r", module)
        if module in self.modules:
            self.modules.remove(module)

        own = list(getattr(module, "commands", {}).values())

        def of_module(func) -> bool:
            return getattr(func, "__self__", None) is module or func in own

        names = [name for name, func in self.commands.items() if of_module(func)]
        for name in names:
            del self.commands[name]

        if aliases:
            for alias, command in self.aliases.copy().items():
                if command.lower() in names:
                    del self.aliases[alias]

        # In place: the dispatcher may be iterating over them
        self.watchers[:] = [func for func in self.watchers if not of_module(func)]
        self.deleted_watchers[:] = [func for func in self.deleted_watchers if not of_module(func)]

        # Buttons of its forms would call code of the removed module
        unload_forms_of = getattr(getattr(self, "inline", None), "unload_forms_of", None)
        if unload_forms_of is not None:
            unload_forms_of([module])

        module._removal = asyncio.ensure_future(self._release(module))
        return module._removal

    @staticmethod
    async def _release(module):
        """Let a removed module clean up and forget its code. Every `.loadmod`
        gets a new name, so old versions would stay in memory until a restart"""
        try:
            await asyncio.wait_for(asyncio.gather(module.on_unload()), timeout=5)
        except Exception:
            logging.exception("Failed to unload module %r", module)

        py_module = getattr(module, "_py_module", None)
        path = getattr(py_module, "__path__", None)
        if path and os.path.dirname(os.path.abspath(path[0])) == os.path.abspath(PACKAGES_DIR):
            # Unpacked from an archive for this load only (`.loadmod` of a
            # folder on disk is loaded in place and is never removed)
            shutil.rmtree(path[0], ignore_errors=True)

        # Names are reused by `.dlmod` and by other accounts of the process:
        # the entry may already be another module
        name = module.__module__
        if py_module is None or sys.modules.get(name) is not py_module:
            return

        for key in [key for key in sys.modules if key == name or key.startswith(name + ".")]:
            del sys.modules[key]

    def dispatch(self, command):
        """Dispatch command to appropriate module: the command itself, an
        alias, then both typed with the other keyboard layout"""
        swapped = str.translate(command, LAYOUT_SWITCH).lower()
        for name in (command, self.aliases.get(command.lower()), self.aliases.get(swapped), swapped):
            if name is not None and name.lower() in self.commands:
                return name, self.commands[name.lower()]

        return command, None

    def send_config(self, db, babel, skip_hook=False):
        """Configure modules. A module that fails is removed, the rest start"""
        for mod in self.modules.copy():
            try:
                self.send_config_one(mod, db, babel, skip_hook)
            except Exception:
                self.remove_instance(mod)

    @staticmethod
    def send_config_one(mod, db, babel=None, skip_hook=False):
        """Send config to single instance"""
        if hasattr(mod, "config"):
            modcfg = db.get(mod.__module__, "__config__", {})
            for conf in mod.config.keys():
                if conf in modcfg.keys():
                    mod.config[conf] = modcfg[conf]
                else:
                    mod.config[conf] = mod.config.getdef(conf)

        if babel is not None and not hasattr(mod, "name"):
            mod.name = mod.strings["name"]

        if hasattr(mod, "strings") and babel is not None:
            # Built-in translations: `strings_ru = {...}` next to `strings`
            translations = {
                attr[len("strings_"):]: getattr(mod, attr)
                for attr in dir(type(mod))
                if attr.startswith("strings_") and isinstance(getattr(mod, attr, None), dict)
            }
            mod.strings = Strings(mod.__module__, mod.strings, babel, translations)

        if skip_hook:
            return

        mod.babel = babel

        try:
            mod.config_complete()
        except Exception as e:
            logging.exception(f"Failed to send mod config complete signal due to {e}")
            raise

    async def send_ready(self, client, db, allclients):
        """Send all data to all modules"""
        self.client = client

        # Register inline manager anyway, so the modules
        # can access its `init_complete`
        inline_manager = inline.InlineManager(client, db, self)

        # Register only if it is not disabled
        if self.use_inline:
            try:
                await inline_manager._register_manager()
            except Exception:
                # Bot API or BotFather is down, or answered something
                # unexpected: the userbot works without the inline bot
                logging.exception("Inline bot is not started")
                inline_manager.init_complete = False
                if inline_manager.bot is not None:
                    await inline_manager.bot.session.close()

        # We save it to `Modules` attribute, so not to re-init
        # it everytime module is loaded. Then we can just
        # re-assign it to all modules
        self.inline = inline_manager

        try:
            # A broken module is logged and unloaded by `send_ready_one`. It
            # re-raises for `.loadmod`, but here it must not stop the rest
            # (aliases in `_client_ready2`)
            await asyncio.gather(
                *[
                    self.send_ready_one(mod, client, db, allclients)
                    for mod in self.modules
                ],
                return_exceptions=True,
            )
            await asyncio.gather(
                *[mod._client_ready2(client, db) for mod in self.modules]
            )  # pylint: disable=W0212
        except Exception as e:
            logging.exception(f"Failed to send mod init complete signal due to {e}")

    async def send_ready_one(self, mod, client, db, allclients) -> bool:
        """Start a module. `False` if it unloaded itself (`ModUnload`), other
        errors are raised. Either way it is removed"""
        mod.allclients = allclients
        mod.inline = self.inline

        # The replaced version must finish `on_unload` first: both may use
        # the same chats, files or handlers
        replaced, mod._replaced = getattr(mod, "_replaced", []), []
        if replaced:
            await asyncio.gather(*replaced, return_exceptions=True)

        try:
            await mod.client_ready(client, db)
        except ModUnload as e:
            logging.warning(f"Module {mod.__class__.__name__} unloaded itself: {e}")
            self.remove_instance(mod)
            return False  # don't register its commands and watchers
        except Exception as e:
            logging.exception(
                "Failed to send mod init complete "
                "signal for %r due to %s, attempting unload",
                mod,
                e,
            )
            self.remove_instance(mod)
            raise

        if not hasattr(mod, "commands"):
            mod.commands = get_commands(mod)

        if not hasattr(mod, "inline_handlers"):
            mod.inline_handlers = get_inline_handlers(mod)

        if not hasattr(mod, "callback_handlers"):
            mod.callback_handlers = get_callback_handlers(mod)

        if not hasattr(mod, "bot_commands"):
            mod.bot_commands = get_bot_commands(mod)

        if mod not in self.modules:
            return False  # replaced or unloaded while starting

        self.register_commands(mod)
        self.register_watcher(mod)
        return True

    def get_classname(self, name):
        return next(
            (
                module.__class__.__module__
                for module in reversed(self.modules)
                if name in (module.name, module.__class__.__module__)
            ),
            name,
        )

    def unload_module(self, classname):
        """Remove module and all stuff from it. `classname` is the class name
        or the module name, in any case. Returns names of removed modules"""
        worked = []
        wanted = classname.lower()

        for module in self.modules.copy():
            names = (str(getattr(module, "name", "")), module.__class__.__name__)
            if wanted in (name.lower() for name in names):
                worked += [module.__module__]

                if use_fs_for_modules():
                    remove_saved(module.__class__.__name__)

                self.remove_instance(module)

        return worked

    def set_config_value(self, module, option, value, db):
        """Set config `option` of `module` and save it to database.

        `value` is a string: Python literals (numbers, lists, `True`...) are
        parsed, everything else stays a string. Empty string or `None`
        resets option to default"""
        if option not in module.config:
            raise KeyError(option)

        saved = db.setdefault(module.__module__, {}).setdefault("__config__", {})

        if value is None or value == "":
            saved.pop(option, None)
        else:
            try:
                value = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                pass

            saved[option] = value

        self.send_config_one(module, db, skip_hook=True)
        db.save()
        return module.config[option]

    def add_alias(self, alias, cmd):
        """Make an alias"""
        cmd = cmd.lower().strip()  # commands are kept in lower case
        if cmd not in self.commands:
            return False

        self.aliases[alias.lower().strip()] = cmd
        return True

    def remove_alias(self, alias):
        """Remove an alias"""
        try:
            del self.aliases[alias.lower().strip()]
        except KeyError:
            return False

        return True

    async def log(self, type_, *, group=None, affected_uids=None, data=None):
        return await asyncio.gather(
            *[fun(type_, group, affected_uids, data) for fun in self._log_handlers]
        )

    def register_logger(self, logger):
        self._log_handlers.append(logger)
