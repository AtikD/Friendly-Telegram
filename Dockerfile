# Runtime of the userbot: Python, uv, cloudflared, ffmpeg and git.
#
# The repo (code, .venv, sessions and databases) lives in /app, which
# docker-compose.yml mounts as a named volume. Docker fills the volume from
# the image only when it is created, so later updates come with `.update`
# (git pull + uv sync inside the volume), like on a VPS installed by
# install.sh. Rebuilding the image updates only the tools above.

ARG PYTHON_VERSION=3.12
ARG UV_VERSION=0.14

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv
FROM cloudflare/cloudflared:latest AS cloudflared

FROM python:${PYTHON_VERSION}-slim

# git: updater and gitpython; dialog: `--setup`; ffmpeg: `# scope: ffmpeg`
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ffmpeg dialog ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /uvx /usr/local/bin/
COPY --from=cloudflared /usr/local/bin/cloudflared /usr/local/bin/cloudflared
# Outside /app, so a rebuilt image brings a new one to an existing volume
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# The userbot refuses to run as root without --root
ARG UID=1000
RUN useradd --create-home --uid "${UID}" --shell /bin/bash ftg \
    && install -d -o ftg -g ftg /app

# The image's Python is used, uv must not download its own
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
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

ENTRYPOINT ["docker-entrypoint.sh"]
