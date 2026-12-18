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

"""Initial entrypoint"""

import sys
import os

# Sessions (full access to the account), api_token.txt and the database
# (bot token) must not be readable by other users of the server
if os.name == "posix":
    os.umask(0o077)

# A private or missing repo makes git ask for a login. Nobody can answer it
# (no TTY in a service or a container), so fail at once with a clear error
os.environ.setdefault("GIT_TERMINAL_PROMPT", "0")

# By the uid: a user without a passwd entry (a container) has no name
if os.name == "posix" and os.geteuid() == 0 and "--root" not in sys.argv:
    print("!" * 30)
    print("NEVER EVER RUN USERBOT FROM ROOT")
    print("THIS IS THE THREAT FOR NOT ONLY YOUR DATA, ")
    print("BUT ALSO FOR YOUR DEVICE ITSELF!")
    print("!" * 30)
    print()
    print("TYPE force_insecure TO IGNORE THIS WARNING")
    print("TYPE ANYTHING ELSE TO EXIT:")
    try:
        answer = input("> ")
    except EOFError:  # no terminal (a service): nobody can type it
        answer = ""
    if answer.lower() != "force_insecure":
        sys.exit(1)

if sys.version_info < (3, 10, 0):
    print("Error: you must use at least Python version 3.10.0")  # pragma: no cover
    sys.exit(1)
elif __package__ != "friendly-telegram":  # In case they did python __main__.py
    print(
        "Error: you cannot run this as a script; you must execute as a package"
    )  # pragma: no cover
    sys.exit(1)
else:
    from . import log

    log.init()
    try:
        from . import main
    except ModuleNotFoundError as e:  # pragma: no cover
        print(
            f"Error: dependency is missing ({e.name}).\n"
            "Install dependencies with uv and start the userbot through it:\n"
            "    uv sync --frozen --inexact --no-dev --extra speedups\n"
            "    uv run --no-dev python -m friendly-telegram"
        )
        sys.exit(1)

    if __name__ == "__main__":
        main.main()  # Execute main function
