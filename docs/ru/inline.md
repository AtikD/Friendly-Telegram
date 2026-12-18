# Инлайн: формы, галереи, кнопки

Юзербот поднимает личного бота (aiogram 3) и через него отправляет сообщения с кнопками. Все возможности доступны модулю через атрибут `self.inline` (это `inline.InlineManager`). Он появляется перед `client_ready`, поэтому в `__init__` его ещё нет.

Общие правила модулей описаны в [mods.md](mods.md).

## Когда бота нет

Бот может отсутствовать: юзербот запущен с `--no-inline` или бота не удалось создать через BotFather. Тогда `self.inline.init_complete` равен `False`, а `self.inline.bot` и `self.inline.bot_username` равны `None`.

- Модуль, которому инлайн нужен обязательно, помечается комментарием `# scope: inline`. Без бота `.loadmod` и `.dlmod` такой модуль не загрузят.
- Без бота `form` и `gallery` ничего не отправляют: пишут ошибку в лог и возвращают `False`.
- Модуль, который может обойтись без кнопок, проверяет `self.inline.init_complete` и отвечает обычным текстом:

```python
if self.inline.init_complete:
    await self.inline.form(text="Выберите уровень", message=message, reply_markup=markup)
else:
    await utils.answer(message, "Укажите уровень аргументом")
```

## Форма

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

- `text` — текст сообщения в HTML. Премиум-эмодзи пишутся тегом `<tg-emoji emoji-id="…">😀</tg-emoji>` (или `utils.emoji(id, "😀")`), тег `<emoji document_id=…>` из модулей Hikka тоже принимается. Форму отправляет бот, поэтому вместо премиум-эмодзи может показаться обычный.
- `message` — куда отправить. Если это `Message`, форма уходит в тот же чат (ответом на то же сообщение, на которое отвечала команда), а сама команда удаляется, если это своё сообщение (команду sudo-пользователя юзербот не трогает). Если `int` — это id чата.
- `reply_markup` — кнопки: список рядов, каждый ряд — список кнопок-словарей. Можно передать одну кнопку (`dict`) или плоский список кнопок: тогда каждая кнопка встанет в свой ряд.
- `force_me` — при `True` (по умолчанию) кнопки нажимают только владельцы и `always_allow`. При `False` — кто угодно.
- `always_allow` — id пользователей, которым можно нажимать кнопки в дополнение к владельцам.
- `ttl` — сколько секунд форма живёт, от 10 до 86400. Значение вне этих границ или `False` означает сутки.
- `photo` — ссылка на картинку. Тогда форма отправляется фото, а `text` становится подписью.

Возвращает id формы (строку) или `False`. Исключения наружу не выходят: ошибка пишется в лог, а если форму не удалось отправить, в чат приходит сообщение об ошибке инлайн-бота.

Формы хранятся в памяти. Когда истёк `ttl`, юзербот перезапустили или модуль выгрузили, кнопки `callback` и `input` перестают работать (на нажатие бот отвечает «This button is outdated»). Кнопки `url` и `data` продолжают работать.

```python
async def pollcmd(self, message):
    """Опрос с двумя вариантами"""
    await self.inline.form(
        text="Что лучше?",
        message=message,
        reply_markup=[
            [
                {"text": "Чай", "callback": self._vote, "args": ("tea",)},
                {"text": "Кофе", "callback": self._vote, "args": ("coffee",)},
            ],
            [{"text": "Закрыть", "callback": self._close}],
        ],
        force_me=False,  # голосовать может любой
        ttl=10 * 60,
    )
```

## Кнопки

У каждой кнопки есть `text` и один из ключей `url`, `callback`, `input` или `data`. Кнопка без них не попадёт в форму: `form` вернёт `False`.

### Ссылка

```python
{"text": "Репозиторий", "url": "https://github.com/AtikD/Friendly-Telegram"}
```

### Обработчик-функция

```python
{
    "text": "Удалить",
    "callback": self._delete,
    "args": (chat_id,),          # необязательно
    "kwargs": {"silent": True},  # необязательно
}
```

При нажатии вызывается `await self._delete(call, chat_id, silent=True)`. Строку `callback_data` кнопки юзербот генерирует сам. Обработчик может быть методом модуля или обычной функцией. Не называйте его `...cmd`: такие методы становятся командами.

### Ввод значения

```python
{
    "text": "Изменить имя",
    "input": "Введите новое имя",  # заголовок подсказки
    "handler": self._set_name,
    "args": (user_id,),            # необязательно
}
```

Кнопка вставляет в поле ввода `@бот <id>`. Пользователь дописывает значение и выбирает подсказку, после чего вызывается `await self._set_name(call, value, user_id)`, где `value` — введённый текст (строка, может быть пустой). Служебное сообщение «Transferring value to userbot...» юзербот удаляет сам.

Вводить значение могут только владельцы и `always_allow`, независимо от `force_me`. `call` здесь — обёртка над `ChosenInlineResult`, а не над нажатием: `call.answer` у него нет. `call.edit` меняет саму форму, как и у обычной кнопки.

### Своя строка данных

```python
{"text": "Разбанить", "data": f"unban/{chat_id}/{user_id}"}
```

Нажатие такой кнопки получают обработчики `*_callback_handler` (см. ниже). Кнопка не зависит от формы, поэтому работает и после перезапуска. Telegram ограничивает строку 64 байтами.

## Объект `call`

Обработчик кнопки `callback` или `input` получает `inline.InlineCall`. Это обёртка: все поля и методы исходного объекта aiogram (`call.data`, `call.from_user`, `call.inline_message_id`, `call.answer(...)`) доступны как обычно. Дополнительно:

- `await call.edit(text, reply_markup=None, force_me=None, always_allow=None, disable_web_page_preview=True)` — заменить текст и кнопки формы. Без `reply_markup` кнопки пропадут. `force_me` и `always_allow` меняются, только если переданы. У формы с `photo` меняется подпись, фото остаётся.
- `await call.delete()` — удалить сообщение формы и забыть форму. Возвращает `True` или `False`.
- `await call.unload()` — забыть форму, не трогая сообщение: кнопки `callback` и `input` перестанут работать.
- `call.form` — словарь формы: `id`, `text`, `buttons`, `ttl` (время выгрузки, unix-время), `force_me`, `always_allow`, `chat`, `message_id`, `photo`.

```python
async def _vote(self, call, choice: str) -> None:
    self._votes[choice] = self._votes.get(choice, 0) + 1
    await call.answer("Голос принят")
    await call.edit(
        f"Чай: {self._votes.get('tea', 0)}\nКофе: {self._votes.get('coffee', 0)}",
        reply_markup=call.form["buttons"],
    )

async def _close(self, call) -> None:
    await call.delete()
```

Если обработчик не вызвал `call.answer`, юзербот не отвечает за него, и часики на кнопке крутятся, пока клиент Telegram не сбросит их сам. Если обработчик упал, пользователь увидит «Error occurred while processing request», а трейсбек попадёт в лог.

Объекты aiogram 3 неизменяемые, поэтому `call.edit`, `call.delete` и остальное живут на обёртке, а не на `CallbackQuery`.

## Обработчики `*_callback_handler`

Метод модуля, имя которого кончается на `_callback_handler`, получает каждое нажатие инлайн-кнопки бота: и кнопок `data`, и кнопок форм. Аргумент — обычный `aiogram.types.CallbackQuery` без `edit`/`delete`. Поэтому обработчик сначала проверяет `call.data` и молча выходит, если нажатие не его:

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
    await call.answer("Разбанен")
    await self.inline.bot.edit_message_text(
        text="Пользователь разбанен",
        inline_message_id=call.inline_message_id,
    )
```

Методы aiogram 3 принимают только именованные аргументы. Если ни один обработчик не ответил на нажатие, юзербот ответит сам.

## Права: `@allow` и `@restrict`

`*_callback_handler`, `*_inline_handler` и `*_bot_command` по умолчанию доступны только владельцам: самому аккаунту и группе `owner` из `.security`. Другим доступ открывают строки в докстринге:

- `@allow: <правило>` — разрешить;
- `@restrict: <правило>` — запретить. Запрет сильнее разрешения.

Правило — это группы `all`, `sudo`, `support` и id пользователей через любой разделитель. Id сравниваются целиком: `@allow: 659800858` не пускает пользователя `6598`. Владельцев ограничить нельзя.

```python
async def vote_callback_handler(self, call: CallbackQuery) -> None:
    """
    Poll votes
    @allow: all
    @restrict: 111111, 222222
    """
```

Здесь нажимать могут все, кроме `111111` и `222222`. Строки с `@` не показываются в списке инлайн-команд.

Кнопки форм (`callback`, `input`) докстринги не читают: для них действуют `force_me` и `always_allow`.

## Галерея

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

Галерея — фото с кнопкой «Next ➡️», которая заменяет его следующим.

- `caption` — подпись (HTML, премиум-эмодзи — как в `text` формы): строка или обычная (не `async`) функция без аргументов. Функция вызывается для каждого фото.
- `next_handler` — `async`-функция без аргументов, возвращает ссылку на следующее фото. Первый вызов — при создании галереи, он должен вернуть строку. Дальше функция может вернуть `False`, тогда пользователь увидит «No photos left».
- `force_me` — по умолчанию `False`: листать может любой.
- `message`, `always_allow`, `ttl` — как у формы.

Возвращает id галереи или `False`.

```python
import itertools

PHOTOS = [
    "https://example.com/1.jpg",
    "https://example.com/2.jpg",
]


async def catscmd(self, message):
    """Галерея котов"""
    photos = itertools.cycle(PHOTOS)

    async def next_photo() -> str:
        return next(photos)

    await self.inline.gallery(caption="Кот", message=message, next_handler=next_photo)
```

Если ссылки нужно получать из сети, делайте запрос асинхронно (например, через `aiohttp`). Блокирующий вызов в `next_handler` замораживает весь юзербот.

## Инлайн-команды (`@бот ...`)

Метод `<имя>_inline_handler` обрабатывает запросы `@бот <имя> ...`. Имя сравнивается с первым словом запроса без учёта регистра. Аргумент — `inline.GeekInlineQuery`:

- `query.args` — текст после имени команды (`""`, если его нет);
- `query.inline_query` — исходный `aiogram.types.InlineQuery`; его поля и методы (`query.answer`, `query.from_user`) доступны и на самой обёртке.

Отвечают так же, как в aiogram 3: `await query.answer([...])`. Каждому результату нужен уникальный `id`, для этого есть `rand`:

```python
from aiogram.types import InlineQueryResultArticle, InputTextMessageContent

from ..inline import GeekInlineQuery, rand


async def echo_inline_handler(self, query: GeekInlineQuery) -> None:
    """
    Repeat the text
    @allow: all
    """
    text = query.args or "пусто"
    await query.answer(
        [
            InlineQueryResultArticle(
                id=rand(20),
                title="Повторить",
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

Докстринг (без строк с `@`) — описание команды. Пустой запрос `@бот` показывает список инлайн-команд, доступных этому пользователю. Их же показывает `.help` модуля.

Кнопки к своему результату можно собрать из тех же словарей через `self.inline._generate_markup(rows)` (так делает `geek_info.py`). Работают только кнопки `url` и `data`: кнопки `callback` и `input` без формы никуда не ведут.

## Команды бота (`/команда`)

Метод `<имя>_bot_command(self, message)` — команда бота `/<имя>` в личке с ботом (`aiogram.types.Message`; имя из `a-z`, `0-9` и `_`, до 32 символов). Доступ задаётся как у инлайн-обработчиков: по умолчанию только владельцам, остальным — через `@allow:`/`@restrict:`. На команду, которая пользователю не разрешена, бот не отвечает.

Первая строка докстринга (без строк с `@`) — описание в меню команд бота. Перевод кладётся в `_bot_doc_<имя>` в `strings_ru` и других `strings_<язык>`.

```python
async def stats_bot_command(self, message: Message) -> None:
    """
    Статистика чата
    @allow: sudo, support
    """
    await message.answer("…")
```

Каждый видит в меню только те команды, которые может выполнить: юзербот ставит списки через `setMyCommands` для всех и отдельно для владельцев, `sudo`, `support` и id из `@allow:`/`@restrict:`. Изменения модулей, групп и языка доходят до меню в течение полуминуты. Личный список Telegram принимает только после того, как пользователь запустил бота, до этого он видит общий. Так `geek_info.py` отвечает на `/start`.

## Сообщения боту

Метод `aiogram_watcher(self, message)` получает каждое сообщение, которое пишут боту в личку (`aiogram.types.Message`), в том числе команды. Сообщения, пришедшие до запуска бота, отсекайте сравнением `message.date.timestamp()` с `self.inline.started_at`.

Сам бот — `self.inline.bot` (`aiogram.Bot`). Через него можно писать от имени бота, например владельцу в личку:

```python
me = await self._client.get_me()
await self.inline.bot.send_message(chat_id=me.id, text="Готово")
```

Пользователь должен хотя бы раз запустить бота, иначе Telegram не даст боту ему написать.
