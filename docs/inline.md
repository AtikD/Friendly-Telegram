# GeekTG.inline Docs [beta]
Начиная с обновления **GeekTG 3.0.0**, всем пользователям доступны возможности **inline**.

Для каждого модуля по умолчанию доступен атрибут `inline`. Все операции выполняются через него.

> С **GeekTG 3.2.0** инлайн работает на **aiogram 3**. `self.inline.bot` - это `aiogram.Bot` версии 3: его методы принимают только именованные аргументы (`bot.send_message(chat_id=..., text=...)`), а типы (`InlineKeyboardButton(text=..., ...)` и т. д.) создаются тоже только с именованными аргументами. Объект `call` в обработчиках кнопок - обертка над `aiogram.types.CallbackQuery`: все поля и методы (`call.data`, `call.from_user`, `call.answer(...)`) доступны как раньше, плюс `call.edit`, `call.delete`, `call.unload`, `call.form`.

## Скопы
Модули, использующие **любые** возможности инлайна, должны содержать комментарий `# scope: inline`. Остальные скопы (`geektg_only`, `geektg_min` и др.) описаны в разделе «Скопы и метаданные» в [mods.md](mods.md).

## Создание формы
Для создания кнопок в сообщении, используй встроенный **менеджер форм**:

### Референс:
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
    ) -> Union[str, bool]:
```
`photo` - необязательная ссылка на картинку: тогда форма отправляется фотографией, а `text` становится подписью.
### Пример:
```python
await self.inline.form(
    text="📊 Poll GeekTG vs. FTG\n🕶 GeekTG: No votes\n😔 FTG: No votes",
    message=message,
    reply_markup=[
        [
            {
                "text": "GeekTG",
                "callback": self.vote,
                "args": [False]
            }
        ],
        [
            {
                "text": "FTG",
                "callback": self.vote,
                "args": [True]
            }
        ],
    ],
    force_me=False,  # optional: Allow other users to access form (all)
    always_allow=[659800858],  # optional: Permit users with IDs
    ttl=30,  # optional: Time to live of form in seconds
)
```
![Без имени-1](https://user-images.githubusercontent.com/36935426/157850552-ff489e8e-3f64-4139-b1d6-b95c430707c0.png)

Примеры возможных кнопок разных типов:

### Кнопка с обработчиком в виде функции:
```python
{
    "text": "Button with function",
    "callback": self.callback_handler,
    "args": (arg1, ),  # optional arguments passed to callback
    "kwargs": {"arg1name": "arg1"},  # optional kwargs passed to callback
}
```
### Кнопка с кастомным обработчиком (button_callback_handler):
```python
{
    "text": "Button with custom payload",
    "data": "custom_payload",
}
```
### Кнопка со ссылкой:
```python
{
    "text": "URL Button",
    "url": "https://example.com",
}
```
### Кнопка, которая просит пользователя ввести значение:
```python
{
    "text": "✍️ Enter value",
    "input": "✍️ Enter new configuration value for this option",
    "handler": self.input_handler,
    "args": (arg1, ),  # optional arguments passed to callback
    "kwargs": {"arg1name": "arg1"},  # optional kwargs passed to callback
}
```

При создании, форма возвращает `False`, если произошла какая-то ошибка, либо строку с `form_uid`.

> ⚠️ **При возникновении ошибки при создании формы, exception не поднимается!**

## Галерея
Начиная с обновления 3.1.22 в GeekTG доступны inline-галереи. Вызвать ее очень просто:

```python
import itertools
import random

PHOTOS = [
    "https://example.com/photos/1.jpg",
    "https://example.com/photos/2.jpg",
    "https://example.com/photos/3.jpg",
]


def generate_caption() -> str:
    return random.choice(["Да", "Нет"])


async def gallerycmd(self, message):
    photos = itertools.cycle(PHOTOS)

    async def next_photo() -> str:
        return next(photos)

    await self.inline.gallery(
        caption=generate_caption,
        message=message,
        next_handler=next_photo,
    )
```
Здесь `generate_caption` - функция, возвращающая описание фото
`next_photo` - асинхронная функция, возвращающая ссылку на следующую картинку (первую - при создании галереи, следующие - при нажатии на кнопку Next). Если она вернет `False`, пользователь увидит «No photos left».
> Вместо функции `generate_caption` можно передать обычную строку или лямбда-функцию

Если ссылки нужно получать из сети, делайте запрос асинхронно (например, через `aiohttp`). Блокирующий `requests` в `next_handler` замораживает весь юзербот.

## Обработка нажатий (вариант 1)
Есть несколько вариантов обработки нажатий. Если ты хочешь, чтобы кнопка жила **бесконечное** количество времени, ты можешь использовать опцию `data`.
```python
chat_id = 123123
user_id = 321321
...
reply_markup=[
    [
        {
            "text": "Unban",
            "data": f"ub/{chat_id}/{user_id}",
        }
    ]
],
...
```
В такие кнопки нельзя передавать функцию, поэтому нажатия на них нужно обрабатывать вручную. Пример обработчика:
```python
async def actions_callback_handler(self, call: CallbackQuery) -> None:
    """
        Handles unmute\\unban button clicks
        @allow: all
    """
    if not re.match(r"[fbmudw]{1,3}\/[-0-9]+\/[-#0-9]+", call.data):
        return
```
Вместо проверки регулярным выражением, ты можешь проверять вручную. Например:
```python
if call.data.split("/")[0] not in {'ub', 'un', 'ufm'}:
    return
```
В таком случае, пайлоад должен иметь вид:
```
ub/...
un/...
ufm/...
```

### Права на обработчики: `@allow` и `@restrict`
Обработчики `*_callback_handler` и `*_inline_handler` по умолчанию доступны только владельцам (`owner`). Остальным доступ выдаётся строками в докстринге:
- `@allow: <правило>` - разрешить;
- `@restrict: <правило>` - запретить. Запрет сильнее разрешения: `@allow: all` вместе с `@restrict: 123` пустит всех, кроме `123`. Владельцев ограничить нельзя.

Правило - это группы `all`, `sudo`, `support` и ID пользователей через любой разделитель. ID сравниваются целиком: `@allow: 659800858` не пускает пользователя `6598`.
```python
async def vote_callback_handler(self, call: CallbackQuery) -> None:
    """
    Handles poll votes
    @allow: all
    @restrict: 111111, 222222
    """
```
> До **GeekTG 3.2.0** `@restrict` по ошибке тоже разрешал доступ, а ID искались подстрокой.
## Обработка нажатий (вариант 2)
В случае, если ты передаешь в кнопку `callback` тебе не нужно вручную создавать **валидатор пайлоада**.

Пример, в котором в обработчик передается один позиционный аргумент:
```python
async def _process_click_ai(self, call: CallbackQuery, arg1: str) -> None:
    # Do some stuff
```
В этом случае в `call` доступно еще несколько атрибутов у аргумента `call`:
```python
await call.unload()  # Unload form from memory

await call.delete()  # Unload form from memory and delete message

await call.edit(
    text="Some new text",
    reply_markup=[
        [
            {
                "text": "New Button",
                "url": "https://ya.ru"
            }
        ]
    ],  # optional: Change buttons in message. If not specified, buttons will be removed
    disable_web_page_preview=True,  # optional: Disable link preview
    always_allow=[659800858],  # optional: Change allowed users
    force_me=False,  # optional: Change button privacy mode
)

call.form  # optional: Contains info about form
```
> ⚠️ **Эти атрибуты недоступны в обычном обработчике.** В этом случае нужно пользоваться средствами aiogram и редактировать сообщение вручную, используя `await self.inline.bot.edit_message_text(inline_message_id=call.inline_message_id, text=...)` (только именованные аргументы)!

## Inline команды (@bot ...)
Для обработки инлайн команд GeekTG использует обработчики, созданные по шаблону, наподобие командам.
```python
from ..inline import GeekInlineQuery

async def <name>_inline_handler(self, query: GeekInlineQuery) -> None:
    # Process request
```
Внутри объекта query доступен атрибут args, который содержит в себе текст, указанный после команды (@bot <name> **some text here**)

Отвечать на этот запрос необходимо так же, как и в `aiogram`. Для подробной информации, читай **их документацию**.

Для примера привожу кусок кода из `inline.py`, отвечающий за вывод всех доступных команд:
```python
from aiogram.types import (
    InlineQueryResultArticle,
    InputTextMessageContent,
    LinkPreviewOptions,
)

await query.answer(
    [
        InlineQueryResultArticle(
            id=rand(20),
            title="Show available inline commands",
            description=f"You have {icmds} available commands",
            input_message_content=InputTextMessageContent(
                message_text=itext,
                parse_mode="HTML",
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            ),
            thumbnail_url="https://img.icons8.com/fluency/50/000000/info-squared.png",
            thumbnail_width=128,
            thumbnail_height=128,
        )
    ],
    cache_time=0,
)
```
В каждом из таких ответов необходимо указывать идентификатор. Чтобы не усложнять жизнь, можно импортировать генератор из встроенного модуля:
```python
from ..inline import rand
```
Затем можно указывать rand(20) в значении атрибута id


