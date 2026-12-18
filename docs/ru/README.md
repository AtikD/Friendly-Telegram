# GeekTG (Friendly-Telegram)

Юзербот для Telegram: работает от вашего аккаунта, команды берёт из модулей. Есть инлайн-бот для кнопок и панель управления прямо в Telegram, модули Friendly-Telegram подходят.

## Установка

Основной способ — Docker. Есть ещё установщик для Linux-сервера (сервис systemd) и для Windows. Для любого понадобятся API ID и hash с [my.telegram.org](https://my.telegram.org/apps).

## Docker

Нужны Docker и Docker Compose.

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
docker compose build
docker compose run --rm userbot --no-miniapp   # вход, затем Ctrl+C
docker compose up -d
```

Логи: `docker compose logs -f`. Перед любым `docker compose run` останавливайте контейнер. `docker compose ps` показывает `healthy`, пока юзербот получает ответы от Telegram, и `unhealthy`, если он завис, потерял связь или ждёт входа.

Обновление — командой `.update`, как и при других способах установки. Пересобирать образ нужно, только если после `.update` юзербот сам об этом напишет: так бывает, когда меняются инструменты в образе (Python, uv, cloudflared).

Свой домен для панели (адрес не будет меняться при перезапуске): перед `docker compose up -d` создайте рядом с `docker-compose.yml` файл `.env`. Compose поднимет Caddy, и тот сам получит сертификат. A-запись домена должна указывать на сервер, порты 80 и 443 — быть открыты. Если на сервере уже есть nginx, смотрите [панель](miniapp.md#адрес-панели).

```
MINIAPP_URL=https://panel.example.com
COMPOSE_PROFILES=domain
```

## Linux-сервер

От обычного пользователя с sudo:

```bash
bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
```

Установщик всё настроит, спросит домен для панели, API ID и hash и войдёт в Telegram. Когда юзербот покажет баннер, нажмите `Ctrl+C`: дальше он работает как сервис `friendly-telegram`.

Домен необязателен. Без него панель открывается по бесплатному адресу Cloudflare, который меняется при каждом перезапуске. Со своим доменом адрес постоянный: установщик поставит Caddy, и тот сам получит сертификат. A-запись домена должна указывать на сервер, порты 80 и 443 — быть открыты.

Параметры: `--dir <путь>` (папка установки, по умолчанию `~/Friendly-Telegram`), `--no-service` (без сервиса systemd), `--domain <домен>` (домен панели без вопроса), `--no-domain` (без домена и без вопроса).

## Windows

В PowerShell, от обычного пользователя:

```powershell
irm https://github.com/AtikD/Friendly-Telegram/raw/master/install.ps1 | iex
```

Установщик поставит Git (через winget), uv и cloudflared и откроет окно для входа в Telegram. Когда юзербот покажет там баннер, закройте окно: дальше он работает как задача планировщика `Friendly-Telegram`, которая запускает его и при входе в Windows.

```powershell
Get-Content -Wait ~\Friendly-Telegram\userbot.log   # логи
Stop-ScheduledTask Friendly-Telegram                # остановить
Start-ScheduledTask Friendly-Telegram               # запустить
```

Чтобы войти заново, остановите задачу, выполните `powershell -ExecutionPolicy Bypass -File run.ps1` в `~\Friendly-Telegram`, войдите, нажмите `Ctrl+C` и запустите задачу. Параметры: `-Dir <путь>` (папка установки), `-NoTask` (без задачи планировщика); чтобы их передать, запустите `& ([scriptblock]::Create((irm https://github.com/AtikD/Friendly-Telegram/raw/master/install.ps1))) -NoTask`.

## Запуск вручную

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
uv sync --no-dev --extra speedups
uv run --no-dev python -m friendly-telegram
```

Флаги: `--no-miniapp` (без панели), `--no-inline` (без инлайн-бота; панель открывается из него, поэтому её тоже не будет), `--port N` (порт панели), `--data-root DIR` (где лежат сессии и `api_token.txt`; базы и `config.json` остаются в папке юзербота). Все флаги: `--help`.

## Сервис

```bash
sudo systemctl status friendly-telegram
sudo journalctl -u friendly-telegram -f
sudo systemctl restart friendly-telegram
```

Если сессия перестала работать, сервис остановится и напишет об этом в лог. Войдите заново:

```bash
sudo systemctl stop friendly-telegram
cd ~/Friendly-Telegram && uv run --no-dev python -m friendly-telegram   # вход, затем Ctrl+C
sudo systemctl start friendly-telegram
```

Не запускайте две копии с одной сессией: Telegram её отзовёт.

## Панель управления

Открывается из инлайн-бота: кнопка меню **Панель** или `/start` → **Панель управления**. В ней статус, меню и настройки модулей, логи, перезапуск и обновление.

Работает через бесплатный туннель Cloudflare, домен не нужен.

Для своего домена: на сервере — Caddy или nginx перед панелью и `"miniapp_url"` в `config.json`; в Docker — файл `.env`, который либо поднимает контейнер Caddy, либо даёт nginx хоста проксировать на панель. Примеры — в [руководстве по панели](miniapp.md#адрес-панели).

## Безопасность

- Никому не давайте `*.session`, `api_token.txt` и `config-*.json`: это доступ к аккаунту и боту.
- `owner` может выполнять любой код. Выдавайте его и ставьте сторонние модули, только если доверяете.

## Документация

- [модули](mods.md): как писать модули;
- [инлайн](inline.md): формы и кнопки;
- [пакеты](packages.md): модули из нескольких файлов;
- [мини-апп](miniapp.md): панель и страницы модулей.

## Лицензия

[GNU AGPLv3](../../LICENSE). Форк, который ведёт AtikD, от [GeekTG](https://github.com/GeekTG/Friendly-Telegram), а тот — форк [Friendly-Telegram](https://gitlab.com/friendly-telegram/friendly-telegram).
