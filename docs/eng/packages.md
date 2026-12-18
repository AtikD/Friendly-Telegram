# Modules of several files

A module can be a folder with several files instead of one file. A folder becomes a module if it has an `__init__.py`. For Python this is a package, so below such modules are called **packages**. Usual single-file modules work as before.

Use a package when the module has grown and it's hard to find things in one file, when you want to keep the logic apart from the Telegram code and the texts apart from the code, or when the module needs its own data files. If the module fits in one clear file, keep the file.

Packages can be loaded starting with GeekTG 3.3.0. Older versions answer an archive with "Invalid Unicode formatting in module", and `# scope: geektg_min` won't stop them: they never get to reading `__init__.py`. If the module must also work on old versions, ship it as one file.

## Layout

```
weather/
├── __init__.py      # module class, scopes, # requires:, # meta developer:
├── api.py           # requests to the weather service
├── texts.py         # texts
└── data/
    └── cities.json  # module data
```

The folder name doesn't matter: the module is named by `strings["name"]`, and commands come from the class methods.

## Example

`weather/__init__.py`:

```python
# meta developer: @username
# requires: aiohttp

from telethon.tl.types import Message

from ... import loader, utils
from . import api
from .texts import STRINGS, STRINGS_RU


@loader.tds
class WeatherMod(loader.Module):
    """Weather in a city"""

    strings = STRINGS
    strings_ru = STRINGS_RU

    async def weathercmd(self, message: Message) -> None:
        """[city] - weather in the city"""
        city = utils.get_args_raw(message) or api.default_city()
        await utils.answer(message, self.strings("weather", message).format(city, await api.temperature(city)))
```

`weather/api.py`:

```python
import json
import os
import urllib.parse

import aiohttp

# Data files lie next to the code
DATA = os.path.join(os.path.dirname(__file__), "data")


def default_city() -> str:
    with open(os.path.join(DATA, "cities.json"), encoding="utf-8") as f:
        return json.load(f)["default"]


async def temperature(city: str) -> str:
    url = "https://wttr.in/" + urllib.parse.quote(city)
    async with aiohttp.ClientSession() as session:
        async with session.get(url, params={"format": "%t"}) as r:
            return await r.text()
```

`weather/texts.py`:

```python
STRINGS = {"name": "Weather", "weather": "<b>{}</b>: {}"}
STRINGS_RU = {
    "_cls_doc": "Погода в городе",
    "_cmd_doc_weather": "[город] - погода в городе",
}
```

`weather/data/cities.json`:

```json
{"default": "Moscow"}
```

## Imports: three dots

This is the main difference from a single-file module.

| What to import | Single-file module | Package |
|---|---|---|
| the userbot (`loader`, `utils`) | `from .. import loader, utils` | `from ... import loader, utils` |
| panel widgets | `from ..miniapp import ui` | `from ...miniapp import ui` |
| inline | `from ..inline import GeekInlineQuery` | `from ...inline import GeekInlineQuery` |
| your own file | — | `from . import api`, `from .texts import STRINGS` |
| your own file from a subfolder | — | `from .sub.deep import VALUE` (`sub/` needs an `__init__.py` too) |

A single-file module is loaded as `friendly-telegram.modules.<name>`, and two dots lead to `friendly-telegram`. A package is loaded under the same name, but its files are one level deeper (`friendly-telegram.modules.<name>.api`), so the userbot is three dots away.

Import your own files only relatively: `from . import api`. The line `import api` doesn't look for your file, it looks for a package with that name in the environment.

## Rules

- **The module class** (subclasses `loader.Module`, the name ends in `Mod`) must be visible in `__init__.py`: defined there or imported, for example `from .main import WeatherMod`. Wherever the class lives, the whole package is the module: unloading and reloading work on all of it.
- **Scopes, `# requires:` and `# meta developer:`** are read only from `__init__.py`. In other files they do nothing.
- **Open data files** relative to the code file: `os.path.join(os.path.dirname(__file__), "data", ...)`. The working directory of the process is not the module folder.
- **Don't write to the module folder.** The archive is unpacked into a temporary folder, which is deleted on the next start. Keep state in the database (`self._db`).
- **The owner of DB keys.** `__name__` and `self.__module__` depend on how the module was loaded: after `.loadmod` it is a random name (`friendly-telegram.modules.__extmod_<uuid>`), new on every load, and in a package each file has its own `__name__`. So use a fixed string, for example `self._db.get("WeatherMod", "city")`.

## How to load

### Core module

Put the folder into `friendly-telegram/modules/`. It is loaded on start together with the other core modules. Folders whose name starts with `_` or `.` are skipped. Core modules are loaded without checking scopes and without installing `# requires:`.

### Archive with `.loadmod`

Send a `.zip` with the caption `.loadmod`, or reply `.loadmod` to a message with the archive. An archive on the server's disk is loaded like this: `.loadmod /path/to/weather.zip`. The userbot recognizes an archive by its content, not by the extension.

The archive holds **one package**. Both layouts work:

```
weather.zip                    weather.zip
├── __init__.py                └── weather/
├── api.py                         ├── __init__.py
└── ...                            └── ...
```

The second layout is a zipped folder; GitHub's "Download ZIP" looks the same. If `__init__.py` is not at the top of the archive, all files must be in one folder with `__init__.py`. Any other file or folder next to it (for example, `README.md`) makes the archive invalid.

How to build the archive:

```bash
cd ~/projects && zip -r weather.zip weather -x '*/__pycache__/*'
# without the zip tool; __pycache__ gets into the archive, but is skipped on load:
cd ~/projects && python3 -m zipfile -c weather.zip weather
```

After a userbot restart, a module from `.loadmod` is not loaded again by itself unless `use_fs_for_modules` is on (see below).

### Folder on disk with `.loadmod`

```
.loadmod /home/user/projects/weather
```

The package is loaded right from this folder, without copying. Edit the files, run `.loadmod` again, and the new version is loaded, no restart needed. This is handy for developing a module. Python writes its `__pycache__` cache into the same folder.

The path is not saved anywhere, so after a restart run `.loadmod` again. `use_fs_for_modules` doesn't apply to this kind of loading.

### `.dlmod`

- `.dlmod https://example.com/weather.zip` — a link to an archive. The archive is recognized by its content, the `.zip` suffix in the link is optional.
- `.dlmod weather` — a module from the `MODULES_REPO` repository (a setting of the Loader module). If there is no `weather.py` there, the loader takes `weather.zip`.

Modules from `.dlmod` are remembered in the database and downloaded again on every start.

### `use_fs_for_modules`

If `config.json` in the repo root has `"use_fs_for_modules": true`, an archive sent to a chat with `.loadmod` is copied to `friendly-telegram/loaded_modules/<ClassName>/` (without `__pycache__`). On start the userbot loads modules from this folder without checking scopes and without installing `# requires:`; in `.help` they stay in the list of installed modules. Another `.loadmod` replaces the saved copy, `.unloadmod` deletes it.

Archives and folders loaded by a path on disk, and modules from `.dlmod`, are not copied.

### Unloading

`.unloadmod Weather` unloads the whole package. The name from `strings["name"]` or the class name both work.

## Archive limits

- at most 1000 files;
- at most 50 MB unpacked (by the sizes in the archive headers);
- paths with `..`, `.`, empty parts (`a//b`), absolute paths and paths with a drive (`C:`) are rejected, so nothing from the archive gets outside the module folder;
- files inside `__pycache__` are skipped and don't count toward the limits.

## What happens on load

1. The archive is unpacked into `friendly-telegram/loaded_modules/.packages/<pid>/<random name>/`. Each process has its own folder. On start the process deletes its own folder and the folders of processes that have ended, so unpacked archives don't pile up. If loading fails, the folder is deleted at once; on `.unloadmod` and on replacement by a new version, after `on_unload`.
2. Scopes are read from `__init__.py`. If something is missing (the inline bot, `ffmpeg`, the GeekTG version), the module is not loaded.
3. The package is imported. Files of the previous version of this module are dropped from memory, so `from . import api` after a reload takes the new `api.py`. If the import of the new version fails, the files of the previous one are restored, and it keeps working.
4. If the import raises `ImportError` and `__init__.py` has `# requires:`, the packages from that line are installed with `uv pip install`, and loading is retried once. If the import still fails after the install, the userbot asks for a restart.
5. If the userbot already has a module with the same class name, the old one is unloaded: its commands, watchers and inline forms are removed at once, and `client_ready` of the new one starts after `on_unload` of the old one. If the new one fails later, the module stays unloaded.
6. Then everything goes as for a single-file module: `config_complete`, `client_ready`, registering commands and watchers.

## If it doesn't work

Archive errors always come in English, other replies are in the userbot language.

| What you see | Cause |
|---|---|
| "Loading failed. See logs for details", the log has `cannot import name 'utils' from 'friendly-telegram.modules'` and a hint about three dots | two dots instead of three: `from ... import loader, utils` |
| "Requirements installed, but a restart is required", though all packages are installed | the `ImportError` is not about dependencies, often it's the same two dots; check the log |
| `No __init__.py in the archive: a module archive holds one package` | the archive has no `__init__.py`, or there are other files next to the package folder |
| `Unsafe path in the archive: ...` | the archive has paths with `..` or absolute paths; rebuild it with `zip -r` |
| `Too many files in the archive (over 1000)`, `The archive unpacks to over 50 MB` | the archive is over the limits |
| `Broken zip archive` | the archive is damaged |
| "This folder is not a module: it has no __init__.py" | `.loadmod` points to a folder without `__init__.py` |
| "File not found" | `.loadmod` points to a path that doesn't exist |
| `ModuleNotFoundError: No module named 'api'` | your own file is imported absolutely, use `from . import api` |
| `FileNotFoundError` on a data file | the path is counted from the working directory, count it from `__file__` |
| after `.loadmod` of a folder the old version is still there | the file was edited in the same second as the previous load and its size didn't change, so Python used the old `.pyc`. Run `.loadmod` again |
