#    Friendly Telegram (telegram userbot)
#    Copyright (C) 2026 AtikD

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

# Runtime of the userbot: Python, uv, cloudflared, ffmpeg and git.
#
# The repo (code, .venv, sessions and databases) lives in /app, which
# docker-compose.yml mounts as a named volume. Docker fills the volume from
# the image only when it is created, so later updates come with `.update`
# (git pull + uv sync inside the volume), like on a VPS installed by
# install.sh. Rebuilding the image updates only the tools above: the
# entrypoint is run from /app too, so `.update` brings it. The userbot says
# after `.update` when this file changed and the image needs a rebuild.

ARG PYTHON_VERSION=3.12
ARG UV_VERSION=0.14

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv
FROM cloudflare/cloudflared:latest AS cloudflared

FROM python:${PYTHON_VERSION}-slim

# git: updater and gitpython; ffmpeg: `# scope: ffmpeg`
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /uvx /usr/local/bin/
COPY --from=cloudflared /usr/local/bin/cloudflared /usr/local/bin/cloudflared
# A fallback for a volume without one (an archive build cut it out)
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# The userbot refuses to run as root without --root
ARG UID=1000
RUN useradd --create-home --uid "${UID}" --shell /bin/bash ftg \
    && install -d -o ftg -g ftg /app

# The image's Python is used, uv must not download its own
# FTG_DOCKER: the updater tells when a new Dockerfile needs a rebuild
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    FTG_DOCKER=1 \
    PATH=/app/.venv/bin:$PATH

USER ftg
WORKDIR /app

COPY --chown=ftg:ftg pyproject.toml uv.lock .python-version ./
# cryptg may have no wheel for the platform, then it is built without it
RUN --mount=type=cache,target=/home/ftg/.cache/uv,uid=${UID} \
    uv sync --frozen --inexact --no-dev --extra speedups \
    || uv sync --frozen --inexact --no-dev

COPY --chown=ftg:ftg . .
# The container has no SSH keys, so `.update` pulls over HTTPS. Without .git
# (built from an archive) the first `.update` makes the clone itself
ARG REPO_URL=https://github.com/AtikD/Friendly-Telegram
RUN if [ -d .git ]; then git remote set-url origin "${REPO_URL}"; fi

# Healthy while an account gets answers from Telegram: the userbot touches the
# file every minute (`main._health_beat`). Waiting for a login is unhealthy
HEALTHCHECK --interval=1m --timeout=10s --start-period=3m --retries=3 \
    CMD test -n "$(find /tmp/ftg-healthy -mmin -3 2>/dev/null)"

# The entrypoint of the volume (updated by `.update`), else the image's one
ENTRYPOINT ["bash", "-c", "f=/app/docker-entrypoint.sh; [ -f \"$f\" ] || f=/usr/local/bin/docker-entrypoint.sh; exec bash \"$f\" \"$@\"", "docker-entrypoint"]
