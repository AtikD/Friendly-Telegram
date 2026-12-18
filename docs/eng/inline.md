# Inline: forms, galleries, buttons

The userbot runs a personal bot (aiogram 3) and uses it to send messages with buttons. A module gets all of this through the `self.inline` attribute (an `inline.InlineManager`). It appears before `client_ready`, so it does not exist yet in `__init__`.

General module rules are in [mods.md](mods.md).

## When there is no bot

The bot may be missing: the userbot was started with `--no-inline`, or the bot could not be created through BotFather. Then `self.inline.init_complete` is `False`, and `self.inline.bot` and `self.inline.bot_username` are `None`.

- A module that cannot work without inline is marked with the comment `# scope: inline`. Without a bot, `.loadmod` and `.dlmod` will not load it.
- Without a bot, `form` and `gallery` send nothing: they log an error and return `False`.
- A module that can work without buttons checks `self.inline.init_complete` and replies with plain text:

```python
if self.inline.init_complete:
    await self.inline.form(text="Choose a level", message=message, reply_markup=markup)
else:
    await utils.answer(message, "Pass the level as an argument")
```

## Form

```python
async def form(
    self,
    text: str,
    message: Union[Message, int],
    reply_markup: List[List[dict]] = None,
    force_me: bool = True,
    always_allow: List[int] = None,
    ttl: Union[int, bool] = False,
    photo: str = None,
) -> Union[str, bool]
```

- `text` — the message text in HTML. Premium emoji are written with the tag `<tg-emoji emoji-id="…">😀</tg-emoji>` (or `utils.emoji(id, "😀")`); the `<emoji document_id=…>` tag from Hikka modules is accepted too. The form is sent by the bot, so a plain emoji may be shown instead of the premium one.
- `message` — where to send. If it is a `Message`, the form goes to the same chat (as a reply to the same message the command replied to), and the command itself is deleted if it is your own message (the userbot does not touch a sudo user's command). If it is an `int`, it is a chat id.
- `reply_markup` — buttons: a list of rows, each row is a list of button dicts. You can pass a single button (`dict`) or a flat list of buttons: then each button gets its own row.
- `force_me` — with `True` (the default) only the owners and `always_allow` can press the buttons. With `False`, anyone can.
- `always_allow` — ids of users who may press the buttons in addition to the owners.
- `ttl` — how many seconds the form lives, from 10 to 86400. A value outside these limits, or `False`, means one day.
- `photo` — a link to a picture. Then the form is sent as a photo, and `text` becomes its caption.

Returns the form id (a string) or `False`. Exceptions are not raised: the error goes to the log, and if the form could not be sent, an inline bot error message is sent to the chat.

Forms are kept in memory. When `ttl` expires, the userbot restarts or the module is unloaded, `callback` and `input` buttons stop working (the bot answers a press with "This button is outdated"). `url` and `data` buttons keep working.

```python
async def pollcmd(self, message):
    """Poll with two options"""
    await self.inline.form(
        text="Which is better?",
        message=message,
        reply_markup=[
            [
                {"text": "Tea", "callback": self._vote, "args": ("tea",)},
                {"text": "Coffee", "callback": self._vote, "args": ("coffee",)},
            ],
            [{"text": "Close", "callback": self._close}],
        ],
        force_me=False,  # anyone can vote
        ttl=10 * 60,
    )
```

## Buttons

Every button has `text` and one of the keys `url`, `callback`, `input` or `data`. A button without them does not get into the form: `form` returns `False`.

### Link

```python
{"text": "Repository", "url": "https://github.com/AtikD/Friendly-Telegram"}
```

### Handler function

```python
{
    "text": "Delete",
    "callback": self._delete,
    "args": (chat_id,),          # optional
    "kwargs": {"silent": True},  # optional
}
```

A press calls `await self._delete(call, chat_id, silent=True)`. The userbot generates the button's `callback_data` string itself. The handler can be a module method or a plain function. Do not name it `...cmd`: such methods become commands.

### Value input

```python
{
    "text": "Change name",
    "input": "Enter a new name",  # title of the suggestion
    "handler": self._set_name,
    "args": (user_id,),            # optional
}
```

The button puts `@bot <id>` into the input field. The user types the value and picks the suggestion, then `await self._set_name(call, value, user_id)` is called, where `value` is the entered text (a string, may be empty). The userbot deletes the service message "Transferring value to userbot..." itself.

Only the owners and `always_allow` can enter a value, regardless of `force_me`. Here `call` wraps a `ChosenInlineResult`, not a button press: it has no `call.answer`. `call.edit` changes the form itself, as with a normal button.

### Custom data string

```python
{"text": "Unban", "data": f"unban/{chat_id}/{user_id}"}
```

A press of this button goes to `*_callback_handler` handlers (see below). The button does not depend on the form, so it works after a restart too. Telegram limits the string to 64 bytes.

## The `call` object

The handler of a `callback` or `input` button gets an `inline.InlineCall`. It is a wrapper: all fields and methods of the original aiogram object (`call.data`, `call.from_user`, `call.inline_message_id`, `call.answer(...)`) are available as usual. In addition:

- `await call.edit(text, reply_markup=None, force_me=None, always_allow=None, disable_web_page_preview=True)` — replace the form's text and buttons. Without `reply_markup` the buttons disappear. `force_me` and `always_allow` change only if passed. For a form with `photo` the caption changes and the photo stays.
- `await call.delete()` — delete the form message and forget the form. Returns `True` or `False`.
- `await call.unload()` — forget the form without touching the message: `callback` and `input` buttons stop working.
- `call.form` — the form dict: `id`, `text`, `buttons`, `ttl` (unload time, unix time), `force_me`, `always_allow`, `chat`, `message_id`, `photo`.

```python
async def _vote(self, call, choice: str) -> None:
    self._votes[choice] = self._votes.get(choice, 0) + 1
    await call.answer("Vote accepted")
    await call.edit(
        f"Tea: {self._votes.get('tea', 0)}\nCoffee: {self._votes.get('coffee', 0)}",
        reply_markup=call.form["buttons"],
    )

async def _close(self, call) -> None:
    await call.delete()
```

If the handler did not call `call.answer`, the userbot does not answer for it, and the clock on the button spins until the Telegram client resets it. If the handler fails, the user sees "Error occurred while processing request", and the traceback goes to the log.

aiogram 3 objects are immutable, so `call.edit`, `call.delete` and the rest live on the wrapper, not on `CallbackQuery`.

## `*_callback_handler` handlers

A module method whose name ends in `_callback_handler` gets every press of the bot's inline buttons: both `data` buttons and form buttons. The argument is a plain `aiogram.types.CallbackQuery` without `edit`/`delete`. So the handler first checks `call.data` and returns silently if the press is not its own:

```python
async def unban_callback_handler(self, call: CallbackQuery) -> None:
    """
    Unban button
    @allow: all
    """
    parts = call.data.split("/")
    if parts[0] != "unban" or len(parts) != 3:
        return

    await self._client.edit_permissions(int(parts[1]), int(parts[2]), view_messages=True)
    await call.answer("Unbanned")
    await self.inline.bot.edit_message_text(
        text="User unbanned",
        inline_message_id=call.inline_message_id,
    )
```

aiogram 3 methods accept only keyword arguments. If no handler answered the press, the userbot answers it itself.

## Permissions: `@allow` and `@restrict`

`*_callback_handler`, `*_inline_handler` and `*_bot_command` are available only to the owners by default: the account itself and the `owner` group from `.security`. Lines in the docstring open access to others:

- `@allow: <rule>` — allow;
- `@restrict: <rule>` — deny. A deny wins over an allow.

A rule is the groups `all`, `sudo`, `support` and user ids, with any separator. Ids are matched exactly: `@allow: 659800858` does not let in user `6598`. Owners cannot be restricted.

```python
async def vote_callback_handler(self, call: CallbackQuery) -> None:
    """
    Poll votes
    @allow: all
    @restrict: 111111, 222222
    """
```

Here everyone can press except `111111` and `222222`. Lines with `@` are not shown in the list of inline commands.

Form buttons (`callback`, `input`) do not read docstrings: `force_me` and `always_allow` apply to them.

## Gallery

```python
async def gallery(
    self,
    caption: Union[str, FunctionType],
    message: Union[Message, int],
    next_handler: FunctionType,
    force_me: bool = False,
    always_allow: bool = False,
    ttl: int = False,
) -> Union[bool, str]
```

A gallery is a photo with a "Next ➡️" button that replaces it with the next one.

- `caption` — the caption (HTML, premium emoji as in a form's `text`): a string or a plain (not `async`) function with no arguments. The function is called for each photo.
- `next_handler` — an `async` function with no arguments that returns a link to the next photo. The first call happens when the gallery is created, and it must return a string. After that the function may return `False`; then the user sees "No photos left".
- `force_me` — `False` by default: anyone can scroll.
- `message`, `always_allow`, `ttl` — as in a form.

Returns the gallery id or `False`.

```python
import itertools

PHOTOS = [
    "https://example.com/1.jpg",
    "https://example.com/2.jpg",
]


async def catscmd(self, message):
    """Cat gallery"""
    photos = itertools.cycle(PHOTOS)

    async def next_photo() -> str:
        return next(photos)

    await self.inline.gallery(caption="Cat", message=message, next_handler=next_photo)
```

If the links come from the network, make the request asynchronously (for example, with `aiohttp`). A blocking call in `next_handler` freezes the whole userbot.

## Inline commands (`@bot ...`)

The method `<name>_inline_handler` handles `@bot <name> ...` queries. The name is matched against the first word of the query, case-insensitively. The argument is an `inline.GeekInlineQuery`:

- `query.args` — the text after the command name (`""` if there is none);
- `query.inline_query` — the original `aiogram.types.InlineQuery`; its fields and methods (`query.answer`, `query.from_user`) are also available on the wrapper itself.

You answer as in aiogram 3: `await query.answer([...])`. Each result needs a unique `id`; `rand` is there for that:

```python
from aiogram.types import InlineQueryResultArticle, InputTextMessageContent

from ..inline import GeekInlineQuery, rand


async def echo_inline_handler(self, query: GeekInlineQuery) -> None:
    """
    Repeat the text
    @allow: all
    """
    text = query.args or "empty"
    await query.answer(
        [
            InlineQueryResultArticle(
                id=rand(20),
                title="Repeat",
                description=text,
                input_message_content=InputTextMessageContent(
                    message_text=utils.escape_html(text),
                    parse_mode="HTML",
                ),
            )
        ],
        cache_time=0,
    )
```

The docstring (without the `@` lines) is the command description. An empty `@bot` query shows the list of inline commands available to this user. The module's `.help` shows them too.

You can build buttons for your own result from the same dicts with `self.inline._generate_markup(rows)` (this is what `geek_info.py` does). Only `url` and `data` buttons work: `callback` and `input` buttons lead nowhere without a form.

## Bot commands (`/command`)

A method `<name>_bot_command(self, message)` is the bot command `/<name>` in the bot's private chat (`aiogram.types.Message`; the name is `a-z`, `0-9` and `_`, up to 32 characters). Access is set like for inline handlers: owners only by default, others through `@allow:`/`@restrict:`. Others get no answer to a command they may not run.

The first docstring line (without the `@` lines) is the description in the bot's command menu. A translation goes into `_bot_doc_<name>` of `strings_ru` and the other `strings_<lang>`.

```python
async def stats_bot_command(self, message: Message) -> None:
    """
    Chat statistics
    @allow: sudo, support
    """
    await message.answer("…")
```

Every user sees in the menu only the commands they may run: the userbot sets the lists with `setMyCommands` for everyone and separately for the owners, `sudo`, `support` and the ids named in `@allow:`/`@restrict:`. Changes of modules, groups and the language reach the menu within half a minute. Telegram accepts a personal list only after the user has started the bot, so until then they see the list for everyone. This is how `geek_info.py` answers `/start`.

## Messages to the bot

The method `aiogram_watcher(self, message)` gets every private message sent to the bot (`aiogram.types.Message`), commands included. Filter out messages that arrived before the bot started by comparing `message.date.timestamp()` with `self.inline.started_at`.

The bot itself is `self.inline.bot` (`aiogram.Bot`). You can use it to write as the bot, for example to the owner in private:

```python
me = await self._client.get_me()
await self.inline.bot.send_message(chat_id=me.id, text="Done")
```

The user must start the bot at least once, otherwise Telegram does not let the bot write to them.
