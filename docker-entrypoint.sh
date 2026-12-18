#!/usr/bin/env bash
# Starts the userbot in the container. Arguments go to the userbot.
#
# With a terminal (`docker compose run --rm userbot`) the userbot runs in the
# foreground, so the first login and `--setup` can ask questions. Without one
# it exits with code 78 when a login is needed: then the container waits until
# it is stopped instead of restarting in a loop (systemd's
# RestartPreventExitStatus=78 does the same in install.sh's unit).

set -u

cd /app || exit 1
PYTHON=/app/.venv/bin/python

if [ -t 0 ]; then
	exec "$PYTHON" -m friendly-telegram "$@"
fi

"$PYTHON" -m friendly-telegram "$@" &
pid=$!
# The userbot disconnects its clients and saves the database on SIGTERM
trap 'kill -TERM "$pid" 2>/dev/null' TERM INT
# `wait` returns early when a signal is trapped, so wait until it exits
while :; do
	wait "$pid"
	rc=$?
	kill -0 "$pid" 2>/dev/null || break
done

if [ "$rc" -eq 78 ]; then
	cat >&2 <<'EOF'

Telegram login is needed. Stop the container and log in with a terminal:
    docker compose stop
    docker compose run --rm userbot --no-miniapp
When the userbot has started, press Ctrl+C and start it again:
    docker compose up -d

EOF
	trap 'exit 0' TERM INT
	sleep infinity &
	wait
	exit 0
fi

exit "$rc"
