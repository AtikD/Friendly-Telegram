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

import logging
import os
import sys
import time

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


# Libraries which log every request and update at DEBUG. They would flood the
# memory buffer, so they log DEBUG only when the configured loglevel is DEBUG
NOISY_LOGGERS = ("telethon", "aiogram", "aiohttp", "asyncio")


def set_library_levels(level):
    """Let noisy libraries log DEBUG only if the userbot's `level` is DEBUG"""
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(
            logging.NOTSET if level <= logging.DEBUG else logging.INFO
        )


class MemoryHandler(logging.Handler):
    """
    Keeps 2 buffers, both in chronological order.
    `handledbuffer` - records already sent to `target`.
    `buffer` - records below the loglevel, not sent yet.
    Together they hold at most `capacity` records,
    the handled ones are dropped first.
    A record of the loglevel (`setLevel`, WARNING by default) is sent to
    `target` with the unsent INFO+ records before it, for context.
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
        set_library_levels(level)

    def dump(self):
        """Return a list of logging entries"""
        return self.handledbuffer + self.buffer

    def clear(self):
        """Forget all kept entries (the panel's "Clear log")"""
        self.acquire()
        try:
            self.buffer = []
            self.handledbuffer = []
        finally:
            self.release()

    def dumps(self, lvl=0):
        """Return all entries of minimum level as list of strings with their
        time. The UTC offset is there because a server or a container often
        runs in another time zone than the owner"""
        return [
            time.strftime("%Y-%m-%d %H:%M:%S %z ", time.localtime(record.created))
            + self.format_record(record)
            for record in self.dump()
            if record.levelno >= lvl
        ]

    def format_record(self, record):
        """Text of a kept entry. A record whose message doesn't fit its
        arguments (`logging.info("50% done", x)`) is shown unformatted
        instead of breaking the whole log"""
        try:
            return self.target.format(record)
        except Exception:
            broken = logging.makeLogRecord(record.__dict__)
            broken.msg = f"{record.msg!r} % {record.args!r}"
            broken.args = None
            return self.target.format(broken)

    def emit(self, record):
        self.acquire()
        try:
            if len(self.buffer) + len(self.handledbuffer) >= self.capacity:
                if self.handledbuffer:
                    del self.handledbuffer[0]
                else:
                    del self.buffer[0]
            self.buffer.append(record)
            if record.levelno >= self.lvl >= 0:
                # Replay the context, but not debug: it's in `.logs` anyway
                for precord in self.buffer:
                    if precord is record or precord.levelno >= logging.INFO:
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
    memory = MemoryHandler(handler, 2500)
    memory.setLevel(logging.WARNING)  # Until the database gives the loglevel
    logging.getLogger().addHandler(memory)
    logging.getLogger().setLevel(0)
    logging.captureWarnings(True)
