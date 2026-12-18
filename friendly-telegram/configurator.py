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

"""Console dialog that asks for the API id and hash on the first start.
Everything else is set up in the mini app panel"""

import locale
import os
import string
import sys

from dialog import Dialog, ExecutableNotFound

from . import utils


def _safe_input(*args, **kwargs):
    """`input()`, where Ctrl+C and the end of the input mean "cancel" (`None`)"""
    try:
        return input(*args, **kwargs)
    except (KeyboardInterrupt, EOFError):
        print()
        return None


class TDialog:
    """The part of dialog.Dialog used here, without external dependencies"""

    OK = True
    NOT_OK = False

    def __init__(self):
        self._title = ""

    def inputbox(self, query):
        """Get a text input of the query"""

        print(self._title)
        print()
        print()
        print(query)
        print()
        inp = _safe_input("Please enter your response, or type nothing to cancel: ")
        if inp == "" or inp is None:
            return self.NOT_OK, "Cancelled"
        return self.OK, inp

    def msgbox(self, msg):
        """Print some info"""

        print(self._title)
        print()
        print()
        print(msg)
        return self.OK

    def set_background_title(self, title):
        """Set the internal variable"""
        self._title = title


if sys.stdout.isatty():
    try:
        DIALOG = Dialog(dialog="dialog", autowidgetsize=True)
        locale.setlocale(locale.LC_ALL, "")
    except (ExecutableNotFound, locale.Error):
        # Fall back to a terminal based configurator.
        DIALOG = TDialog()
else:
    DIALOG = TDialog()


def run(data_root):
    """Ask for the API id and hash and save them to `api_token.txt`.
    Returns True if saved, False if they were wrong (asked again), None if
    cancelled"""
    DIALOG.set_background_title("Userbot Configuration")
    return api_config(data_root)


def api_config(data_root):
    """Request API config from user and set"""
    code, hash_value = DIALOG.inputbox("Enter your API Hash")
    if code != DIALOG.OK:
        return None

    if len(hash_value) != 32 or any(it not in string.hexdigits for it in hash_value):
        DIALOG.msgbox("Invalid hash")
        return False

    code, id_value = DIALOG.inputbox("Enter your API ID")
    if code != DIALOG.OK:
        return None
    if not id_value or any(it not in string.digits for it in id_value):
        DIALOG.msgbox("Invalid ID")
        return False

    with open(
        os.path.join(data_root or os.path.dirname(utils.get_base_dir()), "api_token.txt"),
        "w",
    ) as file:
        file.write(id_value + "\n" + hash_value)

    DIALOG.msgbox("API Token and ID set.")
    return True
