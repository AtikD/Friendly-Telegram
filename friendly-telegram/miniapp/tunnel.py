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

"""Cloudflare quick tunnel: public HTTPS url for the mini app without domain

Telegram opens mini apps only via HTTPS with valid certificate. `cloudflared`
quick tunnel gives random `https://*.trycloudflare.com` url, which proxies to
the local mini app server. The url changes every time cloudflared restarts,
so every new url is passed to `on_url` callback (it updates bot menu buttons).
"""

import asyncio
import atexit
import logging
import os
import re
import shutil

logger = logging.getLogger(__name__)

# Url of the tunnel. `api.trycloudflare.com` is the service which creates
# quick tunnels: cloudflared prints it in errors like
# `failed to request quick Tunnel: Post "https://api.trycloudflare.com/tunnel"`
URL_RE = re.compile(r"https://(?!api\.)[-a-z0-9]+\.trycloudflare\.com")

# Running cloudflared processes. Restart of the userbot replaces the process
# with `os.execl`, which doesn't kill children, so they are killed explicitly
_processes = set()


def find_cloudflared():
    """Path to cloudflared binary: in PATH or in ~/.local/bin (install.sh and
    install.ps1 put it there)"""
    if path := shutil.which("cloudflared"):
        return path

    local = os.path.expanduser("~/.local/bin/cloudflared" + (".exe" if os.name == "nt" else ""))
    return local if os.access(local, os.X_OK) else None


def kill_all():
    """Kill all running cloudflared processes (sync, safe to call before exec)"""
    for proc in list(_processes):
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass

    _processes.clear()


# On normal exit too (Ctrl+C, systemd stop without killing the whole cgroup)
atexit.register(kill_all)


class OwnUrl:
    """Own domain instead of a quick tunnel (`miniapp_url` in config.json):
    a reverse proxy already serves this url from the local port, so there is
    nothing to run. `register()` sets it in the menu button of each bot"""

    def __init__(self, url):
        self.url = url.rstrip("/")

    def start(self):
        logger.info(f"Mini app url: {self.url}")

    async def stop(self):
        pass


class CloudflareTunnel:
    def __init__(self, port, on_url, binary=None):
        self.port = port
        self.on_url = on_url
        self.binary = binary or find_cloudflared()
        self.url = None
        self._task = None
        self._proc = None
        # Running `on_url` calls: the loop keeps only weak references to tasks
        self._url_tasks = set()

    def _spawn_on_url(self, url):
        task = asyncio.ensure_future(self.on_url(url))
        self._url_tasks.add(task)

        def done(task):
            self._url_tasks.discard(task)
            if not task.cancelled() and task.exception() is not None:
                logger.error("Can't apply new mini app url", exc_info=task.exception())

        task.add_done_callback(done)

    @property
    def available(self):
        return self.binary is not None

    def start(self):
        if not self.available:
            logger.warning(
                "cloudflared is not installed, mini app has no public url. "
                "Re-run the installer or put cloudflared binary to ~/.local/bin"
            )
            return

        self._task = asyncio.ensure_future(self._supervise())

    async def stop(self):
        if self._task is not None:
            self._task.cancel()

        if self._proc is not None and self._proc.returncode is None:
            self._proc.kill()
            await self._proc.wait()
            _processes.discard(self._proc)

    async def _supervise(self):
        """Keep cloudflared running, restarting it with backoff"""
        delay = 5
        while True:
            started = asyncio.get_running_loop().time()
            try:
                await self._run_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("cloudflared failed")

            self.url = None
            # Reset backoff if tunnel worked for a while
            if asyncio.get_running_loop().time() - started > 60:
                delay = 5

            # Warn only when really restarting: on `systemctl stop` systemd
            # terminates cloudflared together with the userbot, and the
            # process is gone before this pause ends
            code = self._proc.returncode if self._proc is not None else None
            logger.debug(f"cloudflared exited with code {code}, restarting in {delay}s")
            await asyncio.sleep(delay)
            logger.warning(f"cloudflared exited (code {code}), restarting it after a {delay}s pause")
            delay = min(delay * 2, 300)

    async def _run_once(self):
        self._proc = await asyncio.create_subprocess_exec(
            self.binary,
            "tunnel",
            "--no-autoupdate",
            "--url",
            f"http://127.0.0.1:{self.port}",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _processes.add(self._proc)

        try:
            # cloudflared prints the url (and all other logs) to stderr
            async for raw in self._proc.stderr:
                line = raw.decode(errors="replace").rstrip()
                logger.debug(f"cloudflared: {line}")

                if (match := URL_RE.search(line)) and match[0] != self.url:
                    self.url = match[0]
                    logger.info(f"Mini app url: {self.url}")
                    # Not awaited here: a slow Bot API would stop the reading
                    # of stderr, and cloudflared blocks on a full pipe
                    self._spawn_on_url(self.url)

            await self._proc.wait()
        finally:
            if self._proc.returncode is None:
                self._proc.kill()
                await self._proc.wait()

            _processes.discard(self._proc)
