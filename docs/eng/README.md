# GeekTG (Friendly-Telegram)

A Telegram userbot: it runs as your account, and its commands come from modules. It has an inline bot for buttons and a control panel inside Telegram, and works with Friendly-Telegram modules.

## Installation

On a Linux server, as a regular user with sudo:

```bash
bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
```

The installer sets everything up, asks for the API ID and hash ([my.telegram.org](https://my.telegram.org/apps)) and logs in to Telegram. When the userbot prints its banner, press `Ctrl+C`: it keeps running as the `friendly-telegram` service.

Options: `--dir <path>` (install directory, `~/Friendly-Telegram` by default), `--no-service` (no systemd service).

## Docker

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
docker compose build
docker compose run --rm userbot --no-miniapp   # log in, then Ctrl+C
docker compose up -d
```

Logs: `docker compose logs -f`. Stop the container before any `docker compose run`.

## Manual run

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
uv sync --no-dev --extra speedups
uv run --no-dev python -m friendly-telegram
```

Flags: `--setup` (configurator), `--no-miniapp` (no panel), `--no-inline` (no inline bot), `--port N` (panel port). All of them: `--help`.

## Service

```bash
sudo systemctl status friendly-telegram
sudo journalctl -u friendly-telegram -f
sudo systemctl restart friendly-telegram
```

If the session stops working, the service stops and the log says so. Log in again:

```bash
sudo systemctl stop friendly-telegram
cd ~/Friendly-Telegram && uv run --no-dev python -m friendly-telegram   # log in, then Ctrl+C
sudo systemctl start friendly-telegram
```

Never run two copies with the same session: Telegram revokes it.

## Control panel

Open it from the inline bot: the **Panel** menu button, or `/start` → **Control panel**. It shows the status, module menus and settings, and logs, and can restart and update the userbot.

It works over a free Cloudflare tunnel, no domain needed.

Own domain in Docker: put a `.env` next to `docker-compose.yml`, and `docker compose up -d` also starts Caddy with an HTTPS certificate:

```
MINIAPP_URL=https://panel.example.com
COMPOSE_PROFILES=domain
```

Own domain on a server: Caddy or nginx in front of the panel and `"miniapp_url": "https://panel.example.com"` in `config.json`. Examples for both are in the [mini app guide](miniapp.md#panel-address).

## Updating

`.update` in Telegram or the update button in the panel. Your own edits to the code may be lost.

## Security

- Don't share `*.session`, `api_token.txt` and `config-*.json`: they give access to the account and the bot.
- `owner` can run any code. Give it, and install third-party modules, only if you trust them.

## Documentation

- [modules](mods.md): writing modules;
- [inline](inline.md): forms and buttons;
- [packages](packages.md): modules of several files;
- [mini app](miniapp.md): the panel and module pages.

[Русская версия](../ru/README.md)

## License

[GNU AGPLv3](../../LICENSE). A fork, maintained by AtikD, of [GeekTG](https://github.com/GeekTG/Friendly-Telegram), which forks [Friendly-Telegram](https://gitlab.com/friendly-telegram/friendly-telegram).
