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

"""Checks of the Windows code paths, run by CI on windows-latest:
`uv run python .github/windows_check.py` from the repo root"""

import asyncio
import importlib
import os
import subprocess
import sys
import time

sys.path.insert(0, os.getcwd())
loader = importlib.import_module("friendly-telegram.loader")
main = importlib.import_module("friendly-telegram.main")

failed = []


def check(name, condition):
    print(("OK  " if condition else "FAIL"), name, flush=True)
    if not condition:
        failed.append(name)


def sleeper(seconds=60):
    return subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({seconds})"])


# The pid check must not kill the process (os.kill(pid, 0) does on Windows)
proc = sleeper()
time.sleep(1)
check("running process is alive", loader._pid_alive(proc.pid))
time.sleep(1)
check("the check doesn't kill it", proc.poll() is None)
proc.kill()
proc.wait()
check("exited process is dead", not loader._pid_alive(proc.pid))
check("own process is alive", loader._pid_alive(os.getpid()))
check("process of another user is alive", loader._pid_alive(4))  # System

# Restart under run.ps1 exits with EXIT_RESTART instead of os.execl
code = subprocess.run(
    [
        sys.executable,
        "-c",
        "import importlib, sys; sys.path.insert(0, '.');"
        "importlib.import_module('friendly-telegram.modules.updater').restart()",
    ],
    env={**os.environ, "FTG_LAUNCHER_PID": str(os.getpid())},
).returncode
check(f"restart under the launcher exits with {main.EXIT_RESTART} (got {code})", code == main.EXIT_RESTART)


# The userbot stops when the launcher is gone
class Client:
    disconnected = False

    async def disconnect(self):
        self.disconnected = True


async def watch():
    launcher = sleeper(3)
    os.environ["FTG_LAUNCHER_PID"] = str(launcher.pid)
    client = Client()
    task = main.install_stop_handlers(asyncio.get_running_loop(), [client])
    try:
        await asyncio.wait_for(task, 15)
    except asyncio.TimeoutError:
        pass
    await asyncio.sleep(0.1)
    del os.environ["FTG_LAUNCHER_PID"]
    launcher.wait()
    return client.disconnected


check("clients disconnect when the launcher exits", asyncio.run(watch()))

# run.ps1 starts the userbot with `< NUL`: isatty() is True for NUL, but no
# one can answer there, so the userbot must not ask (exit 78 instead)
probe = "import importlib; print(importlib.import_module('friendly-telegram.main').has_console())"
with open(os.devnull) as nul:
    out = subprocess.run([sys.executable, "-c", probe], stdin=nul, capture_output=True, text=True)
check(f"NUL is not a console (got {out.stdout.strip() or out.stderr.strip()[-200:]})", out.stdout.strip() == "False")

if failed:
    sys.exit(f"Failed: {failed}")
print("ALL OK")
