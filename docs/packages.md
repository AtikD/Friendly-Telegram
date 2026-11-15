# Модули из нескольких файлов

Модуль можно написать не одним файлом, а папкой — как маленький проект со своими файлами. Обычные модули-файлы работают как раньше, менять их не нужно.

Папка становится модулем, если в ней есть `__init__.py`. Для Python это пакет, поэтому такие модули дальше называются **пакетами**.

Доступно в **GeekTG 3.3.0+**. Версии старше не умеют загружать архивы: на `.loadmod` с `.zip` они отвечают «Invalid Unicode formatting in module», и `# scope: geektg_min` их не остановит, потому что до чтения `__init__.py` дело не доходит. Если модуль должен работать и на старых версиях, распространяйте его одним файлом.

## Когда это нужно

- Модуль разросся, и в одном файле трудно найти нужное место.
- Хочется отделить чистую логику (расчеты, разбор текста) от работы с Telegram и тексты от кода.
- Модулю нужны свои данные: JSON, шаблоны, картинки.

Если модуль помещается в один понятный файл, оставьте файл.

## Структура

```
weather/
├── __init__.py      # класс модуля, скопы, # requires:, # meta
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
    """Weather in your city"""

    strings = STRINGS
    strings_ru = STRINGS_RU

    async def weathercmd(self, message: Message) -> None:
        """<city> - weather in the city"""
        city = utils.get_args_raw(message) or api.default_city()
        await utils.answer(message, self.strings("weather", message).format(city, await api.temperature(city)))
```

`weather/api.py`:

```python
import json
import os

import aiohttp

# Данные модуля лежат рядом с его кодом
DATA = os.path.join(os.path.dirname(__file__), "data")


def default_city() -> str:
    with open(os.path.join(DATA, "cities.json"), encoding="utf-8") as f:
        return json.load(f)["default"]


async def temperature(city: str) -> str:
    async with aiohttp.ClientSession() as session:
        async with session.get(f"https://wttr.in/{city}?format=%t") as r:
            return await r.text()
```

`weather/texts.py`:

```python
STRINGS = {"name": "Weather", "weather": "<b>{}</b>: {}"}
STRINGS_RU = {"weather": "<b>{}</b>: {}"}
```

## Импорты: три точки

Это главное отличие от модуля-файла.

| Что импортировать | Модуль-файл | Пакет |
|---|---|---|
| юзербот (`loader`, `utils`) | `from .. import loader, utils` | `from ... import loader, utils` |
| панель | `from ..miniapp import ui` | `from ...miniapp import ui` |
| инлайн | `from ..inline import GeekInlineQuery` | `from ...inline import GeekInlineQuery` |
| свой файл | — | `from . import api`, `from .texts import STRINGS` |
| свой файл из подпапки | — | `from .sub.deep import VALUE` (в `sub/` тоже нужен `__init__.py`) |

Почему так: модуль-файл живет в `friendly-telegram.modules`, и две точки ведут к `friendly-telegram`. Пакет сам на уровень глубже (`friendly-telegram.modules.weather`), поэтому юзербот на три точки вверх. С двумя точками загрузка падает с `ImportError: cannot import name 'utils' from 'friendly-telegram.modules'`, а в логе есть подсказка про три точки.

Внутри пакета импортируйте свои файлы только относительно (`from . import api`). `import api` найдет не ваш файл, а что-то из окружения или ничего.

## Правила

- **Класс модуля** (имя оканчивается на `Mod`, наследует `loader.Module`) должен быть виден в `__init__.py`: объявлен там или импортирован, например `from .main import WeatherMod`. Если класс лежит в другом файле, юзербот все равно считает модулем весь пакет: выгрузка и список установленных модулей работают по пакету.
- **Скопы, `# requires:` и `# meta developer:`** читаются только из `__init__.py`. В остальных файлах они ничего не делают.
- **Данные модуля** открывайте относительно файла: `os.path.join(os.path.dirname(__file__), "data", ...)`. Рабочая папка процесса — корень репозитория, а не папка модуля.
- **Не пишите в папку модуля.** У модуля из архива она временная и пропадает при перезапуске. Состояние храните в `db`.
- **Ключи `db`.** Обычно модуль пишет `self._db.get(__name__, ...)`. В пакете `__name__` у каждого файла свой, поэтому берите владельца ключей из одного места: `__name__` в `__init__.py` или `self.__module__` в методах класса.
- **Помощники.** Файлы и папки, имя которых начинается с `_` или `.`, юзербот модулями не считает. Внутри пакета это неважно: пакет загружается целиком через `__init__.py`.

## Как загрузить

### Встроенный модуль

Положите папку в `friendly-telegram/modules/`, она загрузится при запуске вместе с остальными модулями. Папки с `_` или `.` в начале имени пропускаются.

### Архив через `.loadmod`

Отправьте `.zip` с подписью `.loadmod` или ответьте `.loadmod` на сообщение с архивом. В архиве лежит **один пакет**, подходят оба варианта:

```
weather.zip                    weather.zip
├── __init__.py                └── weather/
├── api.py                         ├── __init__.py
└── ...                            └── ...
```

Второй вариант — это просто запакованная папка, так же выглядит «Download ZIP» на GitHub. Если наверху больше одной папки или нет `__init__.py`, архив не загрузится.

Как собрать архив:

```bash
cd ~/projects && zip -r weather.zip weather -x '*/__pycache__/*'
# если утилиты zip нет (`__pycache__` попадет в архив, но не распакуется):
cd ~/projects && python3 -m zipfile -c weather.zip weather/
```

### Папка на диске через `.loadmod`

```
.loadmod /home/user/projects/weather
```

Пакет грузится прямо из этой папки, без копирования. Поправили файлы, снова `.loadmod` — загрузилась новая версия, перезапуск не нужен. Так удобно разрабатывать модуль. После перезапуска юзербота такой модуль сам не загрузится: путь нигде не сохраняется, поэтому снова выполните `.loadmod`.

### `.dlmod` и репозитории

- `.dlmod https://example.com/weather.zip` — ссылка на архив. Архив узнается по содержимому, так что суффикс `.zip` в ссылке не обязателен.
- `.dlmod weather` — если в репозитории модулей (`MODULES_REPO`) нет `weather.py`, загрузчик берет `weather.zip`.
- `.dlrepo <папка на GitHub>` загружает из папки и `.py`, и `.zip`.

Модули из `.dlmod`, пресетов и репозиториев запоминаются и при каждом запуске скачиваются заново, как модули-файлы.

### `use_fs_for_modules`

Если в `config.json` включено `use_fs_for_modules`, архив из `.loadmod` сохраняется папкой в `friendly-telegram/loaded_modules/<ИмяКласса>/` и загружается оттуда при запуске. Повторный `.loadmod` заменяет сохраненную копию, `.unloadmod` ее удаляет.

## Ограничения архива

- не больше 1000 файлов и 50 МБ в распакованном виде;
- абсолютные пути и пути с `..` отклоняются: из архива ничего не попадет за пределы папки модуля;
- `__pycache__` из архива не распаковывается.

## Что происходит при загрузке

1. Архив распаковывается в `friendly-telegram/loaded_modules/.packages/<pid>/<случайное имя>/`. У каждого процесса юзербота своя папка. При запуске удаляется своя папка и папки завершившихся процессов, поэтому распакованные модули не копятся.
2. Из `__init__.py` читаются скопы. Если чего-то не хватает (инлайн-бота, `ffmpeg`, версии), модуль не загружается.
3. Пакет импортируется. Если возник `ImportError`, ставятся пакеты из `# requires:`, и загрузка повторяется.
4. Подмодули прошлой версии этого же модуля сбрасываются, поэтому `from . import api` после повторной загрузки берет новый `api.py`, а не старый из памяти.
5. Дальше все как у модуля-файла: `config_complete`, `client_ready`, регистрация команд и вотчеров.

## Если не работает

| Что видно | Причина |
|---|---|
| `cannot import name 'utils' from 'friendly-telegram.modules'` | две точки вместо трех: `from ... import loader, utils` |
| `No __init__.py in the archive` | в архиве нет пакета или наверху несколько папок |
| `Unsafe path in the archive` | в архиве пути с `..` или абсолютные пути, пересоберите его через `zip -r` |
| `This folder is not a module: it has no __init__.py` | `.loadmod` указан на папку без `__init__.py` |
| `ModuleNotFoundError: No module named 'api'` | свой файл импортирован абсолютно, нужно `from . import api` |
| `FileNotFoundError` на данных модуля | путь посчитан от рабочей папки, считайте его от `__file__` |
| после `.loadmod папки` осталась старая версия | правка сделана в ту же секунду, что и прошлая загрузка, и размер файла не изменился: Python взял старый `.pyc`. Повторите `.loadmod` |
