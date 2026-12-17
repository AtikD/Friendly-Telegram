# GeekTG (Friendly-Telegram)

Telegram userbot built on Telethon, designed to run on a Linux VPS. Dependencies are managed by [uv](https://docs.astral.sh/uv/).

## Features

- 📥 Latest Telegram API layers (Telethon 1.45) with reactions, video stickers and other new features
- 🔄 Inline buttons and ⏭ inline galleries for every module (aiogram 3)
- 🗑 Deleted-messages hook for modules (`deleted_watcher`)
- 🎛 Control panel as a Telegram Mini App in the inline bot: status, restart and update, modules, module settings and logs
- 🌐 Full backward compatibility with official FTG modules

## Requirements

- A Linux VPS with `apt`, `dnf` or `pacman` (Debian, Ubuntu, Fedora, Arch, …) and `sudo`
- API ID and hash from [my.telegram.org](https://my.telegram.org/apps), or the default ones (`--default-app`)

Python is not required up front: uv installs a suitable version (3.10+) on its own.

## Installation

Run the installer as a regular user with sudo rights:

```bash
bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
```

The installer:

1. installs `git`, `ffmpeg` and `dialog`, then uv and `cloudflared`;
2. clones the repository into `~/Friendly-Telegram` and runs `uv sync`;
3. runs the first login in the console (API ID/hash, phone, code). Once the userbot has started, press `Ctrl+C`;
4. creates and starts the `friendly-telegram` systemd service.

Installer options: `--dir <path>` sets the install directory and `--no-service` skips creating the systemd service. Any other arguments, such as `--default-app`, are passed to the userbot on the first run.

## Control panel

The panel is a Telegram Mini App inside the userbot's inline bot. Open the chat with the bot and press **Panel** in the menu, or send `/start` to the bot and press **Control panel** in its card.

- Telegram opens mini apps only over HTTPS. The userbot runs `cloudflared` and gets a free `*.trycloudflare.com` address through a Cloudflare quick tunnel, so you don't need a domain or an open port. The address changes on every restart, and the bot updates the menu button by itself.
- The panel server listens on `127.0.0.1` only. Every request carries Telegram's signed `initData`, and only owners of the userbot get access.
- Use `--no-miniapp` to turn the panel off.

## Management

```bash
sudo systemctl status friendly-telegram     # status
sudo journalctl -u friendly-telegram -f     # logs
sudo systemctl restart friendly-telegram    # restart
```

In Telegram, `.update` updates the userbot (`git pull` plus `uv sync` when dependencies changed) and `.restart` restarts it. The panel has the same buttons.

If the Telegram session stops being valid, the service stops with exit code 78 and doesn't restart in a loop, and the journal says what to do. To log in again:

```bash
sudo systemctl stop friendly-telegram
cd ~/Friendly-Telegram && uv run --no-dev python -m friendly-telegram   # log in, then Ctrl+C
sudo systemctl start friendly-telegram
```

## Security

- Sessions (`*.session`, full access to the account), `api_token.txt` and the database (`config-*.json`, contains the bot token) are readable only by the userbot's user. Don't copy them anywhere.
- `owner` can do everything, including running code (`.e`) and loading modules. `sudo` can use most commands but can't change permissions or restore the database. Give `owner` only to people you trust with the server.
- Third-party modules run with full rights of the userbot. Install modules only from sources you trust.

## Manual run

```bash
git clone https://github.com/AtikD/Friendly-Telegram && cd Friendly-Telegram
uv sync --no-dev --extra speedups
uv run --no-dev python -m friendly-telegram
```

For the panel, put a [cloudflared](https://github.com/cloudflare/cloudflared/releases) binary into `PATH` or `~/.local/bin`.

## Documentation

Developer documentation is in the [`docs`](docs) folder: [modules](docs/mods.md), [inline](docs/inline.md) and [control panel (mini app) and module menus](docs/miniapp.md).
