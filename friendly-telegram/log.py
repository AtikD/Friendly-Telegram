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

import logging
import os
import sys

_formatter = logging.Formatter

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
MAGENTA = "\033[35m"
CYAN = "\033[36m"

LEVEL_COLORS = {
    logging.DEBUG: DIM,
    logging.INFO: GREEN,
    logging.WARNING: YELLOW,
    logging.ERROR: RED,
    logging.CRITICAL: BOLD + RED,
}


def use_color(stream=None) -> bool:
    """Whether `stream` is a terminal which shows colors.
    Honours https://no-color.org and FORCE_COLOR"""
    if os.environ.get("NO_COLOR"):
        return False

    if os.environ.get("FORCE_COLOR"):
        return True

    stream = stream or sys.stdout
    return (
        hasattr(stream, "isatty")
        and stream.isatty()
        and os.environ.get("TERM") != "dumb"
    )


def paint(text: str, *codes: str, stream=None) -> str:
    """Wrap `text` in ANSI `codes`, if `stream` (stdout by default) shows colors"""
    if not codes or not use_color(stream):
        return text

    return "".join(codes) + text + RESET


class ColorStreamHandler(logging.StreamHandler):
    """Colors records only when writing to the terminal.

    `format()` stays plain, because the memory buffer reuses it for `.logs`
    and the mini app panel, where escape codes would be garbage."""

    def __init__(self, stream=None):
        super().__init__(stream)
        self.color = use_color(self.stream)

    def colorize(self, record: logging.LogRecord, text: str) -> str:
        level_color = LEVEL_COLORS.get(record.levelno, "")
        prefix = f"{record.levelname}:{record.name}:"
        if not text.startswith(prefix):
            return level_color + text + RESET if level_color else text

        body = text[len(prefix):]
        if record.levelno >= logging.ERROR:
            body = RED + body + RESET  # including traceback
        elif record.levelno <= logging.DEBUG:
            body = DIM + body + RESET

        return (
            f"{BOLD}{level_color}{record.levelname}{RESET}"
            f"{DIM}:{RESET}{CYAN}{record.name}{RESET}{DIM}:{RESET}{body}"
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            if self.color:
                msg = self.colorize(record, msg)

            self.stream.write(msg + self.terminator)
            self.flush()
        except RecursionError:
            raise
        except Exception:
            self.handleError(record)


class MemoryHandler(logging.Handler):
    """
    Keeps 2 buffers.
    One for dispatched messages.
    One for unused messages.
    When the length of the 2 together is 100
    truncate to make them 100 together,
    first trimming handled then unused.
    """

    def __init__(self, target, capacity):
        super().__init__(0)
        self.target = target
        self.capacity = capacity
        self.buffer = []
        self.handledbuffer = []
        self.lvl = logging.WARNING  # Default loglevel

    def setLevel(self, level):
        self.lvl = level

    def dump(self):
        """Return a list of logging entries"""
        return self.handledbuffer + self.buffer

    def dumps(self, lvl=0):
        """Return all entries of minimum level as list of strings"""
        return [
            self.target.format(record)
            for record in (self.buffer + self.handledbuffer)
            if record.levelno >= lvl
        ]

    def emit(self, record):
        if len(self.buffer) + len(self.handledbuffer) >= self.capacity:
            if self.handledbuffer:
                del self.handledbuffer[0]
            else:
                del self.buffer[0]
        self.buffer.append(record)
        if record.levelno >= self.lvl >= 0:
            self.acquire()
            try:
                for precord in self.buffer:
                    self.target.handle(precord)
                self.handledbuffer = (
                    self.handledbuffer[-(self.capacity - len(self.buffer)) :]
                    + self.buffer
                )
                self.buffer = []
            finally:
                self.release()


def get_memory_handler():
    """Get in-memory log buffer of the userbot, if logging is initialized"""
    return next(
        (h for h in logging.getLogger().handlers if isinstance(h, MemoryHandler)),
        None,
    )


def init():
    formatter = _formatter(logging.BASIC_FORMAT, "")
    handler = ColorStreamHandler()
    handler.setFormatter(formatter)
    logging.getLogger().handlers = []
    logging.getLogger().addHandler(MemoryHandler(handler, 2500))
    logging.getLogger().setLevel(0)
    logging.captureWarnings(True)
