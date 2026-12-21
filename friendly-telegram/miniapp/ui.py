#    Friendly Telegram (telegram userbot)
#    Copyright (C) 2026 AtikD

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

"""Widgets for module pages in the mini app panel

A module gets its own page in the panel by defining `miniapp_page`, which
returns sections built with these helpers::

    from ..miniapp import ui

    class NotesMod(loader.Module):
        miniapp_icon = "📝"  # optional, shown in the list of module menus

        def miniapp_page(self):
            return [
                ui.section(
                    ui.toggle("enabled", "Enabled", self.enabled, self._set_enabled),
                    ui.input("greeting", "Greeting", self.greeting, self._set_greeting),
                    title="General",
                ),
                ui.section(ui.button("clear", "Delete all notes", self._clear,
                                     style="danger", confirm="Delete all notes?")),
            ]

        async def _set_enabled(self, value: bool):
            self.enabled = value
            return "Saved"  # optional: text of the toast

`miniapp_page` may be sync or async and is called every time the page is shown
or a control is used, so it always reflects the current state. Callbacks may
be sync or async too; raise `ui.UIError("text")` to show an error to the user.

Pages are declarative on purpose: modules don't inject HTML or JS into the
panel, so a module can't break it or the theme, and the panel stays owner-only.

A page for other people (a site of the module) is separate from the panel: the
module defines `miniapp_public(path, viewer)`, see `Content` below.
"""

import asyncio
import inspect
import math
import re
import time
from dataclasses import dataclass


@dataclass
class Content:
    """Answer of `miniapp_public(path, viewer)`, a file of the module's site::

        async def miniapp_public(self, path, viewer):
            if path == "style.css":
                return ui.Content(CSS, "text/css")
            if path in self.notes:
                if viewer not in self.readers:
                    return ui.Content(b"", status=403)
                return ui.Content(self.notes[path], "text/plain")

    It is served at `/p/<class name>/<path>` to anyone who has the url, so
    the module itself decides what to show. `viewer` is the Telegram id of the
    visitor, proved by Telegram's signature, or None in a plain browser. None
    instead of `Content` is "404 Not found". `max_age`: seconds a browser may
    keep the file"""

    body: bytes
    type: str = "text/plain"
    status: int = 200
    max_age: int = 0


class UIError(Exception):
    """Raised by a callback: its text is shown to the user as an error.

    Modules pass a ready (translated) text. Texts of this file are English
    templates with `params`: the server translates them to the panel's
    language (`server.ERRORS`)"""

    def __init__(self, message="", **params):
        if not isinstance(message, str):  # e.g. `UIError(exception)`
            message = "" if message is None else str(message)
        super().__init__(message.format(**params) if params else message)
        self.template = message
        self.params = params


URL_SCHEMES = ("https", "http", "tg")


def _widget(widget_type, **fields):
    return {"type": widget_type, **{k: v for k, v in fields.items() if v is not None}}


def section(*items, title=None, note=None):
    """Group of widgets, like a block in Telegram settings"""
    return {"title": title, "note": note, "items": [i for i in items if i]}


def text(value, hint=False, mono=False):
    """Paragraph of plain text (`hint` makes it secondary, `mono` is for
    code and its output)"""
    return _widget("text", text=_str(value), hint=bool(hint), mono=bool(mono))


def _str(value):
    """Text of a value; None (e.g. an unset DB key) is empty, not "None" """
    return "" if value is None else str(value)


def row(label, value="", url=None, module=None, page=None):
    """Read-only `label: value` row. `url` makes it a link, `module` (class
    name, e.g. "HelpMod") opens that module in the panel, `page` is a path of
    the module's own site (`miniapp_public`), opened in place of the panel. An
    empty or None value is shown as a dash. `url` must be `https:`, `http:`
    or `tg:`: a `javascript:` link would run on the panel"""
    if url is not None and (
        not isinstance(url, str) or ":" not in url or url.split(":", 1)[0].strip().lower() not in URL_SCHEMES
    ):
        raise ValueError(f"Link must start with https:, http: or tg:, not {url!r}")

    return _widget(
        "row",
        label=str(label),
        value=_str(value),
        url=url,
        module=None if module is None else str(module),
        page=None if page is None else str(page),
    )


def item(id, title, subtitle=None, action=None, on_action=None, confirm=None):
    """Entry of a list (a user, an alias...) with an optional action on the
    right, e.g. "Remove". `on_action()` is called without arguments"""
    if (action is None) != (on_action is None):
        raise ValueError("Item needs both `action` and `on_action`, or none of them")

    return _widget(
        "item",
        id=id,
        title=str(title),
        subtitle=None if subtitle is None else str(subtitle),
        action=None if action is None else str(action),
        confirm=confirm,
        _callback=on_action,
    )


def toggle(id, label, value, on_change, doc=None):
    """Switch. `on_change(value: bool)`"""
    return _widget("toggle", id=id, label=str(label), value=bool(value), doc=doc, _callback=on_change)


def input(
    id,
    label,
    value,
    on_save,
    doc=None,
    placeholder=None,
    kind="text",
    max_length=None,
    submit=None,
    confirm=None,
):
    """Text field with a button. `kind`: text, number or multiline.
    `on_save(value)` gets `str`, or `int`/`float` for numbers.
    `submit`: button text instead of "Save" for action fields ("Add", "Run"):
    such a button is active for any non-empty text, not only a changed one.
    `confirm`: ask before calling. The page is rendered again after the
    call, so an "add" field with value "" is emptied by itself"""
    if kind not in ("text", "number", "multiline"):
        raise ValueError(f"Unknown input kind {kind!r}")

    return _widget(
        "input",
        id=id,
        label=str(label),
        value="" if value is None else str(value),
        doc=doc,
        placeholder=placeholder,
        kind=kind,
        max_length=max_length,
        submit=submit,
        confirm=confirm,
        _callback=on_save,
    )


def select(id, label, value, options, on_change, doc=None):
    """Choice of one option. `options` are values or `(value, label)` pairs,
    values are strings. `on_change(value: str)`"""
    normalized = [
        {"value": str(o[0]), "label": str(o[1])} if isinstance(o, (tuple, list)) else {"value": str(o), "label": str(o)}
        for o in options
    ]
    return _widget(
        "select", id=id, label=str(label), value=_str(value), options=normalized, doc=doc, _callback=on_change
    )


# Ready colors of `color`, if the module doesn't name its own
COLORS = ("#ffffff", "#8e8e93", "#000000", "#e5484d", "#f5a623", "#30a46c", "#2481cc", "#8e4ec6")
COLOR_RE = re.compile(r"#[0-9a-f]{6}")


def color(id, label, value, on_change, presets=COLORS, doc=None):
    """Choice of a color: ready ones (`presets`) and the system palette for
    any other. Colors are "#rrggbb", `on_change(value: str)` gets a lowercase
    one"""
    value = str(value).lower()
    presets = [str(preset).lower() for preset in presets]
    for one in (value, *presets):
        if not COLOR_RE.fullmatch(one):
            raise ValueError(f"Color must be #rrggbb, not {one!r}")

    return _widget("color", id=id, label=str(label), value=value, presets=presets, doc=doc, _callback=on_change)


def image(id, load, alt="", version=None, height=200):
    """Picture, e.g. a preview of the settings. `load()` returns PNG, JPEG,
    WEBP or GIF bytes, may be async and is called after the page is shown, so
    a slow picture doesn't hold the page. `version`: any value, the picture is
    loaded again only when it changes (None: every time the page is shown).
    `height`: of the block in pixels, the picture is fitted into it. `load`
    may raise `UIError("text")`, the text is shown instead of the picture"""
    return _widget(
        "image",
        id=id,
        alt=str(alt),
        version=None if version is None else str(version),
        height=int(height),
        _load=load,
    )


def button(id, label, on_click, style="default", confirm=None):
    """Action button. `style`: default, primary or danger.
    `confirm` asks the user before `on_click()` is called"""
    if style not in ("default", "primary", "danger"):
        raise ValueError(f"Unknown button style {style!r}")

    return _widget("button", id=id, label=str(label), style=style, confirm=confirm, _callback=on_click)


# ---------------------------------------------------------------- page helpers

_names = {}
# Failed lookups: id -> time. Retried after `_MISS_TTL`, not on every render,
# because pages are rendered again on every request
_misses = {}
_MISS_TTL = 10 * 60


async def name_of(client, entity_id):
    """Display name of a user or chat for lists on pages, cached. Falls back
    to the id: an entity may be unknown to the session"""
    import telethon

    entity_id = int(entity_id)
    if entity_id in _names:
        return _names[entity_id]

    failed = _misses.get(entity_id)
    if failed is not None and time.monotonic() - failed < _MISS_TTL:
        return str(entity_id)

    try:
        entity = await client.get_entity(entity_id)
    except Exception:
        _misses[entity_id] = time.monotonic()
        return str(entity_id)

    _misses.pop(entity_id, None)
    _names[entity_id] = telethon.utils.get_display_name(entity) or str(entity_id)
    return _names[entity_id]


async def names_of(client, entity_ids):
    """Names of many users or chats (see `name_of`), looked up concurrently.
    Returns a list in the order of `entity_ids`::

        for user, name in zip(users, await ui.names_of(self._client, users)):
            ...
    """
    entity_ids = [int(i) for i in entity_ids]
    unique = list(dict.fromkeys(entity_ids))
    names = dict(zip(unique, await asyncio.gather(*(name_of(client, i) for i in unique))))
    return [names[i] for i in entity_ids]


async def resolve_user(
    client,
    value,
    empty=None,
    not_found=None,
    not_user=None,
):
    """User from "@username", "username" or an id typed into a field.
    Raises `UIError` for anything else. Texts can be passed translated
    (`{}` is the typed value); the default ones follow the panel's language"""
    import telethon

    value = str(value).strip()
    if not value:
        raise UIError(empty) if empty else UIError("Enter a user id or @username")

    try:
        entity = await client.get_entity(int(value) if value.lstrip("-").isdigit() else value)
    except Exception:
        raise UIError(not_found.format(value)) if not_found else UIError("Can't find {value}", value=value)

    if not isinstance(entity, telethon.tl.types.User):
        raise UIError(not_user.format(value)) if not_user else UIError("{value} is not a user", value=value)

    _misses.pop(entity.id, None)
    _names[entity.id] = telethon.utils.get_display_name(entity) or str(entity.id)
    return entity


# ---------------------------------------------------------------- used by the server

INTERACTIVE = {"toggle", "input", "select", "color", "button", "item"}
# Pictures the panel shows, by their first bytes. No SVG: it's a document
IMAGE_TYPES = (
    (re.compile(rb"\x89PNG\r\n\x1a\n"), "image/png"),
    (re.compile(rb"\xff\xd8\xff"), "image/jpeg"),
    (re.compile(rb"RIFF.{4}WEBP", re.DOTALL), "image/webp"),
    (re.compile(rb"GIF8[79]a"), "image/gif"),
)


async def render(module):
    """Call `miniapp_page` of `module` and normalize the result to sections"""
    page = module.miniapp_page()
    if inspect.isawaitable(page):
        page = await page

    if isinstance(page, dict) and "items" in page:
        page = [page]  # single section

    sections = []
    loose = []  # widgets outside of sections are grouped together
    for item in page or []:
        if not item:
            continue  # `section(...) if condition else None`, like items in a section
        if isinstance(item, dict) and "items" in item:
            if loose:
                sections.append(section(*loose))
                loose = []
            sections.append(item)
        elif isinstance(item, dict) and "type" in item:
            loose.append(item)
        else:
            raise TypeError(f"Bad item on the page of {type(module).__name__}: {item!r}")

    if loose:
        sections.append(section(*loose))

    return sections


def public(sections):
    """Sections without callbacks, ready for JSON"""
    return [
        {
            "title": s.get("title"),
            "note": s.get("note"),
            "items": [{k: v for k, v in i.items() if not k.startswith("_")} for i in s["items"]],
        }
        for s in sections
    ]


def find(sections, widget_id):
    for s in sections:
        for widget in s["items"]:
            # A static item (without action) can't be triggered
            if widget.get("id") == widget_id and widget["type"] in INTERACTIVE and widget.get("_callback"):
                return widget

    return None


async def load_image(sections, widget_id):
    """`(bytes, type)` of the `image` widget with this id, None if there is
    no such widget"""
    widgets = (w for s in sections for w in s["items"] if w["type"] == "image")
    widget = next((w for w in widgets if str(w["id"]) == widget_id), None)
    if widget is None:
        return None

    data = widget["_load"]()
    if inspect.isawaitable(data):
        data = await data

    data = bytes(data or b"")
    for start, mime in IMAGE_TYPES:
        if start.match(data):
            return data, mime

    raise UIError("There is no picture")


def coerce(widget, value):
    """Check `value` sent by the panel and convert it to the widget's type"""
    kind = widget["type"]
    if kind in ("button", "item"):
        return None

    if kind == "toggle":
        if not isinstance(value, bool):
            raise UIError("Value must be true or false")
        return value

    if not isinstance(value, str):
        raise UIError("Value must be a string")

    if kind == "select":
        if value not in {o["value"] for o in widget["options"]}:
            raise UIError("Unknown option")
        return value

    if kind == "color":
        value = value.lower()
        if not COLOR_RE.fullmatch(value):
            raise UIError("Color must be #rrggbb")
        return value

    if widget.get("max_length") and len(value) > widget["max_length"]:
        raise UIError("Too long: at most {limit} characters", limit=widget["max_length"])

    if widget.get("kind") == "number":
        text = value.strip()
        # A whole number is parsed as int: through float, big ones (an int64
        # limit, an id) would silently lose their last digits
        try:
            return int(text)
        except ValueError:
            pass
        try:
            number = float(text)
        except ValueError:
            raise UIError("Enter a number")
        if not math.isfinite(number):
            raise UIError("Enter a number")
        return int(number) if number.is_integer() and "." not in text else number

    return value


async def call(widget, value):
    """Run the widget's callback, returns its result (toast text or None)"""
    callback = widget["_callback"]
    result = callback() if widget["type"] in ("button", "item") else callback(value)
    if inspect.isawaitable(result):
        result = await result

    return result if isinstance(result, str) else None
