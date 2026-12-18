# GeekTG (Friendly-Telegram)

A Telegram userbot: it runs as your account, and its commands come from modules. It has an inline bot for buttons and a control panel inside Telegram, and works with Friendly-Telegram modules.

## Installation

The main way is Docker. There are also installers for a Linux server (a systemd service) and for Windows. Any of them needs an API ID and hash from [my.telegram.org](https://my.telegram.org/apps).

## Docker

Docker and Docker Compose are required.

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
docker compose build
docker compose run --rm userbot --no-miniapp   # log in, then Ctrl+C
docker compose up -d
```

Logs: `docker compose logs -f`. Stop the container before any `docker compose run`. `docker compose ps` shows `healthy` while the userbot gets answers from Telegram, and `unhealthy` if it hangs, lost the connection or waits for a login.

Update with `.update`, like with the other ways to install. Rebuild the image only when the userbot says so after `.update`: that happens when the tools in the image change (Python, uv, cloudflared).

Own domain for the panel (the address stays the same across restarts): before `docker compose up -d`, create `.env` next to `docker-compose.yml`. Compose starts Caddy, which gets the certificate itself. The domain's A record must point to the server, and ports 80 and 443 must be open. If the server already has nginx, see [the panel](miniapp.md#panel-address).

```
MINIAPP_URL=https://panel.example.com
COMPOSE_PROFILES=domain
```

## Linux server

As a regular user with sudo:

```bash
bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
```

The installer sets everything up, asks for a domain for the panel and for the API ID and hash, and logs in to Telegram. When the userbot prints its banner, press `Ctrl+C`: it keeps running as the `friendly-telegram` service.

The domain is optional. Without it the panel opens at a free Cloudflare address that changes on every restart. With your own domain the address stays the same: the installer sets up Caddy, which gets the certificate itself. The domain's A record must point to the server, and ports 80 and 443 must be open.

Options: `--dir <path>` (install directory, `~/Friendly-Telegram` by default), `--no-service` (no systemd service), `--domain <name>` (the panel's domain, without the question), `--no-domain` (no domain and no question).

## Windows

In PowerShell, as a regular user:

```powershell
irm https://github.com/AtikD/Friendly-Telegram/raw/master/install.ps1 | iex
```

The installer sets up Git (with winget), uv and cloudflared, and opens a window to log in to Telegram. When the userbot prints its banner there, close the window: the userbot keeps running as the `Friendly-Telegram` scheduled task, which also starts it when you log on to Windows.

```powershell
Get-Content -Wait ~\Friendly-Telegram\userbot.log   # logs
Stop-ScheduledTask Friendly-Telegram                # stop
Start-ScheduledTask Friendly-Telegram               # start
```

To log in again, stop the task, run `powershell -ExecutionPolicy Bypass -File run.ps1` in `~\Friendly-Telegram`, log in, press `Ctrl+C` and start the task. Options: `-Dir <path>` (install directory), `-NoTask` (no scheduled task); to pass them, run `& ([scriptblock]::Create((irm https://github.com/AtikD/Friendly-Telegram/raw/master/install.ps1))) -NoTask`.

## Manual run

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
uv sync --no-dev --extra speedups
uv run --no-dev python -m friendly-telegram
```

Flags: `--no-miniapp` (no panel), `--no-inline` (no inline bot; the panel is opened from it, so there is no panel either), `--port N` (panel port), `--data-root DIR` (where sessions and `api_token.txt` are; databases and `config.json` stay in the userbot's folder). All of them: `--help`.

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

For your own domain: on a server, Caddy or nginx in front of the panel and `"miniapp_url"` in `config.json`; in Docker, a `.env` file that either starts a Caddy container or lets the host's nginx proxy to the panel. Examples are in the [mini app guide](miniapp.md#panel-address).

## Security

- Don't share `*.session`, `api_token.txt` and `config-*.json`: they give access to the account and the bot.
- `owner` can run any code. Give it, and install third-party modules, only if you trust them.

## Documentation

- [modules](mods.md): writing modules;
- [inline](inline.md): forms and buttons;
- [packages](packages.md): modules of several files;
- [mini app](miniapp.md): the panel and module pages.

## License

[GNU AGPLv3](../../LICENSE). A fork, maintained by AtikD, of [GeekTG](https://github.com/GeekTG/Friendly-Telegram), which forks [Friendly-Telegram](https://gitlab.com/friendly-telegram/friendly-telegram).
