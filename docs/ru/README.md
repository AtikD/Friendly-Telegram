# GeekTG (Friendly-Telegram)

Юзербот для Telegram: работает от вашего аккаунта, команды берёт из модулей. Есть инлайн-бот для кнопок и панель управления прямо в Telegram, модули Friendly-Telegram подходят.

## Установка

На Linux-сервере, от обычного пользователя с sudo:

```bash
bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
```

Установщик всё настроит, спросит API ID и hash ([my.telegram.org](https://my.telegram.org/apps)) и войдёт в Telegram. Когда юзербот покажет баннер, нажмите `Ctrl+C`: дальше он работает как сервис `friendly-telegram`.

Параметры: `--dir <путь>` (папка установки, по умолчанию `~/Friendly-Telegram`), `--no-service` (без сервиса systemd).

## Docker

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
docker compose build
docker compose run --rm userbot --no-miniapp   # вход, затем Ctrl+C
docker compose up -d
```

Логи: `docker compose logs -f`. Перед любым `docker compose run` останавливайте контейнер.

## Запуск вручную

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
uv sync --no-dev --extra speedups
uv run --no-dev python -m friendly-telegram
```

Флаги: `--setup` (настройка), `--no-miniapp` (без панели), `--no-inline` (без инлайн-бота), `--port N` (порт панели). Все флаги: `--help`.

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

Свой домен в Docker: положите рядом с `docker-compose.yml` файл `.env`, и `docker compose up -d` поднимет ещё и Caddy с HTTPS-сертификатом:

```
MINIAPP_URL=https://panel.example.com
COMPOSE_PROFILES=domain
```

Свой домен на сервере: Caddy или nginx перед панелью и `"miniapp_url": "https://panel.example.com"` в `config.json`. Примеры для обоих — в [руководстве по панели](miniapp.md#адрес-панели).

## Обновление

`.update` в Telegram или кнопка обновления в панели. Ваши правки в коде могут потеряться.

## Безопасность

- Никому не давайте `*.session`, `api_token.txt` и `config-*.json`: это доступ к аккаунту и боту.
- `owner` может выполнять любой код. Выдавайте его и ставьте сторонние модули, только если доверяете.

## Документация

- [модули](mods.md): как писать модули;
- [инлайн](inline.md): формы и кнопки;
- [пакеты](packages.md): модули из нескольких файлов;
- [мини-апп](miniapp.md): панель и страницы модулей.

[English version](../eng/README.md)

## Лицензия

[GNU AGPLv3](../../LICENSE). Форк, который ведёт AtikD, от [GeekTG](https://github.com/GeekTG/Friendly-Telegram), а тот — форк [Friendly-Telegram](https://gitlab.com/friendly-telegram/friendly-telegram).
