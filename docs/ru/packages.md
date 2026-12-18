# Модули из нескольких файлов

Модуль можно написать не одним файлом, а папкой с несколькими файлами. Папка становится модулем, если в ней есть `__init__.py`. Для Python это пакет, поэтому дальше такие модули называются **пакетами**. Обычные модули-файлы работают как раньше.

Пакет нужен, когда модуль разросся и в одном файле трудно найти нужное место, когда логику хочется отделить от работы с Telegram и тексты от кода, или когда модулю нужны свои файлы данных. Если модуль помещается в один понятный файл, оставьте файл.

Пакеты загружаются начиная с GeekTG 3.3.0. Более старые версии на архив отвечают «Invalid Unicode formatting in module», и `# scope: geektg_min` их не остановит: до чтения `__init__.py` дело не доходит. Если модуль должен работать и на старых версиях, распространяйте его одним файлом.

## Структура

```
weather/
├── __init__.py      # класс модуля, скопы, # requires:, # meta developer:
├── api.py           # запросы к сервису погоды
├── texts.py         # тексты
└── data/
    └── cities.json  # данные модуля
```

Имя папки ни на что не влияет: модуль называется по `strings["name"]`, команды берутся из методов класса.

## Пример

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

## Импорты: три точки

Это главное отличие от модуля-файла.

| Что импортировать | Модуль-файл | Пакет |
|---|---|---|
| юзербот (`loader`, `utils`) | `from .. import loader, utils` | `from ... import loader, utils` |
| виджеты панели | `from ..miniapp import ui` | `from ...miniapp import ui` |
| инлайн | `from ..inline import GeekInlineQuery` | `from ...inline import GeekInlineQuery` |
| свой файл | — | `from . import api`, `from .texts import STRINGS` |
| свой файл из подпапки | — | `from .sub.deep import VALUE` (в `sub/` тоже нужен `__init__.py`) |

Модуль-файл загружается как `friendly-telegram.modules.<имя>`, и две точки ведут к `friendly-telegram`. Пакет загружается под тем же именем, но его файлы лежат на уровень глубже (`friendly-telegram.modules.<имя>.api`), поэтому до юзербота три точки.

Свои файлы импортируйте только относительно: `from . import api`. Строка `import api` ищет не ваш файл, а пакет с таким именем в окружении.

## Правила

- **Класс модуля** (наследует `loader.Module`, имя оканчивается на `Mod`) должен быть виден в `__init__.py`: объявлен там или импортирован, например `from .main import WeatherMod`. Где бы ни лежал класс, модулем считается весь пакет: выгрузка и повторная загрузка работают с ним целиком.
- **Скопы, `# requires:` и `# meta developer:`** читаются только из `__init__.py`. В остальных файлах они ничего не делают.
- **Файлы данных** открывайте относительно файла с кодом: `os.path.join(os.path.dirname(__file__), "data", ...)`. Рабочая папка процесса не совпадает с папкой модуля.
- **Не пишите в папку модуля.** Архив распаковывается во временную папку, которая удаляется при следующем запуске. Состояние храните в базе (`self._db`).
- **Владелец ключей в базе.** `__name__` и `self.__module__` зависят от способа загрузки: после `.loadmod` это случайное имя (`friendly-telegram.modules.__extmod_<uuid>`), новое при каждой загрузке, а в пакете у каждого файла `__name__` свой. Поэтому берите постоянную строку, например `self._db.get("WeatherMod", "city")`.

## Как загрузить

### Встроенный модуль

Положите папку в `friendly-telegram/modules/`. Она загрузится при запуске вместе с остальными встроенными модулями. Папки, имя которых начинается с `_` или `.`, пропускаются. Встроенные модули загружаются без проверки скопов и без установки `# requires:`.

### Архив через `.loadmod`

Отправьте `.zip` с подписью `.loadmod` или ответьте `.loadmod` на сообщение с архивом. Архив на диске сервера загружается так: `.loadmod /path/to/weather.zip`. Юзербот узнает архив по содержимому, а не по расширению.

В архиве лежит **один пакет**. Подходят оба варианта:

```
weather.zip                    weather.zip
├── __init__.py                └── weather/
├── api.py                         ├── __init__.py
└── ...                            └── ...
```

Второй вариант — это запакованная папка, так же устроен «Download ZIP» на GitHub. Если `__init__.py` нет наверху архива, все файлы должны лежать в одной папке с `__init__.py`. Любой другой файл или папка рядом с ней (например, `README.md`) делает архив негодным.

Как собрать архив:

```bash
cd ~/projects && zip -r weather.zip weather -x '*/__pycache__/*'
# без утилиты zip; __pycache__ попадет в архив, но при загрузке пропускается:
cd ~/projects && python3 -m zipfile -c weather.zip weather
```

После перезапуска юзербота модуль из `.loadmod` сам не загрузится, если не включен `use_fs_for_modules` (см. ниже).

### Папка на диске через `.loadmod`

```
.loadmod /home/user/projects/weather
```

Пакет загружается прямо из этой папки, без копирования. Поправили файлы, снова `.loadmod` — загрузилась новая версия, перезапуск не нужен. Так удобно разрабатывать модуль. Python пишет кэш `__pycache__` в эту же папку.

Путь нигде не сохраняется, так что после перезапуска выполните `.loadmod` снова. `use_fs_for_modules` на такую загрузку не действует.

### `.dlmod`

- `.dlmod https://example.com/weather.zip` — ссылка на архив. Архив узнается по содержимому, суффикс `.zip` в ссылке не обязателен.
- `.dlmod weather` — модуль из репозитория `MODULES_REPO` (настройка модуля Loader). Если там нет `weather.py`, загрузчик берет `weather.zip`.

Модули из `.dlmod` запоминаются в базе и скачиваются заново при каждом запуске.

### `use_fs_for_modules`

Если в `config.json` в корне репозитория стоит `"use_fs_for_modules": true`, архив, присланный в чат с `.loadmod`, копируется в `friendly-telegram/loaded_modules/<ИмяКласса>/` (без `__pycache__`). При запуске юзербот загружает модули из этой папки без проверки скопов и без установки `# requires:`; в `.help` они остаются в списке установленных. Повторный `.loadmod` заменяет сохраненную копию, `.unloadmod` ее удаляет.

Архивы и папки, загруженные по пути на диске, и модули из `.dlmod` не копируются.

### Выгрузка

`.unloadmod Weather` выгружает пакет целиком. Подойдет имя из `strings["name"]` или имя класса.

## Ограничения архива

- не больше 1000 файлов;
- не больше 50 МБ в распакованном виде (по размерам из заголовков архива);
- пути с `..`, `.`, пустыми частями (`a//b`), абсолютные пути и пути с диском (`C:`) отклоняются, поэтому из архива ничего не попадет за пределы папки модуля;
- файлы внутри `__pycache__` пропускаются и в лимиты не входят.

## Что происходит при загрузке

1. Архив распаковывается в `friendly-telegram/loaded_modules/.packages/<pid>/<случайное имя>/`. У каждого процесса своя папка. При запуске удаляется своя папка и папки завершившихся процессов, так что распакованные архивы не копятся. Если загрузка не удалась, папка удаляется сразу, а при `.unloadmod` и при замене новой версией — после `on_unload`.
2. Из `__init__.py` читаются скопы. Если чего-то не хватает (инлайн-бота, `ffmpeg`, версии GeekTG), модуль не загружается.
3. Пакет импортируется. Файлы прошлой версии этого модуля сбрасываются из памяти, поэтому `from . import api` после повторной загрузки берет новый `api.py`. Если импорт новой версии упал, файлы прошлой возвращаются, и она продолжает работать.
4. Если при импорте возник `ImportError` и в `__init__.py` есть `# requires:`, пакеты из этой строки ставятся через `uv pip install`, и загрузка повторяется один раз. Если и после установки импорт не удался, юзербот просит перезапуск.
5. Если в юзерботе уже есть модуль с тем же именем класса, старый выгружается: его команды, вотчеры и инлайн-формы убираются сразу, а `client_ready` нового начинается после `on_unload` старого. Если новый дальше упадет, модуль останется выгруженным.
6. Дальше все как у модуля-файла: `config_complete`, `client_ready`, регистрация команд и вотчеров.

## Если не работает

Ошибки архива приходят на английском, остальные ответы — на языке юзербота.

| Что видно | Причина |
|---|---|
| «Не удалось загрузить модуль», в логе `cannot import name 'utils' from 'friendly-telegram.modules'` и подсказка про три точки | две точки вместо трех: `from ... import loader, utils` |
| «Зависимости установлены, нужен перезапуск», хотя все пакеты стоят | `ImportError` не из-за зависимостей, часто это те же две точки; смотрите лог |
| `No __init__.py in the archive: a module archive holds one package` | в архиве нет `__init__.py`, или рядом с папкой пакета лежат другие файлы |
| `Unsafe path in the archive: ...` | в архиве пути с `..` или абсолютные пути; пересоберите его через `zip -r` |
| `Too many files in the archive (over 1000)`, `The archive unpacks to over 50 MB` | архив больше лимитов |
| `Broken zip archive` | архив поврежден |
| «Эта папка не модуль: в ней нет __init__.py» | `.loadmod` указан на папку без `__init__.py` |
| «Файл не найден» | `.loadmod` указан на путь, которого нет |
| `ModuleNotFoundError: No module named 'api'` | свой файл импортирован абсолютно, нужно `from . import api` |
| `FileNotFoundError` на файле данных | путь посчитан от рабочей папки, считайте его от `__file__` |
| после `.loadmod` папки осталась старая версия | файл поправлен в ту же секунду, что и прошлая загрузка, и его размер не изменился, поэтому Python взял старый `.pyc`. Повторите `.loadmod` |
