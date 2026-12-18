# GeekTG (Friendly-Telegram)

A Telegram userbot: it runs as your own account, not as a bot, and its commands and features come from modules. It is built on Telethon, has an inline bot (aiogram 3) for buttons and a control panel, stays compatible with official Friendly-Telegram modules, and runs on a Linux VPS. Dependencies are managed by [uv](https://docs.astral.sh/uv/).

## Requirements

- A Linux VPS with `apt`, `dnf` or `pacman` (Debian, Ubuntu, Fedora, Arch, …) and `sudo`, or with Docker
- API ID and hash from [my.telegram.org](https://my.telegram.org/apps), or the built-in ones (`--default-app`)

Python doesn't have to be installed: uv installs the version from `.python-version` (3.12).

## Installation

Run the installer as a regular user with sudo rights:

```bash
bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
```

The installer:

1. installs `git`, `curl`, `ca-certificates`, `ffmpeg` and `dialog` (skipped if they are already there; on Fedora `ffmpeg` is optional);
2. installs uv and the `cloudflared` binary into `~/.local/bin`;
3. clones the repository into `~/Friendly-Telegram` (or runs `git pull` in an existing clone) and runs `uv sync --frozen --inexact --no-dev --extra speedups`;
4. creates the `friendly-telegram` systemd service;
5. if there is no session yet, runs the first login in the console: API ID and hash, phone number, code. When the userbot has started and printed its banner, press `Ctrl+C`;
6. makes sessions, databases and `api_token.txt` readable only by your user, then enables and starts the service.

Options: `--dir <path>` sets the install directory, `--no-service` skips the systemd service. Any other arguments, such as `--default-app`, are passed to the userbot on the first run.

## Manual run

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
uv sync --no-dev --extra speedups
uv run --no-dev python -m friendly-telegram
```

The first start asks for the API ID and hash and logs in to Telegram in the console. Useful flags:

- `--setup` opens the console configurator;
- `--no-miniapp` starts without the control panel, `--no-inline` without the inline bot;
- `--port N` sets the panel's local port (saved in `config.json`);
- `--phone`, `--data-root DIR`, `--proxy-host`/`--proxy-port`/`--proxy-secret` (MTProto proxy).

`uv run python -m friendly-telegram --help` lists all of them. The userbot refuses to run as root unless you confirm it or pass `--root`.

## Service

```bash
sudo systemctl status friendly-telegram     # status
sudo journalctl -u friendly-telegram -f     # logs
sudo systemctl restart friendly-telegram    # restart
```

The service runs `.venv/bin/python -m friendly-telegram` from the install directory and restarts it after a crash. A login can't happen without a terminal, so if the API ID and hash or the session are missing or no longer valid, the userbot exits with code 78, the service doesn't restart it (`RestartPreventExitStatus=78`), and the journal says what to do. To log in again:

```bash
sudo systemctl stop friendly-telegram
cd ~/Friendly-Telegram && uv run --no-dev python -m friendly-telegram   # log in, then Ctrl+C
sudo systemctl start friendly-telegram
```

Don't run a second copy with the same session while the service is running: Telegram revokes a session used from two places at once.

## Docker

Instead of the installer, the userbot can run in Docker (with Compose):

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
docker compose build
docker compose run --rm userbot --no-miniapp   # first login, then Ctrl+C
docker compose up -d
```

The image has Python, uv, `cloudflared`, `ffmpeg`, `git` and `dialog`, and runs the userbot as a regular user. The repository with its `.venv`, sessions and databases lives in the `data` volume, which Docker fills from the image when it is created. So the code is updated with `.update` or the panel, as on a VPS, and `docker compose build` after `git pull` updates only the tools in the image.

```bash
docker compose logs -f                       # logs
docker compose restart                       # restart
docker compose run --rm userbot --setup      # console configurator (stop the container first)
```

If a login is needed, the container prints what to do and waits instead of restarting. To log in again, run `docker compose stop`, then `docker compose run --rm userbot --no-miniapp` and `docker compose up -d`. Always stop the container before `docker compose run`: the same session must not run twice.

## Control panel

The panel is a Telegram Mini App in the userbot's inline bot. It has tabs for status (restart and update), module menus, modules with their settings, and logs. To open it, press **Panel** in the bot's menu or send `/start` to the bot and press **Control panel**.

Telegram opens mini apps only over HTTPS. By default the userbot runs `cloudflared` (from `PATH` or `~/.local/bin`) and gets a free `*.trycloudflare.com` address from a Cloudflare quick tunnel, so no domain or open port is needed. The address changes on every restart, and the bot updates its menu button by itself.

To use your own domain instead, set up an HTTPS reverse proxy (for example, nginx) to `127.0.0.1:<port>` and add the address to `config.json` in the install directory, next to the `port` key:

```json
"miniapp_url": "https://panel.example.com"
```

After a restart `cloudflared` isn't started and the address stays the same.

The panel server listens only on `127.0.0.1`. Every request carries Telegram's signed `initData`, and only the userbot's owners get access.

## Updating

Send `.update` in Telegram, or press the update button on the panel's Status tab. It runs `git pull` and, if `pyproject.toml` or `uv.lock` changed, `uv sync`, then restarts the userbot. If `git pull` fails, local changes to tracked files are discarded (`git reset --hard HEAD`) and the pull is retried. `.restart` only restarts.

## Security

- Sessions (`*.session`, full access to the account), `api_token.txt` and the databases (`config-*.json`, they hold the bot token) are readable only by the userbot's user. Don't copy them anywhere.
- `owner` can do everything, including running code (`.e`) and loading modules. `sudo` can use most commands but can't change permissions or restore the database. Give `owner` only to people you trust with the server.
- Third-party modules run with the userbot's full rights. Install modules only from sources you trust.

## Documentation

Developer guides:

- [modules](mods.md): module API, `utils`, database, translations;
- [inline](inline.md): inline forms and galleries;
- [packages](packages.md): modules of several files;
- [mini app](miniapp.md): the control panel and module menus.

They are also available [in Russian](../ru/README.md).

## License

[GNU AGPLv3](../../LICENSE). This is a modified fork, maintained by AtikD, of [GeekTG](https://github.com/GeekTG/Friendly-Telegram) (GeekTG Team), itself a fork of [Friendly-Telegram](https://gitlab.com/friendly-telegram/friendly-telegram) by The Authors. Files that came from them keep their original license headers; changed ones also carry a `Modified by AtikD` line.
