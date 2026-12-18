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

# flake8: noqa: T001

"""Asks for the API id and hash in the console on the first start.
Everything else is set up in the mini app panel"""

import os
import string

from . import utils


def _safe_input(prompt):
    """`input()`, where Ctrl+C, the end of the input and an empty answer mean
    "cancel" (`None`)"""
    try:
        return input(prompt).strip() or None
    except (KeyboardInterrupt, EOFError):
        print()
        return None


def run(data_root):
    """Ask for the API id and hash and save them to `api_token.txt`.
    Returns True if saved, False if they were wrong (asked again), None if
    cancelled"""
    print()
    print("Userbot configuration: the API id and hash of your Telegram app,")
    print("from https://my.telegram.org/apps (an empty answer cancels)")
    print()

    hash_value = _safe_input("API hash: ")
    if hash_value is None:
        return None

    if len(hash_value) != 32 or any(it not in string.hexdigits for it in hash_value):
        print("Invalid hash: it is 32 hex characters")
        return False

    id_value = _safe_input("API ID: ")
    if id_value is None:
        return None

    if any(it not in string.digits for it in id_value):
        print("Invalid ID: it is a number")
        return False

    with open(
        os.path.join(data_root or os.path.dirname(utils.get_base_dir()), "api_token.txt"),
        "w",
    ) as file:
        file.write(id_value + "\n" + hash_value)

    print("API ID and hash are saved")
    return True
