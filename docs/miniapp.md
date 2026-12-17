# Панель управления (Telegram Mini App)

Панель — это веб-меню юзербота внутри Telegram. Оно открывается в чате с инлайн-ботом юзербота и работает на телефоне, компьютере и в вебе.

Первая часть — как пользоваться панелью. Вторая, большая, — как модулю добавить в неё своё меню.

---

## Как пользоваться

### Открыть
- кнопка **Panel / Панель** в меню чата с инлайн-ботом (слева от поля ввода);
- `/start` в боте: в карточке есть кнопка «Панель управления».

Панель доступна только владельцам юзербота: самому аккаунту и пользователям из группы `owner`. Остальные вместо панели увидят сообщение об отказе в доступе, даже если у них есть ссылка.

Адрес панели выдаёт Cloudflare quick tunnel, и он меняется после каждого перезапуска. Кнопка меню бота обновляется сама, поэтому после рестарта просто откройте панель заново.

Вместо туннеля можно взять свой домен: настройте HTTPS-прокси (например, nginx) на `127.0.0.1:<port>` и добавьте в `config.json` ключ `"miniapp_url": "https://panel.example.com"` (порт там же, в ключе `port`). После перезапуска `cloudflared` не запускается, а адрес постоянный. Он один на все аккаунты: панель узнаёт аккаунт по боту, из которого её открыли.

### Вкладки
- **Статус** — время работы, версия, сборка, проверка обновлений, перезапуск и обновление, язык.
- **Меню** — модули со своим меню (`miniapp_page`). Нажатие открывает только это меню.
- **Модули** — установка модуля по имени или ссылке, поиск, список модулей. Страница модуля здесь — его настройки (`ModuleConfig`), список команд и кнопка «Выгрузить модуль».
- **Логи** — журнал юзербота. Уровень выбирается в полосе внизу экрана, новые строки после обновления подсвечиваются.

Если у модуля есть меню, его страница на вкладке «Модули» начинается со ссылки «Открыть меню», а меню заканчивается ссылкой «Настройки и команды». Кнопка «Назад» возвращает на вкладку, с которой модуль открыли. Ссылка `ui.row(..., module=...)` из меню ведёт на настройки и команды другого модуля.

### Язык
Язык у панели и юзербота общий: переключатель «Язык» на вкладке «Статус» и команда `.setlang` меняют одно и то же, сразу и без перезапуска. Пока язык не задан, берётся язык вашего Telegram.

---

## Своё меню: быстрый старт

Достаточно объявить в модуле метод `miniapp_page`, который возвращает список секций из виджетов `ui`:

```python
# scope: geektg_min 3.2.0

from .. import loader, utils
from ..miniapp import ui


@loader.tds
class HelloMod(loader.Module):
    """Says hello"""

    strings = {"name": "Hello"}
    miniapp_icon = "👋"  # значок в списке, необязательно

    async def client_ready(self, client, db):
        self._db = db

    def miniapp_page(self):
        return [
            ui.section(
                ui.toggle("enabled", "Отвечать на привет", self._db.get(__name__, "enabled", True), self._set_enabled),
                title="Основное",
            )
        ]

    def _set_enabled(self, value: bool):
        self._db.set(__name__, "enabled", value)
```

После загрузки модуль появится на вкладке **Меню**, и на его странице будет переключатель.

---

## Как это работает

1. Панель запрашивает страницу, и юзербот вызывает `miniapp_page()`.
2. Пользователь меняет переключатель, сохраняет поле или нажимает кнопку. Панель отправляет `id` виджета и значение.
3. Юзербот **снова** вызывает `miniapp_page()`, находит виджет по `id`, проверяет значение и вызывает колбэк виджета.
4. Страница строится ещё раз и уходит в панель уже с новым состоянием.

Отсюда правила:

- **Состояние храните в `db` или в атрибутах модуля**, а не в самой странице. Страница — снимок текущего состояния, она строится заново на каждый запрос.
- **`id` должен быть уникальным на странице и стабильным** между вызовами. Для списков добавляйте ключ: `f"user:{user_id}"`, `f"alias:{name}"`.
- **`miniapp_page` вызывается часто** (при открытии и при каждом действии), поэтому она должна быть быстрой: без запросов в сеть на каждый вызов. Имена пользователей кэшируйте, для этого есть `ui.name_of`.
- `miniapp_page` и колбэки могут быть обычными функциями или `async`.

---

## Виджеты

Все виджеты импортируются из `..miniapp`: `from ..miniapp import ui`.

### `ui.section(*items, title=None, note=None)`
Группа виджетов, как блок в настройках Telegram. `title` — заголовок над блоком, `note` — серая подпись под ним. Элементы со значением `None` пропускаются, так же пропускается и сама секция `None` в списке страницы:

```python
ui.section(
    ui.toggle(...),
    ui.button(...) if self.has_data else None,
    title="Данные",
    note="Хранятся только на сервере юзербота",
)
```

Если вернуть виджеты без секции, они соберутся в одну секцию без заголовка.

Секция, в которой не осталось элементов (например, правил ещё нет), показывается без заголовка: её `note` становится текстом пустого состояния («Правил пока нет»). Без `note` такая секция не выводится вовсе.

### `ui.text(text, hint=False, mono=False)`
Абзац текста. `hint=True` — серый вспомогательный текст, `mono=True` — моноширинный блок для кода, логов и вывода команд (длинный блок прокручивается). Пустой текст и `None` не выводятся.

### `ui.row(label, value="", url=None, module=None, page=None)`
Строка «название — значение» только для чтения.
- `url` делает значение ссылкой;
- `page="путь"` открывает страницу с сайта самого модуля (см. «Сайт модуля для других людей»);
- `module="HelpMod"` (имя **класса** модуля) превращает строку в переход на страницу другого модуля.
- Пустое значение или `None` (например, ключ в БД ещё не задан) показывается прочерком «—», а не словом `None`.

```python
ui.row("Заметок", len(notes))
ui.row("Документация", "Открыть", url="https://example.com/docs")
ui.row("Префикс команд", prefix, module="CoreMod")
```

### `ui.toggle(id, label, value, on_change, doc=None)`
Переключатель. Колбэк получает `bool`. Если колбэк упал, переключатель вернётся в прежнее положение.

### `ui.input(id, label, value, on_save, doc=None, placeholder=None, kind="text", max_length=None, submit=None, confirm=None)`
Поле с кнопкой.
- `kind`: `"text"`, `"number"` (колбэк получает `int` или `float`, текст, `inf` и `nan` отклоняются; целые любой длины приходят точно) или `"multiline"` (многострочное, растёт по содержимому).
- `max_length` — ограничение длины, проверяется и в браузере, и на сервере.
- Без `submit` кнопка называется «Сохранить» и активна, только если значение изменилось.
- `submit="Добавить"` — своя подпись. Такая кнопка активна при любом непустом тексте. Это режим для действий: «добавить в список», «выполнить».
- `confirm="Текст?"` — спросить подтверждение перед вызовом.

Поле «добавить в список» делайте со значением `""`: после успешного действия страница перерисуется, и поле очистится само.

### `ui.select(id, label, value, options, on_change, doc=None)`
Выбор одного варианта. `options` — список значений (`["fast", "safe"]`) или пар `(значение, подпись)`. Колбэк получает `str`, а значение не из списка сервер отклонит сам. Если текущее `value` не входит в `options` (не задано или вариант исчез), оно показывается неактивным пунктом, а не пустым полем; при пустом `options` выбор неактивен и подписан «пусто».

### `ui.button(id, label, on_click, style="default", confirm=None)`
Кнопка во всю ширину. `style`: `"default"`, `"primary"` (акцентная) или `"danger"` (красная, для удаления и сброса). `confirm` задаёт вопрос перед вызовом. Колбэк вызывается без аргументов.

### `ui.item(id, title, subtitle=None, action=None, on_action=None, confirm=None)`
Элемент списка: пользователь, алиас, ссылка. Справа может быть действие, например «Убрать». `action` и `on_action` задаются вместе, колбэк вызывается без аргументов. Без действия это просто строка списка с подзаголовком.

---

## Ответ пользователю

**Успех.** Если колбэк вернул строку, она покажется всплывающим сообщением (тостом). Если вернул `None`, изменённый виджет просто подсветится.

```python
def _set_limit(self, value: int):
    self._db.set(__name__, "limit", value)
    return f"Лимит: {value}"
```

**Ошибка.** `raise ui.UIError("текст")` покажет красный тост, а виджет вернётся в прежнее состояние: переключатель отщёлкнется, поле сохранит введённый текст.

```python
def _set_limit(self, value: int):
    if not 1 <= value <= 100:
        raise ui.UIError("Лимит — от 1 до 100")
    ...
```

Любое другое исключение тоже покажется ошибкой (тип и текст исключения) и попадёт в лог. Для понятных пользователю ошибок используйте `UIError`. Текст `UIError` модуль переводит сам (`self.strings(...)`); проверки самой панели (число, длина поля, вариант списка) переводятся сервером на язык панели.

---

## Списки

Типичная секция «список + поле добавления»:

```python
async def miniapp_page(self):
    users = self._db.get(__name__, "users", [])
    return [
        ui.section(
            *[
                ui.item(
                    f"user:{user_id}",
                    await ui.name_of(self._client, user_id),  # имя, с кэшем
                    str(user_id),
                    "Убрать",
                    functools.partial(self._remove, user_id),
                    confirm="Убрать пользователя?",
                )
                for user_id in users
            ],
            ui.input("user_add", "Добавить пользователя", "", self._add,
                     placeholder="ID или @username", submit="Добавить"),
            title="Пользователи",
        )
    ]

async def _add(self, value: str):
    user = await ui.resolve_user(self._client, value)  # UIError, если не найден
    users = set(self._db.get(__name__, "users", []))
    self._db.set(__name__, "users", list(users | {user.id}))

def _remove(self, user_id: int):
    users = set(self._db.get(__name__, "users", []))
    self._db.set(__name__, "users", list(users - {user_id}))
```

- `await ui.resolve_user(client, value)` принимает `@username`, `username` или ID и возвращает `telethon` `User`. Иначе бросает `UIError`. Тексты ошибок по умолчанию показываются на языке панели (en/ru); свои можно передать: `empty=`, `not_found="Не найден {}"`, `not_user="{} — не пользователь"`.
- `await ui.name_of(client, entity_id)` возвращает имя для подписи и кэширует его. Если сущность не найти, вернёт ID строкой.
- Для колбэков с параметром удобен `functools.partial`.

---

## Переводы

Тексты страницы кладите в `strings`, а перевод — в `strings_ru` (подробнее в разделе «Перевод модуля» в [mods.md](mods.md)). Для текстов меню во встроенных модулях принят префикс `p_`:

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

Страница строится заново на каждый запрос, поэтому после смены языка в панели или через `.setlang` она сразу открывается на новом языке.

---

## Настройки модуля (`ModuleConfig`)

Отдельное меню для настроек не нужно: всё из `self.config = loader.ModuleConfig(...)` панель показывает сама в блоке «Настройки» на странице модуля (вкладка «Модули»). Тип поля выбирается по значению по умолчанию:

| По умолчанию | В панели |
|---|---|
| `True` / `False` | переключатель |
| `10`, `0.5` | числовое поле (текст отклоняется) |
| `"текст"` | текстовое поле (`"123"` остаётся строкой) |
| `[...]`, `{...}`, `None` и прочее | поле с Python-литералом |

Если значение по умолчанию — заглушка другого типа (например, `False` вместо «строки не задано»), панель покажет переключатель. Чтобы получить текстовое поле, используйте `""`. У любого поля есть ссылка «Как текст», которая переключает его в режим литерала.

Меню модуля (`miniapp_page`) нужно для того, чего нет в `ModuleConfig`: списков, действий, состояния, вывода.

---

## Ограничения и безопасность

- **Только владельцы.** Каждый запрос к панели подписан Telegram (`initData`) и проверяется на сервере, доступ есть только у владельцев. Дополнительно проверять пользователя в колбэках не нужно.
- **Никакого HTML и JS от модулей.** Страница описывается данными, панель рисует её сама в теме Telegram. Модуль не может сломать панель, а тексты выводятся как есть, без разметки: HTML-теги Telegram в `ui.text` покажутся буквально.
- **Значения проверяются до колбэка:** тип, вариант из `options`, `max_length`. Подделанный запрос к несуществующему или статичному виджету отклоняется.
- **Не блокируйте цикл событий.** Тяжёлую синхронную работу выполняйте через `await utils.run_sync(func)`. Блокирующий вызов вроде `time.sleep` замораживает весь юзербот вместе с панелью.
- **Долгие действия запускайте в фоне** (`asyncio.ensure_future(...)`) и сразу возвращайте текст вроде «Запущено, результат придёт в Избранное». Панель ждёт ответа на запрос.
- **Не перезапускайте юзербот из колбэка.** После перезапуска меняется адрес панели, и открытое окно перестаёт отвечать. Сохраните изменение и верните текст «перезапустите юзербот на вкладке «Статус»»: перезапуск оттуда показывает правильный экран.
- **Не называйте методы на `cmd`.** Любой метод модуля с таким окончанием (`_add_cmd`, `_p_cmd`) становится командой юзербота. Пишите `_add_command`.
- Опасные действия делайте с `style="danger"` и `confirm=...`.

---

## Совместимость со старыми версиями

`..miniapp` есть только в GeekTG 3.2.0+. Если модуль должен работать и на старых версиях, сделайте импорт необязательным:

```python
try:
    from ..miniapp import ui
except ImportError:  # GeekTG < 3.2.0 или классический FTG
    ui = None


class HelloMod(loader.Module):
    ...

if ui is not None:
    def _miniapp_page(self):
        return [...]

    HelloMod.miniapp_page = _miniapp_page
```

Если модуль рассчитан только на новые версии, просто укажите `# scope: geektg_min 3.2.0`.

---

## Полный пример

Модуль с автоответом: включение, текст ответа, список чатов-исключений, счётчик и сброс.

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
        self._client = client
        self._db = db

    def _get(self, key, default):
        return self._db.get(__name__, key, default)

    def _set(self, key, value):
        self._db.set(__name__, key, value)

    # ---------------------------------------------------------- the work

    async def watcher(self, message: Message):
        if not self._get("enabled", False) or not message.is_private or message.out:
            return
        if utils.get_chat_id(message) in self._get("skip", []):
            return

        await message.reply(self._get("text", "I'm away, I'll answer later"))
        self._set("count", self._get("count", 0) + 1)

    # ---------------------------------------------------------- the panel

    def miniapp_page(self):
        s = self.strings
        skip = sorted(self._get("skip", []))
        return [
            ui.section(
                ui.toggle("enabled", s("p_enabled"), self._get("enabled", False), self._set_enabled),
                ui.input("text", s("p_text"), self._get("text", "I'm away, I'll answer later"),
                         self._set_text, kind="multiline", max_length=1000),
                title=s("p_general"),
            ),
            ui.section(
                ui.row(s("p_stats"), self._get("count", 0)),
                ui.button("reset", s("p_reset"), self._reset, style="danger",
                          confirm=s("p_reset_confirm")) if self._get("count", 0) else None,
            ),
            ui.section(
                *[
                    ui.item(f"skip:{chat}", chat, action=s("p_remove"),
                            on_action=functools.partial(self._skip_remove, chat))
                    for chat in skip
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

Ещё примеры — страницы встроенных модулей в `friendly-telegram/modules/`:
- `corectrl.py` — списки с удалением и поля добавления;
- `geek_security.py` — пользователи, подтверждения, переключатели прав;
- `python.py` — вывод результата моноширинным текстом;
- `nocollisions.py` — долгое действие в фоне.

---

## Сайт модуля для других людей

Панель видят только владельцы. Если модулю нужно показать страницу кому-то ещё, он определяет `miniapp_public(path, viewer)`, обычный или `async`. Файлы сайта открываются по адресу `/p/<ИмяКласса>/<path>`, доступа к панели и её API они не дают.

```python
from .. import loader
from ..miniapp import ui

PAGE = b"""<!doctype html><meta charset="utf-8">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script src="/p/SecretMod/app.js"></script><p></p>"""
SCRIPT = b"""addEventListener("load", async () => {
  const tma = window.Telegram.WebApp.initData;
  const answer = await fetch("/p/SecretMod/text", { headers: { Authorization: "tma " + tma } });
  document.querySelector("p").textContent = answer.ok ? await answer.text() : "No access";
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
            return ui.Content(SCRIPT, "text/javascript")
        if path == "text":
            if viewer not in self._friends:
                return ui.Content(b"", status=403)
            return ui.Content("Привет!".encode())

    @loader.owner
    async def secretcmd(self, message):
        """Link to the page"""
        await message.edit(self.allmodules.miniapp.start_link(self, "page"))
```

- `viewer` — Telegram ID посетителя. Его подтверждает подпись Telegram, подделать его нельзя. `None` значит, что страницу открыли в обычном браузере или подпись устарела. Подпись скрипт страницы присылает сам, в заголовке `Authorization: tma <initData>`.
- **Доступ проверяет модуль**, и на каждом файле с данными, а не только на странице. `None` вместо `ui.Content` — это ответ 404.
- `miniapp.start_link(self, path)` — ссылка `t.me/<бот>?startapp=…`, она открывает страницу прямо поверх чата, и страница узнаёт посетителя. Для этого юзербот при каждом запуске сверяет главный мини-апп бота с адресом панели и, если они разные, меняет его в @BotFather. Пока адрес там не тот (или не получилось поменять), ссылка будет `?start=…`: она ведёт в бота, а он отвечает кнопкой. Ссылка не меняется после перезапуска, даже с туннелем. `path` в ней: латинские буквы, цифры, `_` и `-`, вместе с именем класса до 63 символов. Без инлайн-бота вернётся `None`.
- `miniapp.page_url(self, path)` — прямой адрес для браузера. Со своим доменом он постоянный (`miniapp.permanent`), с туннелем меняется при каждом перезапуске. `None`, пока адреса нет.
- `self.allmodules.miniapp` нет, если панель выключена (`--no-miniapp`).
- Скрипты и стили только отдельными файлами: встроенные в HTML запрещает Content-Security-Policy. Чужие тексты (имена, сообщения) вставляйте через `textContent`, не через `innerHTML`: сайт живёт на одном адресе с панелью.

---

## Отладка

- Ошибка из колбэка показывается в панели тостом и пишется в лог: вкладка «Логи», уровень Error.
- Если вместо меню остаётся серая заглушка и появляется красный тост с типом исключения, значит, упала сама `miniapp_page`. Трассировка тоже на вкладке «Логи».
- Изменили модуль — перезагрузите его (`.loadmod` / `.dlmod`) и откройте страницу заново. Перезапускать панель не нужно.
