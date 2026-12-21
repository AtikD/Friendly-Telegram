# Control panel (Telegram Mini App)

The panel is the userbot's web menu inside Telegram. It opens from the chat with the userbot's inline bot and works in the Telegram apps on phones and computers and in Telegram Web.

The first part is for the owner: how to open the panel and what is in it. The second part is for developers: how a module adds its own menu to the panel (`miniapp_page`) and its own site for other people (`miniapp_public`).

---

# For the owner

## How to open

- The **Panel** button in the menu of the chat with the inline bot, to the left of the input field.
- `/start` in the bot: the card has a "🎛 Control panel" button.

The userbot sets the menu button itself on start and every time the panel address changes. If the button is missing (for example, you haven't written to the bot yet), send `/start` to the bot and open the panel from the card.

The panel needs the inline bot: with the `--no-inline` flag it can't be opened, and with `--no-miniapp` it doesn't start at all.

## Who can open it

Only owners: the userbot account itself and users in the `owner` group (GeekSecurity module). Telegram signs every panel request (`initData`), and the server checks the signature. Everyone else sees "You are not an owner of this userbot", even if they have the link. If you open the panel address in a regular browser, it asks you to open it from Telegram.

Login data is valid for an hour. If the panel has been open longer, close it and open it again.

## Tabs

- **Status**: account, uptime, version, build (a link to the commit), number of modules, inline bot, versions of Python, Telethon and aiogram. Buttons "Check for updates" (shows new commits, then "Install updates and restart" appears) and "Restart userbot". The language choice is at the bottom.
- **Menus**: modules that have their own menu (`miniapp_page`). Tap one to open its menu.
- **Modules**: installing a module by a link to its file, search by name and commands, the list of all modules. A module page here shows its settings (`ModuleConfig`), its commands and the "Unload module" button. An unloaded module isn't loaded after a restart either. Updater and Loader can't be unloaded from the panel (there is an explanation instead of the button, and the server rejects such a request): without them neither the panel nor commands could restart or update the userbot or install a module.
- **Logs**: the latest entries of the userbot log. At the bottom of the screen you choose the minimum level ("Debug", "Info", "Warning", "Error"), there is a refresh button and a menu with "Copy all" and "Clear log" (entries are removed for `.logs` too). Tapping a line copies it; new lines are highlighted after a refresh.

If a module has a menu, its page on the "Modules" tab starts with an "Open menu" link, and the menu ends with a "Settings and commands" link. The Back button returns to the tab the module was opened from.

Restart and update ask for confirmation, and the result is posted to your Saved Messages. After a restart the panel address may change, so the open window stops responding: close it and in a minute open the panel again from the bot menu.

## Language

The panel and the userbot share one language: the "Language" choice on the "Status" tab and the `.setlang` command change the same setting, at once and without a restart. The panel supports English and Russian. While no language is set, the panel takes the language of your Telegram and saves it as the userbot language. The text of the bot's menu button follows this language too.

## Panel address

The panel server listens only on `127.0.0.1:<port>` (in Docker with an own domain, also on the containers' internal network, for Caddy). The port is stored in `config.json` in the repository root (key `port`). On the first start a free random port is chosen; the `--port N` flag sets a different one and saves it too.

**Cloudflare quick tunnel** (default). The userbot starts `cloudflared` and gets an address like `https://….trycloudflare.com`. The address changes after every restart, but the bot's menu button is updated automatically. `install.sh` puts `cloudflared` into `~/.local/bin`, and `.update` updates it (`cloudflared update`). If it is missing, there is a warning in the log and the panel has no address.

**Own domain.** `install.sh` sets it up itself: it asks for the domain (or takes `--domain`), saves `miniapp_url` and a fixed port in `config.json`, and puts Caddy in front of the panel. If the server already has a web server, the installer doesn't touch it and prints what to add. By hand: point the domain's A record to the server, put an HTTPS proxy to `127.0.0.1:<port>` in front of the panel and add to `config.json`:

```json
{"miniapp_url": "https://panel.example.com"}
```

The port is the `port` key in `config.json`, or set it with `--port`.

Caddy gets and renews the certificate by itself. `/etc/caddy/Caddyfile`:

```
panel.example.com {
    reverse_proxy 127.0.0.1:<port>
}
```

nginx: first a plain server on port 80, then `sudo certbot --nginx -d panel.example.com` adds HTTPS and renewal.

```nginx
server {
    listen 80;
    server_name panel.example.com;

    location / {
        proxy_pass http://127.0.0.1:<port>;
        proxy_set_header Host $host;
    }
}
```

In Docker the domain is set in a `.env` file next to `docker-compose.yml`. Without it the panel uses the tunnel.

If the server has no web server yet, `docker compose up -d` starts a Caddy container, which gets the certificate by itself. Ports 80 and 443 must be free and open.

```
MINIAPP_URL=https://panel.example.com
COMPOSE_PROFILES=domain
```

If the server already has nginx (or another web server on 80/443), Caddy isn't needed. The panel is published only on the host's `127.0.0.1:8080`, and nginx proxies the domain to it, as in the example above, with `proxy_pass http://127.0.0.1:8080;`.

```
MINIAPP_URL=https://panel.example.com
PANEL_PORT=8080
```

After a restart `cloudflared` isn't started, and the address is permanent. The address must start with `https://`, otherwise there is an error in the log and the panel falls back to the tunnel. It is one address for all accounts of the process: the panel tells accounts apart by the bot it was opened from.

## The bot's main mini app

For links to module sites (`start_link`, see below) to open right over the chat, the panel must be the bot's main mini app. It can be set only in the @BotFather menu, so the userbot does it itself: on every start and for every new address it asks Telegram for the current main mini app address and, if it differs from the panel address, goes through a dialog with @BotFather (`/mybots` → bot → Bot Settings → Mini App). The chat with @BotFather is muted for this, and the dialog messages are deleted afterwards. If the dialog fails, there is a warning in the log, and links to module sites work through a button in the bot.

With the tunnel the address changes on every restart, so the dialog is repeated on every restart too. With your own domain it is needed only once.

---

# For module developers

## Your own menu: quick start

Define a `miniapp_page` method in the module that returns a list of sections made of `ui` widgets:

```python
# scope: geektg_min 3.2.0

from .. import loader
from ..miniapp import ui


@loader.tds
class HelloMod(loader.Module):
    """Says hello"""

    strings = {"name": "Hello"}
    miniapp_icon = "👋"  # icon in the menu list, optional

    async def client_ready(self, client, db):
        self._db = db

    def miniapp_page(self):
        return [
            ui.section(
                ui.toggle("enabled", "Reply to hello", self._db.get(__name__, "enabled", True), self._set_enabled),
                title="General",
            )
        ]

    def _set_enabled(self, value: bool):
        self._db.set(__name__, "enabled", value)
```

After loading, the module appears on the **Menus** tab, and its page has a switch.

## How it works

1. The panel requests the page, and the userbot calls `miniapp_page()`.
2. The user flips a switch, saves a field or taps a button. The panel sends the widget `id` and the value.
3. The userbot calls `miniapp_page()` **again**, finds the widget by `id`, checks the value and calls the widget's callback.
4. The page is built once more and goes to the panel with the new state.

Hence the rules:

- **Keep state in `db` or in module attributes**, not in the page. The page is a snapshot of the current state; it is rebuilt on every request.
- **An `id` must be unique on the page and the same between calls.** For list entries add a key: `f"user:{user_id}"`, `f"alias:{name}"`. If a widget with this `id` is gone on the next call, the panel shows "This control is gone, the page was refreshed".
- **`miniapp_page` is called often**: on opening and twice for every action. It must be fast, with no network requests on every call. Get user names with `ui.name_of` / `ui.names_of`, they are cached.
- `miniapp_page` and callbacks can be regular functions or `async`.

## Page

`miniapp_page` returns a list of sections. You can also return one section or just widgets: widgets outside sections are gathered into a section without a title. List items equal to `None` are skipped, so you can write `ui.section(...) if condition else None`.

## Widgets

All widgets come from `from ..miniapp import ui`. Labels (`label`, `title`) are converted to strings. Texts are shown as is, without markup: HTML tags appear literally.

### `ui.section(*items, title=None, note=None)`

A group of widgets, like a block in Telegram settings. `title` is the heading above the block, `note` is a grey caption below it. `None` items (and other empty values) are skipped:

```python
ui.section(
    ui.toggle(...),
    ui.button(...) if self._has_data else None,
    title="Data",
    note="Stored only on the userbot's server",
)
```

If a section has no items left (for example, there are no rules yet), the title isn't shown, and `note` becomes the empty-state text ("No rules yet"). An empty section without `note` isn't shown.

### `ui.text(value, hint=False, mono=False)`

A paragraph of text. `hint=True` is grey helper text, `mono=True` is a monospace block for code and command output. Empty text and `None` aren't shown.

### `ui.row(label, value="", url=None, module=None, page=None)`

A read-only "name — value" row.

- `url` makes the value a link (without a value, the link itself is shown). Only `https:`, `http:` and `tg:` links are allowed; others (`javascript:`, `data:`, relative) raise `ValueError`.
- `module="HelpMod"` (the module's **class** name) turns the row into a link to that module's "Settings and commands" page.
- `page="path"` opens a page of the module's own site in the same window (see "Module site for other people").
- An empty value or `None` (for example, a DB key that isn't set yet) is shown as a dash "—".

```python
ui.row("Notes", len(notes))
ui.row("Documentation", "Open", url="https://example.com/docs")
ui.row("Command prefix", prefix, module="CoreMod")
```

### `ui.toggle(id, label, value, on_change, doc=None)`

A switch. The callback gets a `bool`. If the callback fails, the switch goes back to its previous position. `doc` is a grey explanation under the label (the same for `input` and `select`).

### `ui.input(id, label, value, on_save, doc=None, placeholder=None, kind="text", max_length=None, submit=None, confirm=None)`

A field with a button.

- `kind`: `"text"`, `"number"` or `"multiline"` (several lines, grows with the content). Any other value raises `ValueError`.
- With `kind="number"` the callback gets an `int` (integers of any length arrive exactly) or a `float`; text, `inf` and `nan` are rejected with "Enter a number".
- `max_length` limits the length; it is checked both in the panel and on the server.
- Without `submit` the button is labelled "Save" and is active only if the value has changed.
- `submit="Add"` sets your own label. Such a button is active for any non-empty text: this is the mode for actions ("add to the list", "run").
- `confirm="Text?"` asks for confirmation before the call.
- In a single-line field Enter works like the button. `value=None` is shown as an empty field.

Make an "add to the list" field with the value `""`: after a successful action the page is redrawn and the field is cleared by itself. Unsaved text in the other fields of the page stays, if their value on the server hasn't changed.

### `ui.select(id, label, value, options, on_change, doc=None)`

A choice of one option. `options` is a list of values (`["fast", "safe"]`) or `(value, label)` pairs. Values are converted to strings, the callback gets a `str`, and the server itself rejects a value that isn't in the list. If the current `value` isn't in `options` (not set, or the option is gone), it is shown as a disabled entry. With empty `options` the choice is disabled and labelled "empty".

### `ui.color(id, label, value, on_change, presets=ui.COLORS, doc=None)`

A choice of a color: circles of ready colors (`presets`) and the system palette for any other. Colors are written as `"#rrggbb"`, another format in `value` or `presets` raises `ValueError`. The callback gets a lowercase `str`, for example `"#2481cc"`.

### `ui.image(id, load, alt="", version=None, height=200)`

A picture, for example a preview of the settings.

- `load()` takes no arguments and returns PNG, JPEG, WEBP or GIF bytes, it may be `async`. It is called after the page is shown, so a slow picture doesn't hold the page. `raise ui.UIError("text")` shows the text instead of the picture.
- `version` is any value the picture depends on: while it stays the same, the panel doesn't load the picture again. Without `version` the picture is loaded every time the page is redrawn.
- `height` is the height of the block in pixels, the whole picture is fitted into it. `alt` is a description for screen readers.

```python
ui.color("bg", "Background color", self._bg, self._set_bg),
ui.image("preview", self._draw_preview, "Preview", version=self._bg),
```

### `ui.button(id, label, on_click, style="default", confirm=None)`

A full-width button. `style`: `"default"`, `"primary"` (accent) or `"danger"` (red, for deleting and resetting); any other value raises `ValueError`. `confirm` sets a question before the call. The callback is called without arguments.

### `ui.item(id, title, subtitle=None, action=None, on_action=None, confirm=None)`

A list entry: a user, an alias, a link. `subtitle` is a grey line under the title. There can be an action on the right, for example "Remove": `action` (the label) and `on_action` (a callback without arguments) are set only together, otherwise `ValueError`. Without an action it is just a list row.

## Answering the user

**Success.** If the callback returns a string, it is shown as a popup message. If it returns `None`, the changed widget is just highlighted.

```python
def _set_text(self, value: str):
    self._set("text", value.strip())
    return self.strings("p_saved")
```

**Error.** `raise ui.UIError("text")` shows an error, and the widget goes back to its previous state: a switch and a choice snap back, a button and a list entry get a red popup message. For an input field the error text appears right under the field, and the entered text stays.

```python
def _set_limit(self, value: int):
    if not 1 <= value <= 100:
        raise ui.UIError("The limit is from 1 to 100")
    ...
```

`UIError` without text shows "Can't do it". Any other exception is shown as an error too (the exception type and text, for example `KeyError: 'boom'`) and goes to the log with a traceback. Use `UIError` for errors the user should understand. The module translates its text itself (`self.strings(...)`); the server translates the panel's own checks (number, length, list option, `resolve_user`) into the panel language.

## Lists and users

A typical "list + add field" section:

```python
# scope: geektg_min 3.4.0

import functools

from .. import loader
from ..miniapp import ui


@loader.tds
class UsersMod(loader.Module):
    """Keeps a list of users"""

    strings = {"name": "Users"}

    async def client_ready(self, client, db):
        self._client = client
        self._db = db

    async def miniapp_page(self):
        users = self._db.get(__name__, "users", [])
        names = await ui.names_of(self._client, users)  # names, cached
        return [
            ui.section(
                *[
                    ui.item(
                        f"user:{user_id}",
                        name,
                        str(user_id),
                        action="Remove",
                        on_action=functools.partial(self._remove, user_id),
                        confirm="Remove the user?",
                    )
                    for user_id, name in zip(users, names)
                ],
                ui.input("user_add", "Add a user", "", self._add,
                         placeholder="ID or @username", submit="Add"),
                title="Users",
            )
        ]

    async def _add(self, value: str):
        user = await ui.resolve_user(self._client, value)  # UIError if not found
        users = self._db.get(__name__, "users", [])
        if user.id in users:
            raise ui.UIError("Already in the list")
        self._db.set(__name__, "users", users + [user.id])
        return f"Added {await ui.name_of(self._client, user.id)}"

    def _remove(self, user_id: int):
        users = self._db.get(__name__, "users", [])
        self._db.set(__name__, "users", [u for u in users if u != user_id])
```

Helpers for such pages:

- `await ui.resolve_user(client, value, empty=None, not_found=None, not_user=None)` takes `@username`, `username` or an ID and returns a Telethon `User`. An empty value, a user that isn't found and a non-user (chat, channel) raise `UIError`. Default texts are shown in the panel language; your own are passed ready-made: `empty="…"`, `not_found="Can't find {}"`, `not_user="{} is not a user"` (`{}` is the entered value).
- `await ui.name_of(client, entity_id)` returns the name of a user or chat for a label and caches it. If the entity can't be found, it returns the ID as a string and retries no earlier than in 10 minutes.
- `await ui.names_of(client, entity_ids)` does the same for a list, with requests in parallel. It returns names in the order of `entity_ids`.
- `functools.partial` is handy for callbacks with a parameter.

## Translations

Put the page texts into `strings` and the translation into `strings_ru` (more in the "Translating a module" section of [mods.md](mods.md)). In built-in modules menu texts start with `p_`:

```python
strings = {
    "name": "Hello",
    "p_general": "General",
    "p_enabled": "Reply to hello",
}
strings_ru = {
    "p_general": "Основное",
    "p_enabled": "Отвечать на привет",
}

def miniapp_page(self):
    return [
        ui.section(
            ui.toggle("enabled", self.strings("p_enabled"), ..., self._set_enabled),
            title=self.strings("p_general"),
        )
    ]
```

The page is rebuilt on every request, so after the language is changed in the panel or with `.setlang`, it opens in the new language right away.

## Module settings (`ModuleConfig`)

You don't need a separate menu for settings: the panel itself shows everything from `self.config = loader.ModuleConfig(...)` in the "Settings" block of the module page ("Modules" tab). The field is chosen by the type of the default value:

| Default | In the panel |
|---|---|
| `True` / `False` | switch |
| `10` | integer field |
| `0.5` | number field |
| `"text"` | text field (`"123"` stays a string) |
| `[...]`, `{...}`, `None` and others | Python literal field |

The regular field is chosen only if the current value has the same type as the default; otherwise a literal field is shown. The exception is a `None` default: while the value isn't set, it is a literal, and when it holds a string, it is a text field. The "Edit as text" link switches any field to the literal mode, "Use the switch / field" switches it back. "Reset" restores the default value.

The module menu (`miniapp_page`) is for what `ModuleConfig` doesn't have: lists, actions, state, output.

## Limits and security

- **Owners only.** Every menu request is checked on the server; you don't need to check the user in callbacks.
- **No HTML or JS from modules.** A menu is described with data, and the panel draws it itself in the Telegram theme, so a module can't break the panel.
- **Values are checked before the callback:** type, an option from `options`, `max_length`, number. A request to a widget that doesn't exist or to a list entry without an action is rejected.
- **Don't block the event loop.** Run heavy synchronous work with `await utils.run_sync(func)`. A blocking call like `time.sleep` freezes the whole userbot together with the panel.
- **Run long actions in the background** (`asyncio.ensure_future(...)`) and return a text like "Started, the result will be posted to Saved Messages" at once: the panel waits for the response to its request.
- **Don't restart the userbot from a callback.** After a restart the panel address may change, and the open window stops responding. Save the change and return the text "restart the userbot on the Status tab": a restart from there shows the right screen.
- **Don't name methods ending in `cmd`.** Any module method with this ending (`_add_cmd`, `_p_cmd`) becomes a userbot command. Write `_add_command`.
- Make dangerous actions with `style="danger"` and `confirm=...`.

## Compatibility with old versions

`..miniapp` exists only in GeekTG 3.2.0+ (module sites and `ui.row(page=...)` since 3.4.0). If the module is meant only for new versions, set `# scope: geektg_min 3.2.0` (or `3.4.0`). Not every 3.4.0 build has the `ui.color` and `ui.image` widgets, so check them with `hasattr(ui, "color")`. If the module must load on old versions too, make the import optional. The method itself can stay: without the panel nobody calls it.

```python
from .. import loader

try:
    from ..miniapp import ui
except ImportError:  # GeekTG < 3.2.0 or classic FTG
    ui = None


@loader.tds
class CompatMod(loader.Module):
    """Works with and without the panel"""

    strings = {"name": "Compat"}

    # Without the panel nobody calls this method, so `ui` is already there
    def miniapp_page(self):
        return [ui.text("Hello")]
```

## Full example

An auto-responder: on/off, reply text, mode, a counter with reset and a list of excluded chats.

```python
# scope: geektg_min 3.2.0

import functools

from telethon.tl.types import Message

from .. import loader, utils
from ..miniapp import ui


@loader.tds
class AutoReplyMod(loader.Module):
    """Replies to private messages while you are away"""

    strings = {
        "name": "AutoReply",
        "p_general": "General",
        "p_enabled": "Reply to private messages",
        "p_text": "Reply text",
        "p_mode": "Reply",
        "p_every": "To every message",
        "p_once": "Once per chat",
        "p_stats": "Replies sent",
        "p_reset": "Reset the counter",
        "p_reset_confirm": "Reset the counter?",
        "p_skip": "Don't reply in chats",
        "p_skip_add": "Chat id",
        "p_add": "Add",
        "p_remove": "Remove",
        "p_bad_chat": "Enter a numeric chat id",
        "p_saved": "Saved",
    }

    strings_ru = {
        "p_general": "Основное",
        "p_enabled": "Отвечать в личке",
        "p_text": "Текст ответа",
        "p_mode": "Отвечать",
        "p_every": "На каждое сообщение",
        "p_once": "Один раз в чате",
        "p_stats": "Отправлено ответов",
        "p_reset": "Сбросить счётчик",
        "p_reset_confirm": "Сбросить счётчик?",
        "p_skip": "Не отвечать в чатах",
        "p_skip_add": "ID чата",
        "p_add": "Добавить",
        "p_remove": "Убрать",
        "p_bad_chat": "Введите числовой ID чата",
        "p_saved": "Сохранено",
    }

    miniapp_icon = "💬"

    async def client_ready(self, client, db):
        self._db = db
        self._replied = set()  # chats answered in the "once" mode

    def _get(self, key, default):
        return self._db.get(__name__, key, default)

    def _set(self, key, value):
        self._db.set(__name__, key, value)

    # ---------------------------------------------------------- the work

    async def watcher(self, message: Message):
        if not isinstance(message, Message) or message.out or not message.is_private:
            return
        if not self._get("enabled", False):
            return

        chat = utils.get_chat_id(message)
        if chat in self._get("skip", []):
            return
        if self._get("mode", "every") == "once" and chat in self._replied:
            return

        self._replied.add(chat)
        await message.reply(self._get("text", "I'm away, I'll answer later"))
        self._set("count", self._get("count", 0) + 1)

    # ---------------------------------------------------------- the panel

    def miniapp_page(self):
        s = self.strings
        count = self._get("count", 0)
        return [
            ui.section(
                ui.toggle("enabled", s("p_enabled"), self._get("enabled", False), self._set_enabled),
                ui.input("text", s("p_text"), self._get("text", "I'm away, I'll answer later"),
                         self._set_text, kind="multiline", max_length=1000),
                ui.select("mode", s("p_mode"), self._get("mode", "every"),
                          [("every", s("p_every")), ("once", s("p_once"))], self._set_mode),
                title=s("p_general"),
            ),
            ui.section(
                ui.row(s("p_stats"), count),
                ui.button("reset", s("p_reset"), self._reset, style="danger",
                          confirm=s("p_reset_confirm")) if count else None,
            ),
            ui.section(
                *[
                    ui.item(f"skip:{chat}", chat, action=s("p_remove"),
                            on_action=functools.partial(self._skip_remove, chat))
                    for chat in self._get("skip", [])
                ],
                ui.input("skip_add", s("p_skip_add"), "", self._skip_add,
                         placeholder="123456789", submit=s("p_add")),
                title=s("p_skip"),
            ),
        ]

    def _set_enabled(self, value: bool):
        self._set("enabled", value)

    def _set_text(self, value: str):
        self._set("text", value.strip())
        return self.strings("p_saved")

    def _set_mode(self, value: str):
        self._set("mode", value)
        self._replied.clear()

    def _reset(self):
        self._set("count", 0)

    def _skip_add(self, value: str):
        try:
            chat = int(value.strip())
        except ValueError:
            raise ui.UIError(self.strings("p_bad_chat"))
        self._set("skip", sorted(set(self._get("skip", [])) | {chat}))

    def _skip_remove(self, chat: int):
        self._set("skip", [c for c in self._get("skip", []) if c != chat])
```

More examples are the menus of the built-in modules in `friendly-telegram/modules/` (every one has a menu):

- `corectrl.py`: lists with removal and add fields;
- `geek_security.py`: users, confirmations, permission switches;
- `python.py`: output as monospace text;
- `nocollisions.py`: a long action in the background.

---

## Module site for other people

Only owners see the panel. If a module needs to show a page to someone else, it defines `miniapp_public(path, viewer)`, regular or `async`. The site files are served at `/p/<ClassName>/<path>` to anyone who has the link; they give no access to the panel or its API.

```python
# scope: geektg_min 3.4.0

from .. import loader, utils
from ..miniapp import ui

PAGE = b"""<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script src="/p/SecretMod/app.js"></script>
<p id="text">...</p>"""

SCRIPT = b"""addEventListener("load", async () => {
  const tma = window.Telegram.WebApp.initData;
  const answer = await fetch("/p/SecretMod/text", { headers: { Authorization: "tma " + tma } });
  document.getElementById("text").textContent = answer.ok ? await answer.text() : "No access";
});"""


@loader.tds
class SecretMod(loader.Module):
    """A page for friends"""

    strings = {"name": "Secret"}

    async def client_ready(self, client, db):
        self._friends = {123456789}

    async def miniapp_public(self, path, viewer):
        if path == "page":
            return ui.Content(PAGE, "text/html")
        if path == "app.js":
            return ui.Content(SCRIPT, "text/javascript", max_age=3600)
        if path == "text":
            if viewer not in self._friends:
                return ui.Content(b"", status=403)
            return ui.Content("Hello!".encode())
        return None  # 404

    @loader.owner
    async def secretcmd(self, message):
        """Link to the page for friends"""
        miniapp = getattr(self.allmodules, "miniapp", None)
        link = miniapp and miniapp.start_link(self, "page")
        await utils.answer(message, link or "The panel or the inline bot is off")
```

### Response: `ui.Content(body, type="text/plain", status=200, max_age=0)`

- `body` is the file bytes (a string is encoded as UTF-8), `type` is its MIME type without parameters (`text/html`, not `text/html; charset=utf-8`: for `text/*` the server adds `charset=utf-8` itself), `status` is the response code from 200 to 599.
- `max_age` is how many seconds the browser may keep the file. By default the file isn't cached.
- `path` arrives decoded. For paths with `.`, `..` or empty parts (`a//b`, `dir/`), with `\`, `:` or a null byte, the server answers 404 right away; the module doesn't get them.
- `None` instead of `Content` means a 404 response. If `miniapp_public` fails or returns something wrong (bytes instead of `Content`; a `type` with parameters; a bad `status`), the visitor gets an empty 500 response with the same security headers and no error text, and the traceback goes to the log.
- If the module is loaded in several accounts of the process, the first one that returns something other than `None` answers.

### Who opened it: `viewer`

- `viewer` is the visitor's Telegram ID. Telegram's signature confirms it, so it can't be faked. The page script sends the signature itself, in the `Authorization: tma <initData>` header (see `SCRIPT` above).
- `None` means there is no such header: the page was opened in a regular browser, or the signature is older than an hour or forged.
- **The module checks access**, and on every data file, not only on the page.

### Links

- `miniapp.start_link(self, path)` is a `t.me/<bot>?…` link that doesn't change after a restart, even with the tunnel. If the panel is the bot's main mini app (see "The bot's main mini app"), it is `?startapp=…`: the page opens right over the chat and knows the visitor. Otherwise it is `?start=…`: the link leads to the bot, which answers with an "Open" button. `path` here may contain Latin letters, digits, `_` and `-`, and together with the class name it must be at most 64 characters (`<class>-<path>`), otherwise `ValueError`. Without the inline bot it returns `None`.
- `miniapp.page_url(self, path)` is the direct page address. With your own domain it is permanent (`miniapp.permanent` is `True`); with the tunnel it changes on every restart. It is `None` while the panel has no address.
- `ui.row(label, page="path")` in the module menu opens a site page from the panel.
- `self.allmodules.miniapp` doesn't exist if the panel is off (`--no-miniapp`), so get it with `getattr`.

### Page limits

The site lives on the same address as the panel, so it has a strict Content-Security-Policy:

- scripts and styles only as separate files of your own site; inline ones in HTML (`<script>…</script>`, `style="…"`, `onclick`) don't work; the only third-party script source allowed is `https://telegram.org`;
- images, audio, fonts and `fetch` requests only from your own address (images and audio also from `blob:`, images from `data:`);
- insert other people's texts (names, messages) with `textContent`, not `innerHTML`.

---

## Debugging

- An error from a callback is shown in the panel and written to the log: the "Logs" tab, level "Error".
- If a grey placeholder stays instead of the menu and a red message with the exception type appears, `miniapp_page` itself has failed. The traceback is on the "Logs" tab too.
- Changed the module? Load it again (`.loadmod` / `.dlmod`) and open the page once more. There is no need to restart the panel.
