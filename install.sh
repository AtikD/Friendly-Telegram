#!/usr/bin/env bash

#    Friendly Telegram (telegram userbot)
#    Copyright (C) 2018-2022 The Authors

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.

#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.

#    Modded by GeekTG Team
#    Modified by AtikD, 2026

# Installs the userbot on a Linux VPS:
#   system packages -> uv + cloudflared -> clone -> `uv sync` -> first login
#   (console) -> systemd service
#
# Control panel is a Telegram Mini App in the userbot's inline bot. Its public
# HTTPS url is given by Cloudflare quick tunnel (cloudflared): no domain and
# no open ports are needed, but the url changes on every restart. With an own
# domain the url stays: the installer asks for one, saves it in config.json
# and puts Caddy in front of the panel (it gets the certificate itself).
#
# Usage (as a regular user with sudo, recommended):
#   bash <(curl -Ls https://github.com/AtikD/Friendly-Telegram/raw/master/install.sh)
#
# Options:
#   --dir <path>       install directory (default: ~/Friendly-Telegram)
#   --no-service       don't create systemd service
#   --domain <name>    own domain for the panel, e.g. panel.example.com (its
#                      A record points to this server, ports 80 and 443 open)
#   --no-domain        don't ask for a domain: the panel uses a quick tunnel
#   any other arguments are passed to the userbot on the first run (the login)
#   only: the service starts it without arguments. So --data-root is refused,
#   the service wouldn't find the session made there

set -Eeuo pipefail

REPO_URL="https://github.com/AtikD/Friendly-Telegram"
SERVICE="friendly-telegram"
LOG="$(mktemp -t ftg-install.XXXXXX.log)"

INSTALL_DIR=""
CREATE_SERVICE="yes"
FIRST_RUN_ARGS=()
DOMAIN=""
ASK_DOMAIN="yes"

while [ $# -gt 0 ]; do
	case "$1" in
		--dir)
			[ $# -ge 2 ] || { printf -- '--dir needs a path\n' >&2; exit 1; }
			INSTALL_DIR="$2"; shift 2 ;;
		--no-service) CREATE_SERVICE="no"; shift ;;
		--domain)
			[ $# -ge 2 ] || { printf -- '--domain needs a name\n' >&2; exit 1; }
			DOMAIN="$2"; ASK_DOMAIN="no"; shift 2 ;;
		--no-domain) DOMAIN=""; ASK_DOMAIN="no"; shift ;;
		--data-root|--data-root=*)
			printf -- '--data-root is not supported by the installer: the service starts the userbot without it\n' >&2
			exit 1 ;;
		*) FIRST_RUN_ARGS+=("$1"); shift ;;
	esac
done

info() { printf '\e[1;32m==>\e[0m %s\n' "$*"; }
warn() { printf '\e[1;33m==>\e[0m %s\n' "$*"; }
die() {
	printf '\e[1;31m==>\e[0m %s\n' "$*" >&2
	printf 'Log: %s\n' "$LOG" >&2
	exit 1
}
# `set -e` would otherwise exit silently on a failed quiet command
trap 'die "Installation failed at line $LINENO of install.sh."' ERR
# Run command quietly, keeping its output in the log
quiet() { "$@" >>"$LOG" 2>&1; }

[ "$(uname -s)" = "Linux" ] || die "Only Linux VPS is supported."

# The userbot runs as the user who started installer (even via sudo), not as root
RUN_USER="${SUDO_USER:-$(id -un)}"
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
INSTALL_DIR="${INSTALL_DIR:-$RUN_HOME/Friendly-Telegram}"
# systemd takes only absolute paths (`--dir foo` is relative to here)
INSTALL_DIR="$(realpath -m -- "$INSTALL_DIR")"
case "$INSTALL_DIR" in
	*[\"\\%\$]*) die "The install directory can't have \", \\, % or \$ in its path: systemd reads them in its own way." ;;
esac

if [ "$(id -u)" -eq 0 ]; then
	SUDO=""
elif command -v sudo >/dev/null; then
	SUDO="sudo"
else
	die "Run installer as root or install sudo."
fi

# Run command as the userbot user
as_user() {
	if [ "$(id -un)" = "$RUN_USER" ]; then
		"$@"
	else
		# Different user is possible only when started via sudo, so sudo exists
		sudo -u "$RUN_USER" -H "$@"
	fi
}

ROOT_FLAG=()
if [ "$RUN_USER" = "root" ]; then
	warn "Userbot will run as root. It is safer to install it as a regular user with sudo."
	ROOT_FLAG=(--root)
fi

# `https://panel.example.com/` -> `panel.example.com`; empty if it isn't a
# domain name (an IP can't get a certificate from Let's Encrypt here)
normalize_domain() {
	local name
	name="$(printf '%s' "$1" | tr 'A-Z' 'a-z')"
	name="${name#http://}"
	name="${name#https://}"
	name="${name%%/*}"
	if [[ "$name" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$ ]]; then
		printf '%s' "$name"
	fi
}

if [ -n "$DOMAIN" ]; then
	NAME="$(normalize_domain "$DOMAIN")"
	[ -n "$NAME" ] || die "'$DOMAIN' is not a domain name, e.g. panel.example.com."
	DOMAIN="$NAME"
elif [ "$ASK_DOMAIN" = "yes" ] && [ -t 0 ] &&
	! grep -qs '"miniapp_url"' "$INSTALL_DIR/config.json"; then
	# Asked before the long part, so the rest goes without questions
	printf 'The panel opens at a free Cloudflare address that changes on every restart.\n'
	printf 'An own domain keeps it the same; its A record must point to this server,\n'
	printf 'and ports 80 and 443 must be open. Caddy is installed for HTTPS.\n'
	while :; do
		read -r -p 'Domain for the panel (empty: no domain): ' DOMAIN || DOMAIN=""
		[ -z "$DOMAIN" ] && break
		NAME="$(normalize_domain "$DOMAIN")"
		if [ -n "$NAME" ]; then
			DOMAIN="$NAME"
			break
		fi
		printf "'%s' is not a domain name, e.g. panel.example.com\n" "$DOMAIN"
	done
fi

##############################################################################

# Packages the installer and the userbot can't work without
has_required_packages() {
	command -v git >/dev/null && command -v curl >/dev/null &&
		{ [ -e /etc/ssl/certs/ca-certificates.crt ] || [ -e /etc/pki/tls/certs/ca-bundle.crt ]; }
}

install_packages() {
	if command -v apt-get >/dev/null; then
		quiet $SUDO apt-get update || return 1
		quiet $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y git curl ca-certificates ffmpeg
	elif command -v dnf >/dev/null; then
		quiet $SUDO dnf install -y git curl ca-certificates || return 1
		# ffmpeg is in RPM Fusion on Fedora/RHEL, so it is optional
		quiet $SUDO dnf install -y ffmpeg || warn "ffmpeg not installed: modules with '# scope: ffmpeg' won't load."
	elif command -v pacman >/dev/null; then
		# Not -Sy: refreshing the package lists without upgrading the system
		# is a partial upgrade, which breaks Arch. With old lists the
		# download fails: run `pacman -Syu` and start the installer again
		quiet $SUDO pacman -S --noconfirm --needed git curl ca-certificates ffmpeg
	else
		die "Unsupported distro: apt, dnf or pacman is required."
	fi
}

# The package manager isn't touched when everything is installed: it may be
# broken by unrelated packages (e.g. a half-configured kernel), which would
# stop the installer, though nothing is needed from it
if has_required_packages && command -v ffmpeg >/dev/null; then
	info "System packages are already installed."
else
	info "Installing system packages..."
	if ! install_packages; then
		has_required_packages ||
			die "System packages installation failed. Fix the package manager and re-run the installer."
		warn "Package manager reported errors (see $LOG), but the required packages are installed: continuing."
		KEEP_LOG="yes"
	fi
fi

##############################################################################

# uv and cloudflared go here. uv may also come from elsewhere (e.g. a
# system-wide /usr/local/bin/uv), but cloudflared always lives here: the
# user can't write to system directories.
LOCAL_BIN="$RUN_HOME/.local/bin"
UV_DIR="$LOCAL_BIN"
UV="$UV_DIR/uv"
if [ ! -x "$UV" ]; then
	if command -v uv >/dev/null && [ "$(id -un)" = "$RUN_USER" ]; then
		UV="$(command -v uv)"
		UV_DIR="$(dirname "$UV")"
	else
		info "Installing uv..."
		as_user sh -c 'curl -LsSf https://astral.sh/uv/install.sh | sh' >>"$LOG" 2>&1 ||
			die "uv installation failed."
	fi
fi
[ -x "$UV" ] || die "uv not found at $UV."

# cloudflared gives the mini app panel a public HTTPS url (quick tunnel)
CLOUDFLARED="$LOCAL_BIN/cloudflared"
if ! command -v cloudflared >/dev/null && [ ! -x "$CLOUDFLARED" ]; then
	case "$(uname -m)" in
		x86_64 | amd64) CF_ARCH="amd64" ;;
		aarch64 | arm64) CF_ARCH="arm64" ;;
		armv7l | armv6l) CF_ARCH="arm" ;;
		i386 | i686) CF_ARCH="386" ;;
		*) CF_ARCH="" ;;
	esac

	if [ -n "$CF_ARCH" ]; then
		info "Installing cloudflared..."
		as_user mkdir -p "$LOCAL_BIN"
		if quiet as_user curl -fLso "$CLOUDFLARED.tmp" \
			"https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$CF_ARCH"; then
			as_user chmod +x "$CLOUDFLARED.tmp"
			as_user mv "$CLOUDFLARED.tmp" "$CLOUDFLARED"
		else
			as_user rm -f "$CLOUDFLARED.tmp"
			warn "cloudflared download failed: the panel won't have a public url."
		fi
	else
		warn "No cloudflared build for $(uname -m): the panel won't have a public url."
	fi
fi

##############################################################################

if [ -d "$INSTALL_DIR/.git" ]; then
	info "Updating existing installation in $INSTALL_DIR..."
	quiet as_user git -C "$INSTALL_DIR" pull --ff-only || die "git pull failed."
else
	[ -e "$INSTALL_DIR" ] && die "$INSTALL_DIR exists and is not a git clone."
	info "Cloning $REPO_URL into $INSTALL_DIR..."
	quiet as_user git clone "$REPO_URL" "$INSTALL_DIR" || die "Clone failed."
fi

info "Installing dependencies (uv also installs suitable Python)..."
# cryptg speeds up Telethon a lot, but may have no wheel for rare platforms.
# --inexact keeps packages installed by modules (`# requires:`), otherwise
# every re-run of the installer would remove them, like the updater does.
(cd "$INSTALL_DIR" && quiet as_user "$UV" sync --frozen --inexact --no-dev --extra speedups) ||
	(cd "$INSTALL_DIR" && quiet as_user "$UV" sync --frozen --inexact --no-dev) ||
	die "Dependencies installation failed."

PYTHON="$INSTALL_DIR/.venv/bin/python"

##############################################################################

# Own domain: config.json gets `miniapp_url` and a fixed `port`, Caddy proxies
# the domain to that port and gets the certificate. An existing web server's
# config isn't touched (except Caddy's, which only gets a block appended):
# then the installer prints what to add.
PANEL_PORT=""
CADDYFILE="/etc/caddy/Caddyfile"

save_domain_config() {
	# The port that is there stays: a proxy may already point to it
	(cd "$INSTALL_DIR" && as_user "$PYTHON" - "https://$DOMAIN" <<'PY'
import json, os, random, socket, sys

try:
    with open("config.json", encoding="utf-8") as f:
        config = json.load(f)
    if not isinstance(config, dict):
        config = {}
except (OSError, ValueError):
    config = {}


def busy(port):
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


port = config.get("port")
if not isinstance(port, int):
    port = random.randint(20000, 60000)
    while busy(port):
        port = random.randint(20000, 60000)
config.update(miniapp_url=sys.argv[1], port=port)
with open("config.json.tmp", "w", encoding="utf-8") as f:
    json.dump(config, f, indent=4)
os.chmod("config.json.tmp", 0o600)
os.replace("config.json.tmp", "config.json")
print(port)
PY
	)
}

install_caddy() {
	if command -v apt-get >/dev/null; then
		quiet $SUDO apt-get update
		quiet $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y caddy
	elif command -v dnf >/dev/null; then
		quiet $SUDO dnf install -y caddy
	elif command -v pacman >/dev/null; then
		quiet $SUDO pacman -S --noconfirm --needed caddy
	else
		return 1
	fi
}

# Something already serves 80 or 443 (nginx, Apache, another Caddy setup)
web_ports_busy() {
	command -v ss >/dev/null && ss -Hltn 'sport = :80 or sport = :443' 2>/dev/null | grep -q .
}

print_proxy_hint() {
	warn "Point $DOMAIN to the panel in your web server: HTTPS proxy to http://127.0.0.1:$PANEL_PORT"
	printf '    Caddy (%s):\n        %s {\n            reverse_proxy 127.0.0.1:%s\n        }\n' \
		"$CADDYFILE" "$DOMAIN" "$PANEL_PORT"
	printf '    nginx: proxy_pass http://127.0.0.1:%s; then sudo certbot --nginx -d %s\n' \
		"$PANEL_PORT" "$DOMAIN"
}

setup_caddy() {
	if grep -qsE "^[[:space:]]*(https?://)?${DOMAIN//./\\.}([[:space:]:,{]|$)" "$CADDYFILE"; then
		info "Caddy already serves $DOMAIN."
		return 0
	fi

	local backup="$CADDYFILE.bak-$(date +%Y%m%d%H%M%S)"
	[ -e "$CADDYFILE" ] && $SUDO cp -p "$CADDYFILE" "$backup"
	local block
	block="$(printf '%s {\n\treverse_proxy 127.0.0.1:%s\n}\n' "$DOMAIN" "$PANEL_PORT")"
	if [ ! -s "$CADDYFILE" ] || grep -q '/usr/share/caddy' "$CADDYFILE"; then
		# The package's welcome page on :80 only: replaced, the backup stays
		printf '%s\n' "$block" | $SUDO tee "$CADDYFILE" >/dev/null
	else
		printf '\n%s\n' "$block" | $SUDO tee -a "$CADDYFILE" >/dev/null
	fi

	if ! quiet $SUDO caddy validate --config "$CADDYFILE" --adapter caddyfile; then
		[ -e "$backup" ] && $SUDO cp -p "$backup" "$CADDYFILE"
		warn "Caddy didn't accept the new $CADDYFILE (see $LOG), the old one is back."
		KEEP_LOG="yes"
		return 1
	fi

	if [ -d /run/systemd/system ]; then
		quiet $SUDO systemctl enable caddy
		# reload keeps the other sites up; a stopped Caddy needs a start
		quiet $SUDO systemctl reload-or-restart caddy || {
			warn "Caddy didn't start: sudo journalctl -u caddy"
			return 1
		}
	else
		warn "systemd is not running here: start Caddy yourself (caddy run --config $CADDYFILE)."
		return 0
	fi
	info "Caddy serves https://$DOMAIN (the certificate comes on the first request)."
}

if [ -n "$DOMAIN" ]; then
	info "Setting up the panel at https://$DOMAIN..."
	PANEL_PORT="$(save_domain_config)" || die "Can't write $INSTALL_DIR/config.json."
	if command -v caddy >/dev/null; then
		setup_caddy || print_proxy_hint
	elif web_ports_busy || command -v nginx >/dev/null; then
		print_proxy_hint
	elif install_caddy && command -v caddy >/dev/null; then
		setup_caddy || print_proxy_hint
	else
		warn "Caddy couldn't be installed from the package manager (see $LOG)."
		KEEP_LOG="yes"
		print_proxy_hint
	fi
	printf '    DNS: the A record of %s must point to this server, ports 80 and 443 open.\n' "$DOMAIN"
fi

##############################################################################

# /run/systemd/system exists only when systemd is running: the systemctl
# binary alone (WSL, containers) can't create a service
if [ "$CREATE_SERVICE" = "yes" ] && command -v systemctl >/dev/null && [ ! -d /run/systemd/system ]; then
	warn "systemd is not running here: the service is not created."
	CREATE_SERVICE="no"
fi

if [ "$CREATE_SERVICE" = "yes" ] && command -v systemctl >/dev/null; then
	info "Creating systemd service $SERVICE..."
	# PATH contains uv (the updater installs new dependencies with it)
	# and cloudflared (the mini app tunnel).
	UNIT_PATH="$LOCAL_BIN"
	if [ "$UV_DIR" != "$LOCAL_BIN" ]; then
		UNIT_PATH="$UNIT_PATH:$UV_DIR"
	fi
	$SUDO tee "/etc/systemd/system/$SERVICE.service" >/dev/null <<EOF
[Unit]
Description=Friendly-Telegram userbot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$INSTALL_DIR
Environment="PATH=$UNIT_PATH:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
Environment=PYTHONUNBUFFERED=1
ExecStart="$PYTHON" -m friendly-telegram ${ROOT_FLAG[*]}
Restart=always
RestartSec=10
# 78 = login is needed (no terminal to ask for it), 76 = stopped by
# .cleanbots (another userbot runs on the account): don't restart
RestartPreventExitStatus=76 78
# Sessions, api_token.txt and the database are private to the user
UMask=0077
# Hardening: the userbot writes only to its directory and ~/.local
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF
	quiet $SUDO systemctl daemon-reload
	HAS_SERVICE="yes"
else
	HAS_SERVICE="no"
fi

##############################################################################

if compgen -G "$INSTALL_DIR/friendly-telegram*.session" >/dev/null; then
	info "Session already exists, skipping login."
else
	[ "$HAS_SERVICE" = "yes" ] && quiet $SUDO systemctl stop "$SERVICE" || true

	info "First run: log in to Telegram."
	info "When the userbot has started (you see its banner), press Ctrl+C to continue."
	# Keep the installer alive on Ctrl+C: it stops only the userbot
	trap 'true' INT
	(cd "$INSTALL_DIR" && as_user "$PYTHON" -m friendly-telegram --no-miniapp "${ROOT_FLAG[@]}" "${FIRST_RUN_ARGS[@]}") || true
	trap - INT

	compgen -G "$INSTALL_DIR/friendly-telegram*.session" >/dev/null ||
		die "Login was not completed. Re-run the installer to try again."
fi

# Secrets from older installations may be world-readable: a session gives
# full access to the Telegram account, the database holds the bot token
for secret in "$INSTALL_DIR"/friendly-telegram*.session "$INSTALL_DIR"/config-*.json \
	"$INSTALL_DIR"/api_token.txt "$INSTALL_DIR"/config.json; do
	if [ -e "$secret" ]; then
		as_user chmod 600 "$secret"
	fi
done

if [ "$HAS_SERVICE" = "yes" ]; then
	quiet $SUDO systemctl enable "$SERVICE"
	quiet $SUDO systemctl restart "$SERVICE"
	info "Done! Userbot is running as systemd service '$SERVICE'."
	printf '    panel:   open the chat with your inline bot and press the Panel button\n'
	printf '    status:  sudo systemctl status %s\n' "$SERVICE"
	printf '    logs:    sudo journalctl -u %s -f\n' "$SERVICE"
	printf '    restart: sudo systemctl restart %s\n' "$SERVICE"
else
	info "Done! Start the userbot with:"
	printf '    cd %s && %s run --no-dev python -m friendly-telegram\n' "$INSTALL_DIR" "$UV"
fi

if [ "${KEEP_LOG:-no}" = "yes" ]; then
	printf 'Package manager errors are kept in %s\n' "$LOG"
else
	rm -f "$LOG"
fi
