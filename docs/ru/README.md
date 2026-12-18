# GeekTG (Friendly-Telegram)

Юзербот для Telegram: он работает от вашего аккаунта, а не как бот, а команды и функции берёт из модулей. Построен на Telethon, у него есть инлайн-бот (aiogram 3) для кнопок и панель управления. Совместим с официальными модулями Friendly-Telegram и работает на Linux VPS. Зависимостями управляет [uv](https://docs.astral.sh/uv/).

## Требования

- Linux VPS с `apt`, `dnf` или `pacman` (Debian, Ubuntu, Fedora, Arch, …) и `sudo` либо с Docker
- API ID и hash с [my.telegram.org](https://my.telegram.org/apps) или встроенные (`--default-app`)

Ставить Python не нужно: uv сам установит версию из `.python-version` (3.12).

## Установка

Запустите установщик от обычного пользователя с правами sudo:

```bash
bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
```

Что делает установщик:

1. ставит `git`, `curl`, `ca-certificates`, `ffmpeg` и `dialog` (если их ещё нет; на Fedora `ffmpeg` необязателен);
2. ставит uv и бинарник `cloudflared` в `~/.local/bin`;
3. клонирует репозиторий в `~/Friendly-Telegram` (или делает `git pull` в уже существующем клоне) и запускает `uv sync --frozen --inexact --no-dev --extra speedups`;
4. создаёт systemd-сервис `friendly-telegram`;
5. если сессии ещё нет, проводит первый вход в консоли: API ID и hash, номер телефона, код. Когда юзербот запустится и выведет баннер, нажмите `Ctrl+C`;
6. делает сессии, базы данных и `api_token.txt` доступными только вашему пользователю, затем включает и запускает сервис.

Параметры: `--dir <path>` задаёт папку установки, `--no-service` не создаёт systemd-сервис. Остальные аргументы, например `--default-app`, передаются юзерботу при первом запуске.

## Ручной запуск

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
uv sync --no-dev --extra speedups
uv run --no-dev python -m friendly-telegram
```

При первом запуске юзербот спросит API ID и hash и выполнит вход в Telegram в консоли. Полезные флаги:

- `--setup` открывает консольный конфигуратор;
- `--no-miniapp` запускает без панели управления, `--no-inline` — без инлайн-бота;
- `--port N` задаёт локальный порт панели (сохраняется в `config.json`);
- `--phone`, `--data-root DIR`, `--proxy-host`/`--proxy-port`/`--proxy-secret` (прокси MTProto).

Полный список выводит `uv run python -m friendly-telegram --help`. От root юзербот не запустится, пока вы это не подтвердите или не передадите `--root`.

## Сервис

```bash
sudo systemctl status friendly-telegram     # состояние
sudo journalctl -u friendly-telegram -f     # логи
sudo systemctl restart friendly-telegram    # перезапуск
```

Сервис запускает `.venv/bin/python -m friendly-telegram` из папки установки и перезапускает его после падения. Войти без терминала нельзя. Поэтому, если API ID и hash или сессии нет либо она стала недействительной, юзербот завершается с кодом 78, сервис его не перезапускает (`RestartPreventExitStatus=78`), а в журнале написано, что делать. Чтобы войти заново:

```bash
sudo systemctl stop friendly-telegram
cd ~/Friendly-Telegram && uv run --no-dev python -m friendly-telegram   # войдите, затем Ctrl+C
sudo systemctl start friendly-telegram
```

Не запускайте вторую копию с той же сессией, пока работает сервис: Telegram отзывает сессию, которую используют из двух мест сразу.

## Docker

Вместо установщика юзербот можно запустить в Docker (с Compose):

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
docker compose build
docker compose run --rm userbot --no-miniapp   # первый вход, затем Ctrl+C
docker compose up -d
```

В образе есть Python, uv, `cloudflared`, `ffmpeg`, `git` и `dialog`, юзербот в нём работает от обычного пользователя. Репозиторий вместе с `.venv`, сессиями и базами лежит в томе `data`, который Docker при создании заполняет из образа. Поэтому код обновляется через `.update` или панель, как на VPS, а `docker compose build` после `git pull` обновляет только инструменты в образе.

```bash
docker compose logs -f                       # логи
docker compose restart                       # перезапуск
docker compose run --rm userbot --setup      # консольный конфигуратор (сначала остановите контейнер)
```

Если нужен вход, контейнер пишет, что делать, и ждёт, а не перезапускается. Чтобы войти заново, выполните `docker compose stop`, затем `docker compose run --rm userbot --no-miniapp` и `docker compose up -d`. Всегда останавливайте контейнер перед `docker compose run`: одна сессия не должна работать дважды.

## Панель управления

Панель — это Telegram Mini App в инлайн-боте юзербота. В ней есть вкладки: «Статус» (перезапуск и обновление), «Меню» модулей, «Модули» с их настройками и «Логи». Чтобы открыть панель, нажмите **Панель** в меню бота или отправьте боту `/start` и нажмите **🎛 Панель управления**.

Telegram открывает мини-приложения только по HTTPS. По умолчанию юзербот запускает `cloudflared` (из `PATH` или `~/.local/bin`) и получает бесплатный адрес `*.trycloudflare.com` через быстрый туннель Cloudflare. Домен и открытый порт не нужны. Адрес меняется при каждом перезапуске, и бот сам обновляет кнопку меню.

Чтобы использовать свой домен, настройте HTTPS reverse proxy (например, nginx) на `127.0.0.1:<port>` и добавьте адрес в `config.json` в папке установки, рядом с ключом `port`:

```json
"miniapp_url": "https://panel.example.com"
```

После перезапуска `cloudflared` не запускается, и адрес больше не меняется.

Сервер панели слушает только `127.0.0.1`. Каждый запрос несёт подписанный Telegram `initData`, и доступ есть только у владельцев юзербота.

## Обновление

Отправьте `.update` в Telegram или нажмите **Обновить и перезапустить** на вкладке «Статус» панели. Юзербот выполнит `git pull`, а если изменились `pyproject.toml` или `uv.lock`, то и `uv sync`, после чего перезапустится. Если `git pull` не удался, локальные изменения отслеживаемых файлов сбрасываются (`git reset --hard HEAD`) и pull повторяется. `.restart` только перезапускает.

## Безопасность

- Сессии (`*.session`, полный доступ к аккаунту), `api_token.txt` и базы данных (`config-*.json`, в них токен бота) доступны только пользователю юзербота. Никуда их не копируйте.
- `owner` может всё, включая выполнение кода (`.e`) и загрузку модулей. `sudo` может пользоваться большинством команд, но не может менять права и восстанавливать базу данных. Давайте `owner` только тем, кому доверяете сервер.
- Сторонние модули работают с полными правами юзербота. Ставьте модули только из источников, которым доверяете.

## Документация

Руководства для разработчиков лежат в этой папке:

- [модули](mods.md): API модулей, `utils`, база данных, переводы;
- [инлайн](inline.md): инлайн-формы и галереи;
- [пакеты](packages.md): модули из нескольких файлов;
- [мини-приложение](miniapp.md): панель управления и меню модулей.

[English](../eng/README.md)

## Лицензия

[GNU AGPLv3](../../LICENSE). Это изменённый форк [GeekTG](https://github.com/GeekTG/Friendly-Telegram) (GeekTG Team), который поддерживает AtikD; GeekTG, в свою очередь, — форк [Friendly-Telegram](https://gitlab.com/friendly-telegram/friendly-telegram) от The Authors. Файлы, пришедшие оттуда, сохраняют исходные заголовки лицензии; в изменённые добавлена строка `Modified by AtikD`.
