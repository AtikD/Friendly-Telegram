# For module developers

A module is a Python file with one class. The userbot loads it, registers the class's commands and calls its handlers. This guide describes how a module is built and what it can use.

Other guides:

- [packages.md](packages.md) — a module of several files (a folder with `__init__.py`, a `.zip` archive);
- [inline.md](inline.md) — forms with buttons, galleries and inline commands through the bot;
- [miniapp.md](miniapp.md) — a module's own page in the control panel.

## Example

```python
# meta developer: @username
# scope: geektg_min 3.4.0

import logging

from telethon.tl.types import Message

from .. import loader, utils

logger = logging.getLogger(__name__)


@loader.tds
class GreeterMod(loader.Module):
    """Says hello and counts greetings"""

    strings = {
        "name": "Greeter",
        "hello": "👋 <b>Hello, {}!</b>",
        "count": "📊 <b>Greetings sent: {}</b>",
        "cfg_greeting": "Name used when no argument is given",
    }

    strings_ru = {
        "_cls_doc": "Здоровается и считает приветствия",
        "_cmd_doc_hello": "[имя] - Поздороваться",
        "_cmd_doc_hellocount": "Сколько раз поздоровались",
        "hello": "👋 <b>Привет, {}!</b>",
        "count": "📊 <b>Приветствий: {}</b>",
        "cfg_greeting": "Имя, если аргумент не указан",
    }

    def __init__(self):
        self.config = loader.ModuleConfig(
            "DEFAULT_NAME", "world", lambda m: self.strings("cfg_greeting", m),
        )

    async def client_ready(self, client, db):
        self._client = client
        self._db = db

    async def hellocmd(self, message: Message):
        """[name] - Say hello"""
        name = utils.get_args_raw(message) or self.config["DEFAULT_NAME"]
        count = self._db.get(__name__, "count", 0) + 1
        self._db.set(__name__, "count", count)
        await utils.answer(message, self.strings("hello", message).format(utils.escape_html(name)))

    async def hellocountcmd(self, message: Message):
        """How many times we said hello"""
        await utils.answer(message, self.strings("count", message).format(self._db.get(__name__, "count", 0)))
```

A module imports the userbot relatively (`from .. import loader, utils`): the package folder is named `friendly-telegram`, with a hyphen, and you can't write `import friendly-telegram`. Other parts of the userbot are imported the same way when you need them:

```python
from ..inline import GeekInlineQuery, rand  # inline commands, see inline.md
from ..miniapp import ui                    # panel page, see miniapp.md
```

Inside a module of several files there are three dots: `from ... import loader, utils` (see [packages.md](packages.md)).

## How the userbot finds the class

- It takes the class whose name ends in `Mod` and which subclasses `loader.Module`. Keep one such class per file: if there are several, the last one wins.
- The class is wrapped in the `@loader.tds` decorator. It is needed to translate command descriptions (see "Strings and translation").
- `strings` must have a `"name"` key — the module's name in `.help`, in the panel and in commands like `.unloadmod`. Pick a short name without spaces.
- The class docstring is the module's description in `.help`.
- You can set a version at file level: `__version__ = (1, 0, 0)`. It is shown in the load message.

Built-in modules live in `friendly-telegram/modules/`. Third-party modules are loaded with commands:

- `.loadmod` — a file in reply to a message or in the message itself, or a path on disk (`.loadmod ~/mymod.py`);
- `.dlmod <link>` — from a direct link to a file. `.dlmod` with a name instead of a link looks for the module in the repository from the `MODULES_REPO` setting of the Loader module; without arguments it lists the modules there;
- `.unloadmod <name>` unloads a module, `.clearmodules` removes all installed ones.

Modules from `.dlmod` are remembered and loaded again after a restart. A module from `.loadmod` is loaded after a restart only if `use_fs_for_modules` is on in `config.json`: then the userbot keeps a copy in `friendly-telegram/loaded_modules/`.

## Lifecycle

```python
def __init__(self): ...
```
Called on import. Create `self.config` here and nothing else: `self.strings` is still a plain dict, and there is no client, database or `self.inline` yet.

```python
def config_complete(self): ...
```
Synchronous. Called when `self.config` is filled and `self.strings` has become translatable. Rarely needed.

```python
async def client_ready(self, client, db): ...
```
The main place for setup: save `client` and `db` to attributes, prepare data, start background tasks. The module's commands and handlers are registered after `client_ready` finishes.

If `client_ready` raises, the module is not loaded. `raise loader.LoadError("text")` shows this text to the user on `.loadmod` and `.dlmod`. `raise loader.ModUnload("reason")` unloads the module without a traceback: the reason goes to the log, and `.loadmod` replies that the module unloaded itself.

```python
async def on_unload(self): ...
```
Called on `.unloadmod` and when the module is loaded again. It has 5 seconds to run. Stop background tasks and loops here, otherwise they keep running after the unload.

On reload, the old version stops answering commands at once, and `client_ready` of the new one starts only after `on_unload` of the old one finishes. If the new version fails in `config_complete` or `client_ready`, the module stays fully unloaded; if it fails to import (an error in the code), the old one keeps working.

After loading, the module has these attributes:

- `self.allmodules` — all modules (`loader.Modules`): `self.allmodules.modules`, the command dict `self.allmodules.commands`;
- `self.inline` — the inline manager (see [inline.md](inline.md));
- `self.allclients` — the clients of all accounts in the process;
- `self.name` — the value of `strings["name"]`.

## Commands

```python
async def hellocmd(self, message: Message): ...
```

Every class method whose name ends in `cmd` is a command: `hellocmd` is called as `.hello`. So helper methods must not be named this way.

- A command gets a copy of the message with the prefix already stripped from its text. Get arguments with `utils.get_args(message)` or `utils.get_args_raw(message)`.
- A command fires on both new and edited messages.
- Reply with `utils.answer(message, text)`: it edits your own message and sends a new one in reply to someone else's.
- If a command raises, the userbot writes in the chat that it failed, with a traceback by default.
- If two modules declare the same command, the command of the module loaded later works.
- `@loader.ratelimit` on a command makes the call rate limit stricter for users without owner, sudo and support rights.

The command docstring is its description in `.help`. Arguments go at the start of the first line, before ` - `; `.help` shows them apart from the description. The next lines are details: they are shown in `.help <module>` and `.help <command>`, while search results show only the first line.

```python
async def hellocmd(self, message):
    """[name] - Say hello
    Without a name uses DEFAULT_NAME from the config"""
```

## Permissions

Not only you can call a command. Decorators from `loader` set who can:

| Decorator | Who can call |
| --- | --- |
| no decorator | owner and sudo |
| `@loader.owner` | owner only |
| `@loader.sudo` | owner and sudo |
| `@loader.support` | owner, sudo and support |
| `@loader.group_owner` | owner, sudo and the group creator |
| `@loader.group_admin` | owner, sudo and group admins |
| `@loader.group_admin_add_admins`, `group_admin_change_info`, `group_admin_ban_users`, `group_admin_delete_messages`, `group_admin_pin_messages`, `group_admin_invite_users` | owner, sudo and group admins with this right |
| `@loader.group_member` | owner, sudo and any group member |
| `@loader.pm` | owner, sudo and anyone in a private chat |
| `@loader.unrestricted` | everyone |

- owner is the account itself and users from `.owneradd`, sudo is users from `.sudoadd`, support is users from `.supportadd`.
- All groups except owner and sudo are turned off globally by default: `@loader.group_member` starts letting group members in only after the owner turns this group on in `.security` (or on the GeekSecurity module page in the panel).
- The owner can override the rights of a single command: `.security <command>`.
- Mark with `@loader.owner` anything that can give owner rights or run code (managing rights, loading modules, restoring the database, running code). Otherwise sudo gets owner rights.

Rights of inline handlers are set differently — with `@allow:` and `@restrict:` lines in the docstring (see [inline.md](inline.md)).

## Message handlers

```python
async def watcher(self, message): ...
```

Gets every new message in all chats, **including the account's own outgoing messages** and commands (with the prefix, as sent). Edits don't come here. Service events (members joining and leaving, title changes and so on) come as `telethon.events.ChatAction.Event`, not `Message`, so check the type:

```python
async def watcher(self, message):
    if not isinstance(message, Message) or message.out:
        return  # only other people's messages
```

- Handlers of different modules run concurrently; an error in a handler goes to the log.
- Not called in chats from `.blacklist`.
- The user can turn off a module's handler: `.watcher <module>` — everywhere or by flags (`-c` only in chats, `-p` only in private chats, `-o` only outgoing, `-i` only incoming), `.watcherbl <module>` — in the current chat, `.watchers` — the list. These settings apply to messages, but not to service events.

```python
async def deleted_watcher(self, event): ...
```

Called when messages are deleted in any chat. `event` is `telethon.events.MessageDeleted.Event`:

- `event.deleted_ids` — a list of the deleted message ids;
- `event.chat_id` — the chat, if it is a channel or a supergroup. For private chats and basic groups Telegram doesn't report the chat, so it is `None`.

Telegram doesn't send the text of a deleted message. If you need it, the module saves messages in `watcher` itself and looks them up by id. `.blacklist` applies if the chat is known. `.watcher <module>` without flags turns off this handler too, `.watcherbl` — in chats where Telegram reports the chat.

```python
async def deleted_watcher(self, event):
    for msg_id in event.deleted_ids:
        logger.info(f"Message {msg_id} deleted in {event.chat_id or 'PM / group'}")
```

## Strings and translation

`strings` is declared as a dict, but after loading it becomes a callable object: `self.strings("key", message)` or `self.strings["key"]`. The second argument is optional. Keep all module texts in `strings`, not in the code.

Translations go next to it: a `strings_<language code>` dict, for example `strings_ru`. It only needs the translated keys; the rest are taken from `strings`.

The userbot and the panel share one language. It is set with `.setlang ru` (several languages separated by spaces, in order of priority) or with the language switch in the panel, and applies at once. The lookup order for a string:

1. a language pack added with `.addtrnsl`;
2. the module's `strings_<language>`;
3. `strings`.

`strings` are treated as English: if `en` comes before `ru` in the language list, they are used.

Descriptions for `.help` are translated in the same dict: `_cls_doc` is the module description, `_cmd_doc_<command>` is a command description. This works thanks to `@loader.tds`.

```python
strings_ru = {
    "_cls_doc": "Здоровается",
    "_cmd_doc_hello": "[имя] - Поздороваться",
}
```

## Module settings (`ModuleConfig`)

```python
def __init__(self):
    self.config = loader.ModuleConfig(
        "DEFAULT_NAME", "world", lambda m: self.strings("cfg_greeting", m),
        "LIMIT", 10, "Max items",
    )
```

Arguments come in threes: key, default value, description. The description is a string or a function of `message`; the function is needed for translation, because `self.strings` is not translated yet in `__init__`.

- Read a value as `self.config["DEFAULT_NAME"]`. It is filled by `config_complete` and `client_ready`.
- The user changes settings in the panel: the "Modules" tab → the module. The field type depends on the type of the default value: `bool`, `int`, `float`, `str`; anything else is edited as a Python literal.
- Changes are stored in the database under the module name (`__name__`) in the `__config__` key.

## Database

A module gets the database in `client_ready(client, db)` and usually saves it to `self._db`. The database is a dict of dicts stored in a JSON file.

```python
db.get(owner, key, default=None)
```
The value of key `key` of owner `owner`, or `default` if there is none.

```python
db.set(owner, key, value)
```
Writes the value and schedules a save to disk in 10 seconds; frequent writes are saved at once. The value must be JSON-serializable, otherwise `set` raises `TypeError` right away (for example, on `set()` or an object) and writes nothing. Returns a future: `await db.set(...)` saves at once and waits for the write. Usually there is no need to wait.

- As `owner` you usually pass the module's `__name__`. It is stable for built-in modules and for `.dlmod`. A module loaded from a file with `.loadmod` gets a new name on every load, so its data and settings won't be found after a reload. If this matters, use a fixed string, such as the class name.
- `db.get` returns the object from the database itself. If you change a list or a dict in place, the change is not saved until you call `db.set`.

## Scopes and metadata

Special comments in the module text, one per line. They are read by the third-party module loader (`.loadmod`, `.dlmod` and loading saved modules on start); in built-in modules they do nothing. In a module of several files they go in `__init__.py`.

- `# scope: inline` — the module needs the inline bot. If the bot is not running (`--no-inline` or it could not be created), the module is not loaded.
- `# scope: ffmpeg` — the module needs `ffmpeg` in `PATH`; without it the module is not loaded.
- `# scope: geektg_min 3.4.0` — the minimum userbot version; on an older one the module is not loaded. The version is written as three numbers, otherwise the scope is not checked (the log will have a warning).
- `# scope: disable_onload_docs` — don't list the commands in the load message, only the module description.
- `# requires: aiohttp pillow` — dependencies separated by spaces (package names or links). If importing the module raises `ImportError`, the userbot installs them with `uv pip install` into its environment and loads the module again. So import dependencies at the top of the file, not inside functions.
- `# meta developer: @username` — the author, shown in the load message.

## Premium emoji

Module replies are written in HTML, and they can use premium emoji (custom emoji). You need the emoji's document id and a plain emoji as a fallback:

```python
await utils.answer(message, f"{utils.emoji(5372954454653933911, '😀')} <b>Hello</b>")
```

`utils.emoji(document_id, fallback)` returns the tag `<tg-emoji emoji-id="5372954454653933911">😀</tg-emoji>`; you can also write it by hand. The Hikka module tag `<emoji document_id=5372954454653933911>😀</emoji>` works too.

- Tags work in `utils.answer` and in the usual client methods (`message.edit`, `message.reply`, `client.send_message`), because the userbot itself parses the client's HTML.
- The tag must contain exactly one plain emoji. If the account has no Telegram Premium, Telegram shows it instead of the premium emoji.
- Inline form texts are sent by the bot, and Telegram may show the plain emoji there. Tags don't work in button labels and in popup answers (`call.answer`).
- To find an id: reply to a message with the emoji you need with `.e [e.document_id for e in reply.entities or [] if hasattr(e, "document_id")]`.

In replies of built-in module commands, plain emoji are replaced with premium ones automatically if the account has Premium. Characters that are text by default (`©`, `↩`, `▪`, `➡`, `❤`) are replaced only if followed by U+FE0F (`❤️`). Replies of third-party modules are not changed: set premium emoji there explicitly.

## `utils` reference

Functions for common tasks. Synchronous unless marked `async`.

```python
async answer(message, response, **kwargs) -> list | tuple
```
Replies to a command. Edits your own message; for someone else's, sends a new one to the same chat (as a reply to the message the original one replied to). `response` is HTML text, a `Message`, `bytes` or a file. Text longer than 4096 characters is sent as a file. Other keyword arguments are passed to Telethon, plus `asfile=True` (send text as a file) and `filename=`. Link previews are off by default. If `message` is a list of messages, it replies to the first one and deletes the rest. Returns the sent or edited messages.

```python
get_args(message) -> list
```
Command arguments as a list. A quoted argument is one item: `.cmd "a b" c` → `["a b", "c"]`. Returns `False` if the message has no text, and the whole string if quotes are not closed.

```python
get_args_raw(message) -> str
```
Everything after the command name as one string; `""` without arguments, `False` if the message has no text.

```python
get_args_split_by(message, sep) -> list
```
Arguments split by `sep`, with spaces trimmed.

```python
async get_target(message, arg_no=0) -> int | None
```
The id of the user the command is about: a mention, argument number `arg_no`, the author of the replied message, or the other person in a private chat. `None` if it is not a user or it was not found.

```python
async get_user(message) -> User | None
```
The message sender. If it is not in the session cache, looks in dialogs or among the chat members. May return `None`.

```python
get_chat_id(message) -> int
```
The chat id without the minus and `-100`.

```python
get_entity_id(entity) -> int
```
The id of a user, chat or channel in Telethon format (with `-100` for channels).

```python
escape_html(text) -> str
escape_quotes(text) -> str
```
Escaping for HTML. Pass everything that came from a user through `escape_html`; `escape_quotes` also escapes `"` for attribute values.

```python
emoji(document_id, fallback) -> str
```
Premium emoji HTML (see "Premium emoji").

```python
run_sync(func, *args, **kwargs) -> Awaitable
```
Runs a blocking function in a separate thread: `await utils.run_sync(requests.get, url)`. Use it for anything that keeps the CPU busy for long or waits on the network synchronously, otherwise the whole userbot stalls.

```python
async mute(client, peer) -> None
```
Mutes a chat forever. An error only goes to the log.

```python
rand(length) -> str
```
A random string of Latin letters and digits.

```python
relocate_entities(entities, offset, text=None) -> list
```
Shifts message formatting by `offset` characters and trims it to the length of `text`. Removes the items that become empty. Changes the list passed in.

```python
merge(a, b) -> dict
```
Merges `a` into `b` (values from `a` win, nested dicts are merged, lists are joined without duplicates) and returns `b`.

```python
get_base_dir() -> str
get_dir(path) -> str
```
The `friendly-telegram` package folder and the folder containing the file `path` (for example, `utils.get_dir(__file__)`).

```python
get_version_raw() -> str
```
The userbot version, for example `"3.4.0"`.
