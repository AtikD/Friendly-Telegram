# Панель управления (Telegram Mini App)

Панель — веб-меню юзербота внутри Telegram. Она открывается из чата с инлайн-ботом юзербота и работает в приложениях Telegram на телефоне и компьютере и в Telegram Web.

Первая часть — для владельца: как открыть панель и что в ней есть. Вторая — для разработчика: как модулю добавить в панель своё меню (`miniapp_page`) и свой сайт для других людей (`miniapp_public`).

---

# Для владельца

## Как открыть

- Кнопка **Панель** (Panel) в меню чата с инлайн-ботом, слева от поля ввода.
- `/start` в боте: в карточке есть кнопка «🎛 Панель управления».

Кнопку меню юзербот ставит сам при запуске и при каждой смене адреса панели. Если её нет (например, вы ещё не писали боту), отправьте боту `/start` и откройте панель из карточки.

Панели нужен инлайн-бот: с флагом `--no-inline` её не открыть, а с `--no-miniapp` она не запускается вовсе.

## Кто может открыть

Только владельцы: сам аккаунт юзербота и пользователи группы `owner` (модуль GeekSecurity). Каждый запрос панели подписан Telegram (`initData`) и проверяется на сервере. Остальные увидят «Вы не владелец этого юзербота», даже если у них есть ссылка. Если открыть адрес панели в обычном браузере, она попросит открыть её из Telegram.

Данные входа действуют час. Если панель была открыта дольше, закройте её и откройте заново.

## Вкладки

- **Статус** — аккаунт, время работы, версия, сборка (ссылка на коммит), число модулей, инлайн-бот, версии Python, Telethon и aiogram. Кнопки «Проверить обновления» (показывает новые коммиты, после этого появляется «Обновить и перезапустить») и «Перезапустить юзербот». Внизу — выбор языка.
- **Меню** — модули, у которых есть своё меню (`miniapp_page`). Нажатие открывает это меню.
- **Модули** — установка модуля по ссылке на его файл, поиск по названию и командам, список всех модулей. Страница модуля здесь — его настройки (`ModuleConfig`), список команд и кнопка «Выгрузить модуль». Выгруженный модуль не загрузится и после перезапуска. Updater и Loader из панели выгрузить нельзя (вместо кнопки — пояснение, сервер такой запрос отклоняет): без них ни панель, ни команды не смогут перезапустить, обновить юзербот или установить модуль.
- **Логи** — последние записи журнала юзербота. Внизу экрана выбирается минимальный уровень («Все», «Инфо», «Важные», «Ошибки»), кнопка обновления и меню с пунктами «Скопировать всё» и «Очистить лог» (записи пропадут и из `.logs`). Нажатие на строку копирует её, новые строки после обновления подсвечиваются.

Если у модуля есть меню, его страница на вкладке «Модули» начинается со ссылки «Открыть меню», а меню заканчивается ссылкой «Настройки и команды». Кнопка «Назад» возвращает на вкладку, с которой модуль открыли.

Перезапуск и обновление подтверждаются, а результат приходит в «Избранное». После перезапуска адрес панели может смениться, поэтому открытое окно перестаёт отвечать: закройте его и через минуту откройте панель снова из меню бота.

## Язык

Язык у панели и юзербота общий: выбор «Язык» на вкладке «Статус» и команда `.setlang` меняют одно и то же, сразу и без перезапуска. Панель умеет английский и русский. Пока язык не задан, панель берёт язык вашего Telegram и сохраняет его как язык юзербота. Текст кнопки меню бота тоже следует этому языку.

## Адрес панели

Сервер панели слушает только `127.0.0.1:<port>` (в Docker со своим доменом ещё и внутреннюю сеть контейнеров, для Caddy). Порт хранится в `config.json` в корне репозитория (ключ `port`). При первом запуске выбирается свободный случайный порт, флаг `--port N` задаёт другой и тоже сохраняет его.

**Cloudflare quick tunnel** (по умолчанию). Юзербот запускает `cloudflared` и получает адрес вида `https://….trycloudflare.com`. Адрес меняется после каждого перезапуска, но кнопка меню бота обновляется сама. `install.sh` кладёт `cloudflared` в `~/.local/bin`, а `.update` обновляет его (`cloudflared update`). Если его нет, в логе будет предупреждение, а у панели не будет адреса.

**Свой домен.** `install.sh` настраивает его сам: спрашивает домен (или берёт `--domain`), сохраняет `miniapp_url` и постоянный порт в `config.json` и ставит перед панелью Caddy. Если на сервере уже есть веб-сервер, установщик его не трогает и пишет, что добавить. Вручную: направьте A-запись домена на сервер, поставьте перед панелью HTTPS-прокси на `127.0.0.1:<port>` и добавьте в `config.json`:

```json
{"miniapp_url": "https://panel.example.com"}
```

Порт смотрите в `config.json` (ключ `port`) или задайте флагом `--port`.

Caddy сам получает и продлевает сертификат. `/etc/caddy/Caddyfile`:

```
panel.example.com {
    reverse_proxy 127.0.0.1:<port>
}
```

nginx: сначала обычный сервер на 80-м порту, затем `sudo certbot --nginx -d panel.example.com` добавит HTTPS и продление.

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

В Docker домен задаётся файлом `.env` рядом с `docker-compose.yml`. Без него панель работает через туннель.

Если на сервере ещё нет веб-сервера, `docker compose up -d` поднимет контейнер Caddy, который сам получит сертификат. Порты 80 и 443 должны быть свободны и открыты.

```
MINIAPP_URL=https://panel.example.com
COMPOSE_PROFILES=domain
```

Если на сервере уже есть nginx (или другой веб-сервер на 80/443), Caddy не нужен. Панель публикуется только на `127.0.0.1:8080` хоста, а nginx проксирует на неё домен, как в примере выше, с `proxy_pass http://127.0.0.1:8080;`.

```
MINIAPP_URL=https://panel.example.com
PANEL_PORT=8080
```

После перезапуска `cloudflared` не запускается, а адрес постоянный. Адрес должен начинаться с `https://`, иначе в логе будет ошибка и панель вернётся к туннелю. Он один на все аккаунты процесса: панель узнаёт аккаунт по боту, из которого её открыли.

## Главный мини-апп бота

Чтобы ссылки на сайты модулей (`start_link`, см. ниже) открывались прямо поверх чата, панель должна быть главным мини-аппом бота. Задать его можно только в меню @BotFather, поэтому юзербот делает это сам: при каждом запуске и при каждом новом адресе он спрашивает у Telegram текущий адрес главного мини-аппа и, если тот не совпадает с адресом панели, проходит диалог с @BotFather (`/mybots` → бот → Bot Settings → Mini App). Чат с @BotFather при этом заглушается, а сообщения диалога потом удаляются. Если диалог не удался, в логе будет предупреждение, а ссылки на сайты модулей будут работать через кнопку в боте.

С туннелем адрес меняется на каждом перезапуске, поэтому диалог тоже повторяется на каждом перезапуске. Со своим доменом он нужен только один раз.

---

# Для разработчика модуля

## Своё меню: быстрый старт

Объявите в модуле метод `miniapp_page`, который возвращает список секций из виджетов `ui`:

```python
# scope: geektg_min 3.2.0

from .. import loader
from ..miniapp import ui


@loader.tds
class HelloMod(loader.Module):
    """Says hello"""

    strings = {"name": "Hello"}
    miniapp_icon = "👋"  # значок в списке меню, необязательно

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

## Как это работает

1. Панель запрашивает страницу, и юзербот вызывает `miniapp_page()`.
2. Пользователь меняет переключатель, сохраняет поле или нажимает кнопку. Панель отправляет `id` виджета и значение.
3. Юзербот **снова** вызывает `miniapp_page()`, находит виджет по `id`, проверяет значение и вызывает колбэк виджета.
4. Страница строится ещё раз и уходит в панель уже с новым состоянием.

Отсюда правила:

- **Состояние храните в `db` или в атрибутах модуля**, а не в странице. Страница — снимок текущего состояния, она строится заново на каждый запрос.
- **`id` должен быть уникальным на странице и одинаковым между вызовами.** Для элементов списка добавляйте ключ: `f"user:{user_id}"`, `f"alias:{name}"`. Если виджета с таким `id` при повторном вызове уже нет, панель покажет «Этого элемента больше нет, страница обновлена».
- **`miniapp_page` вызывается часто**: при открытии и дважды на каждое действие. Она должна быть быстрой, без запросов в сеть на каждый вызов. Имена пользователей берите через `ui.name_of` / `ui.names_of`, они кэшируются.
- `miniapp_page` и колбэки могут быть обычными функциями или `async`.

## Страница

`miniapp_page` возвращает список секций. Можно вернуть и одну секцию, и просто виджеты: виджеты вне секций собираются в секцию без заголовка. Элементы списка со значением `None` пропускаются, поэтому удобно писать `ui.section(...) if условие else None`.

## Виджеты

Все виджеты берутся из `from ..miniapp import ui`. Подписи (`label`, `title`) приводятся к строке. Тексты выводятся как есть, без разметки: HTML-теги покажутся буквально.

### `ui.section(*items, title=None, note=None)`

Группа виджетов, как блок в настройках Telegram. `title` — заголовок над блоком, `note` — серая подпись под ним. Элементы `None` (и другие пустые значения) пропускаются:

```python
ui.section(
    ui.toggle(...),
    ui.button(...) if self._has_data else None,
    title="Данные",
    note="Хранятся только на сервере юзербота",
)
```

Если в секции не осталось элементов (например, правил ещё нет), заголовок не показывается, а `note` становится текстом пустого состояния («Правил пока нет»). Пустая секция без `note` не выводится.

### `ui.text(value, hint=False, mono=False)`

Абзац текста. `hint=True` — серый вспомогательный текст, `mono=True` — моноширинный блок для кода и вывода команд. Пустой текст и `None` не выводятся.

### `ui.row(label, value="", url=None, module=None, page=None)`

Строка «название — значение» только для чтения.

- `url` делает значение ссылкой (без значения показывается сама ссылка). Допустимы только ссылки `https:`, `http:` и `tg:`, на другие (`javascript:`, `data:`, относительные) — `ValueError`.
- `module="HelpMod"` (имя **класса** модуля) превращает строку в переход на страницу «Настройки и команды» этого модуля.
- `page="путь"` открывает в том же окне страницу сайта самого модуля (см. «Сайт модуля для других людей»).
- Пустое значение или `None` (например, ключ в БД ещё не задан) показывается прочерком «—».

```python
ui.row("Заметок", len(notes))
ui.row("Документация", "Открыть", url="https://example.com/docs")
ui.row("Префикс команд", prefix, module="CoreMod")
```

### `ui.toggle(id, label, value, on_change, doc=None)`

Переключатель. Колбэк получает `bool`. Если колбэк упал, переключатель вернётся в прежнее положение. `doc` — серое пояснение под подписью (так же у `input` и `select`).

### `ui.input(id, label, value, on_save, doc=None, placeholder=None, kind="text", max_length=None, submit=None, confirm=None)`

Поле с кнопкой.

- `kind`: `"text"`, `"number"` или `"multiline"` (многострочное, растёт по содержимому). Другое значение — `ValueError`.
- При `kind="number"` колбэк получает `int` (целые любой длины приходят точно) или `float`; текст, `inf` и `nan` отклоняются с «Введите число».
- `max_length` — ограничение длины, проверяется и в панели, и на сервере.
- Без `submit` кнопка называется «Сохранить» и активна, только если значение изменилось.
- `submit="Добавить"` — своя подпись. Такая кнопка активна при любом непустом тексте: это режим для действий («добавить в список», «выполнить»).
- `confirm="Текст?"` — спросить подтверждение перед вызовом.
- В однострочном поле Enter работает как нажатие кнопки. `value=None` показывается пустым полем.

Поле «добавить в список» делайте со значением `""`: после успешного действия страница перерисуется, и поле очистится само. Несохранённый текст в остальных полях страницы при этом остаётся, если их значение на сервере не изменилось.

### `ui.select(id, label, value, options, on_change, doc=None)`

Выбор одного варианта. `options` — список значений (`["fast", "safe"]`) или пар `(значение, подпись)`. Значения приводятся к строке, колбэк получает `str`, а значение не из списка сервер отклонит сам. Если текущее `value` не входит в `options` (не задано или вариант исчез), оно показывается неактивным пунктом. При пустом `options` выбор неактивен и подписан «пусто».

### `ui.color(id, label, value, on_change, presets=ui.COLORS, doc=None)`

Выбор цвета: кружки готовых цветов (`presets`) и системная палитра для любого другого. Цвета пишутся как `"#rrggbb"`, другой формат в `value` или `presets` — `ValueError`. Колбэк получает `str` в нижнем регистре, например `"#2481cc"`.

### `ui.image(id, load, alt="", version=None, height=200)`

Картинка, например предпросмотр настроек.

- `load()` без аргументов возвращает байты PNG, JPEG, WEBP или GIF, может быть `async`. Вызывается уже после показа страницы, поэтому медленная картинка её не задерживает. `raise ui.UIError("текст")` покажет текст вместо картинки.
- `version` — любое значение, от которого зависит картинка: пока оно то же, панель не загружает её снова. Без `version` картинка загружается при каждой перерисовке страницы.
- `height` — высота блока в пикселях, картинка вписывается в него целиком. `alt` — описание для программ чтения с экрана.

```python
ui.color("bg", "Цвет фона", self._bg, self._set_bg),
ui.image("preview", self._draw_preview, "Предпросмотр", version=self._bg),
```

### `ui.button(id, label, on_click, style="default", confirm=None)`

Кнопка во всю ширину. `style`: `"default"`, `"primary"` (акцентная) или `"danger"` (красная, для удаления и сброса), другое значение — `ValueError`. `confirm` задаёт вопрос перед вызовом. Колбэк вызывается без аргументов.

### `ui.item(id, title, subtitle=None, action=None, on_action=None, confirm=None)`

Элемент списка: пользователь, алиас, ссылка. `subtitle` — серая строка под названием. Справа может быть действие, например «Убрать»: `action` (подпись) и `on_action` (колбэк без аргументов) задаются только вместе, иначе `ValueError`. Без действия это просто строка списка.

## Ответ пользователю

**Успех.** Если колбэк вернул строку, она покажется всплывающим сообщением. Если вернул `None`, изменённый виджет просто подсветится.

```python
def _set_text(self, value: str):
    self._set("text", value.strip())
    return self.strings("p_saved")
```

**Ошибка.** `raise ui.UIError("текст")` покажет ошибку, а виджет вернётся в прежнее состояние: переключатель и выбор отщёлкнутся, у кнопки и элемента списка появится красное всплывающее сообщение. У поля ввода текст ошибки появится прямо под полем, а введённый текст останется.

```python
def _set_limit(self, value: int):
    if not 1 <= value <= 100:
        raise ui.UIError("Лимит — от 1 до 100")
    ...
```

`UIError` без текста покажет «Не получилось». Любое другое исключение тоже покажется ошибкой (тип и текст исключения, например `KeyError: 'boom'`) и попадёт в лог с трассировкой. Для понятных пользователю ошибок используйте `UIError`. Её текст модуль переводит сам (`self.strings(...)`); проверки самой панели (число, длина, вариант списка, `resolve_user`) сервер переводит на язык панели.

## Списки и пользователи

Типичная секция «список + поле добавления»:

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
        names = await ui.names_of(self._client, users)  # имена, с кэшем
        return [
            ui.section(
                *[
                    ui.item(
                        f"user:{user_id}",
                        name,
                        str(user_id),
                        action="Убрать",
                        on_action=functools.partial(self._remove, user_id),
                        confirm="Убрать пользователя?",
                    )
                    for user_id, name in zip(users, names)
                ],
                ui.input("user_add", "Добавить пользователя", "", self._add,
                         placeholder="ID или @username", submit="Добавить"),
                title="Пользователи",
            )
        ]

    async def _add(self, value: str):
        user = await ui.resolve_user(self._client, value)  # UIError, если не найден
        users = self._db.get(__name__, "users", [])
        if user.id in users:
            raise ui.UIError("Уже в списке")
        self._db.set(__name__, "users", users + [user.id])
        return f"Добавлен {await ui.name_of(self._client, user.id)}"

    def _remove(self, user_id: int):
        users = self._db.get(__name__, "users", [])
        self._db.set(__name__, "users", [u for u in users if u != user_id])
```

Помощники для таких страниц:

- `await ui.resolve_user(client, value, empty=None, not_found=None, not_user=None)` принимает `@username`, `username` или ID и возвращает `User` из Telethon. Пустое значение, ненайденный пользователь и не пользователь (чат, канал) — `UIError`. Тексты по умолчанию показываются на языке панели; свои передаются готовыми: `empty="…"`, `not_found="Не найден {}"`, `not_user="{} — не пользователь"` (`{}` — введённое значение).
- `await ui.name_of(client, entity_id)` возвращает имя пользователя или чата для подписи и кэширует его. Если сущность не найти, вернёт ID строкой и повторит попытку не раньше чем через 10 минут.
- `await ui.names_of(client, entity_ids)` — то же для списка, запросы идут параллельно. Возвращает имена в порядке `entity_ids`.
- Для колбэков с параметром удобен `functools.partial`.

## Переводы

Тексты страницы кладите в `strings`, а перевод — в `strings_ru` (подробнее в разделе «Перевод модуля» в [mods.md](mods.md)). Во встроенных модулях тексты меню начинаются с `p_`:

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

## Настройки модуля (`ModuleConfig`)

Отдельное меню для настроек не нужно: всё из `self.config = loader.ModuleConfig(...)` панель сама показывает в блоке «Настройки» на странице модуля (вкладка «Модули»). Поле выбирается по типу значения по умолчанию:

| По умолчанию | В панели |
|---|---|
| `True` / `False` | переключатель |
| `10` | поле для целого числа |
| `0.5` | поле для числа |
| `"текст"` | текстовое поле (`"123"` остаётся строкой) |
| `[...]`, `{...}`, `None` и прочее | поле с Python-литералом |

Обычное поле выбирается, только если текущее значение того же типа, что и значение по умолчанию; иначе показывается поле с литералом. Исключение — `None` по умолчанию: пока значение не задано, это литерал, а когда в нём строка, это текстовое поле. Ссылка «Как текст» переключает любое поле в режим литерала, «Обычный режим» возвращает обратно. «Сбросить» возвращает значение по умолчанию.

Меню модуля (`miniapp_page`) нужно для того, чего нет в `ModuleConfig`: списков, действий, состояния, вывода.

## Ограничения и безопасность

- **Только владельцы.** Каждый запрос к меню проверяется на сервере, дополнительно проверять пользователя в колбэках не нужно.
- **Никакого HTML и JS от модулей.** Меню описывается данными, панель рисует его сама в теме Telegram, поэтому модуль не может сломать панель.
- **Значения проверяются до колбэка:** тип, вариант из `options`, `max_length`, число. Запрос к несуществующему виджету или к элементу списка без действия отклоняется.
- **Не блокируйте цикл событий.** Тяжёлую синхронную работу выполняйте через `await utils.run_sync(func)`. Блокирующий вызов вроде `time.sleep` замораживает весь юзербот вместе с панелью.
- **Долгие действия запускайте в фоне** (`asyncio.ensure_future(...)`) и сразу возвращайте текст вроде «Запущено, результат придёт в Избранное»: панель ждёт ответа на запрос.
- **Не перезапускайте юзербот из колбэка.** После перезапуска адрес панели может смениться, и открытое окно перестаёт отвечать. Сохраните изменение и верните текст «перезапустите юзербот на вкладке «Статус»»: перезапуск оттуда показывает правильный экран.
- **Не называйте методы на `cmd`.** Любой метод модуля с таким окончанием (`_add_cmd`, `_p_cmd`) становится командой юзербота. Пишите `_add_command`.
- Опасные действия делайте с `style="danger"` и `confirm=...`.

## Совместимость со старыми версиями

`..miniapp` есть только в GeekTG 3.2.0+ (сайты модулей и `ui.row(page=...)` — с 3.4.0). Если модуль рассчитан только на новые версии, укажите `# scope: geektg_min 3.2.0` (или `3.4.0`). Виджеты `ui.color` и `ui.image` есть не во всех сборках 3.4.0, поэтому проверяйте их через `hasattr(ui, "color")`. Если модуль должен загружаться и на старых версиях, сделайте импорт необязательным. Сам метод можно оставить: без панели его никто не вызывает.

```python
from .. import loader

try:
    from ..miniapp import ui
except ImportError:  # GeekTG < 3.2.0 или классический FTG
    ui = None


@loader.tds
class CompatMod(loader.Module):
    """Works with and without the panel"""

    strings = {"name": "Compat"}

    # Без панели этот метод никто не вызывает, поэтому `ui` здесь уже есть
    def miniapp_page(self):
        return [ui.text("Hello")]
```

## Полный пример

Автоответчик: включение, текст ответа, режим, счётчик со сбросом и список чатов-исключений.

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

Ещё примеры — меню встроенных модулей в `friendly-telegram/modules/` (меню есть у каждого):

- `corectrl.py` — списки с удалением и поля добавления;
- `geek_security.py` — пользователи, подтверждения, переключатели прав;
- `python.py` — вывод результата моноширинным текстом;
- `nocollisions.py` — долгое действие в фоне.

---

## Сайт модуля для других людей

Панель видят только владельцы. Если модулю нужно показать страницу кому-то ещё, он определяет `miniapp_public(path, viewer)`, обычный или `async`. Файлы сайта отдаются по адресу `/p/<ИмяКласса>/<path>` любому, у кого есть ссылка; доступа к панели и её API они не дают.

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
            return ui.Content("Привет!".encode())
        return None  # 404

    @loader.owner
    async def secretcmd(self, message):
        """Link to the page for friends"""
        miniapp = getattr(self.allmodules, "miniapp", None)
        link = miniapp and miniapp.start_link(self, "page")
        await utils.answer(message, link or "The panel or the inline bot is off")
```

### Ответ: `ui.Content(body, type="text/plain", status=200, max_age=0)`

- `body` — байты файла (строка кодируется в UTF-8), `type` — его MIME-тип без параметров (`text/html`, не `text/html; charset=utf-8`: у `text/*` сервер сам добавляет `charset=utf-8`), `status` — код ответа от 200 до 599.
- `max_age` — сколько секунд браузер может хранить файл. По умолчанию файл не кэшируется.
- `path` приходит раскодированным. Пути с частями `.`, `..` или пустыми (`a//b`, `dir/`), с `\`, `:` или нулевым байтом сервер сразу отвечает 404, модуль их не получает.
- `None` вместо `Content` — ответ 404. Если `miniapp_public` упал или вернул не то (не `Content`, а байты; `type` с параметрами; неверный `status`), посетитель получит пустой ответ 500 с теми же заголовками безопасности, без текста ошибки, а трассировка попадёт в лог.
- Если модуль загружен в нескольких аккаунтах процесса, отвечает первый, который вернул не `None`.

### Кто открыл: `viewer`

- `viewer` — Telegram ID посетителя. Его подтверждает подпись Telegram, подделать его нельзя. Подпись скрипт страницы присылает сам, в заголовке `Authorization: tma <initData>` (см. `SCRIPT` выше).
- `None` значит, что заголовка нет: страницу открыли в обычном браузере, подпись старше часа или подделана.
- **Доступ проверяет модуль**, и на каждом файле с данными, а не только на странице.

### Ссылки

- `miniapp.start_link(self, path)` — ссылка `t.me/<бот>?…`, которая не меняется после перезапуска, даже с туннелем. Если панель — главный мини-апп бота (см. «Главный мини-апп бота»), это `?startapp=…`: страница открывается прямо поверх чата и знает посетителя. Иначе это `?start=…`: ссылка ведёт в бота, а он отвечает кнопкой «Открыть». `path` здесь: латинские буквы, цифры, `_` и `-`, вместе с именем класса не длиннее 64 символов (`<класс>-<path>`), иначе `ValueError`. Без инлайн-бота вернётся `None`.
- `miniapp.page_url(self, path)` — прямой адрес страницы. Со своим доменом он постоянный (`miniapp.permanent` — `True`), с туннелем меняется при каждом перезапуске. `None`, пока у панели нет адреса.
- `ui.row(label, page="path")` в меню модуля открывает страницу сайта из панели.
- `self.allmodules.miniapp` нет, если панель выключена (`--no-miniapp`), поэтому берите его через `getattr`.

### Ограничения страницы

Сайт живёт на одном адресе с панелью, поэтому у него строгая Content-Security-Policy:

- скрипты и стили — только отдельными файлами своего сайта, встроенные в HTML (`<script>…</script>`, `style="…"`, `onclick`) не работают; из чужих скриптов разрешён только `https://telegram.org`;
- картинки, звук, шрифты и запросы `fetch` — только со своего адреса (картинки и звук ещё из `blob:`, картинки из `data:`);
- чужие тексты (имена, сообщения) вставляйте через `textContent`, не через `innerHTML`.

---

## Отладка

- Ошибка из колбэка показывается в панели и пишется в лог: вкладка «Логи», уровень «Ошибки».
- Если вместо меню остаётся серая заглушка и появляется красное сообщение с типом исключения, значит, упала сама `miniapp_page`. Трассировка тоже на вкладке «Логи».
- Изменили модуль — загрузите его заново (`.loadmod` / `.dlmod`) и откройте страницу ещё раз. Перезапускать панель не нужно.
