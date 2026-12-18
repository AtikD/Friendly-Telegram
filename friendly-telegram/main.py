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

import argparse
import asyncio
import collections
import json
import logging
import os
import random
import signal
import socket
import sqlite3
import sys
import time

from telethon import TelegramClient, events
from telethon.errors.rpcerrorlist import (
    PhoneNumberInvalidError,
    ApiIdInvalidError,
    AuthKeyDuplicatedError,
)
from telethon.network.connection import ConnectionTcpFull
from telethon.network.connection import ConnectionTcpMTProxyRandomizedIntermediate
from telethon.sessions import StringSession
from telethon.tl.functions.updates import GetStateRequest

from . import log, utils, loader
from .database import backend, frontend
from .dispatcher import CommandDispatcher
from .miniapp import MiniApp
from .premium_emoji import HTMLParser
from .translations.core import Translator

__version__ = (3, 4, 0)

# Repo root: sessions, `api_token.txt` and the database live here
BASE_DIR = os.path.dirname(utils.get_base_dir())
# Process-level settings, read by `utils.read_config`
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


def has_console():
    """Can someone answer `input()`: stdin is a terminal. On Windows
    `isatty()` is True for NUL too (a character device, run.ps1 starts the
    userbot with `< NUL`), so there it must be a real console"""
    try:
        if not sys.stdin or not sys.stdin.isatty():
            return False
        if os.name != "nt":
            return True

        import ctypes
        import msvcrt

        mode = ctypes.c_uint32()
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
    except (OSError, ValueError, AttributeError):
        return False


def run_config(data_root):
    """Ask for the API id and hash in the console (configurator.py)"""
    from . import configurator

    return configurator.run(data_root)


def get_config_key(key):
    """Parse and return key from config"""
    return utils.read_config().get(key, False)


def save_config_key(key, value):
    config = utils.read_config()
    if key in config and config[key] == value:
        return True  # Don't rewrite the file for nothing

    config[key] = value

    # Atomically: a crash in the middle must not leave a broken file
    tmp = f"{CONFIG_PATH}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(config, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, CONFIG_PATH)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise

    return True


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("localhost", port)) == 0


def gen_port():
    """Local port of mini app server: MINIAPP_PORT (Docker), saved in config
    or random free one"""
    if os.environ.get("MINIAPP_PORT"):
        return int(os.environ["MINIAPP_PORT"])

    port = get_config_key("port")
    if port:
        return port

    # If we didn't get port from config, generate new free one
    port = random.randint(1024, 65535)
    while _port_in_use(port):
        port = random.randint(1024, 65535)

    return port


def parse_arguments():
    """Parse the arguments"""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--port", dest="port", action="store", default=gen_port(), type=int
    )
    parser.add_argument("--phone", "-p", action="append")
    parser.add_argument("--token", "-t", action="append", dest="tokens")
    parser.add_argument("--no-nickname", "-nn", dest="no_nickname", action="store_true")
    parser.add_argument("--no-inline", dest="use_inline", action="store_false")
    parser.add_argument(
        "--no-miniapp",
        dest="miniapp",
        action="store_false",
        help="Don't start the control panel (Telegram Mini App) and its tunnel",
    )
    parser.add_argument(
        "--data-root",
        dest="data_root",
        default="",
        help="Root path to store session files in",
    )
    parser.add_argument(
        "--no-auth",
        dest="no_auth",
        action="store_true",
        help="Disable authentication and API token input, exitting if needed",
    )
    parser.add_argument(
        "--proxy-host",
        dest="proxy_host",
        action="store",
        help="MTProto proxy host, without port",
    )
    parser.add_argument(
        "--proxy-port",
        dest="proxy_port",
        action="store",
        type=int,
        help="MTProto proxy port",
    )
    parser.add_argument(
        "--proxy-secret",
        dest="proxy_secret",
        action="store",
        help="MTProto proxy secret",
    )
    parser.add_argument(
        "--root",
        dest="disable_root_check",
        action="store_true",
        help="Disable `force_insecure` warning",
    )
    arguments = parser.parse_args()
    # Sessions (`--token`) give full access to the account and logs can be
    # read with `.logs`, so secrets never get there
    logging.debug(
        {
            k: "<hidden>" if k in ("tokens", "proxy_secret") and v else v
            for k, v in vars(arguments).items()
        }
    )
    return arguments


def get_phones(arguments):
    """Get phones from the session files, --phone and --token"""
    phones = {
        phone.split(":", maxsplit=1)[0]: phone
        for phone in map(
            lambda f: f[18:-8],
            filter(
                # `friendly-telegram.session` is a login without a phone
                # given (Enter at the prompt): its phone is ""
                lambda f: f == "friendly-telegram.session"
                or f.startswith("friendly-telegram-")
                and f.endswith(".session"),
                os.listdir(arguments.data_root or BASE_DIR),
            ),
        )
    }

    phones.update(
        **(
            {phone.split(":", maxsplit=1)[0]: phone for phone in arguments.phone}
            if arguments.phone
            else {}
        )
    )

    authtoken = {}
    if arguments.tokens:
        # A string session (--token) takes the place of a phone, in order
        for token in arguments.tokens:
            if not phones:
                logging.critical("--token needs a --phone (or a session file) for every token")
                sys.exit(1)

            phone = sorted(phones)[0]
            del phones[phone]
            authtoken[phone] = token

    return phones, authtoken


def get_api_token(arguments):
    """Get API Token from disk or environment"""
    api_token_type = collections.namedtuple("api_token", ("ID", "HASH"))

    # Try to retrieve credentials from file, or from env vars
    try:
        with open(
            os.path.join(
                arguments.data_root or BASE_DIR,
                "api_token.txt",
            )
        ) as f:
            # Two lines; an empty one at the end is not a third value
            api_token = api_token_type(*[line.strip() for line in f if line.strip()][:2])
    except FileNotFoundError:
        try:
            api_token = api_token_type(os.environ["api_id"], os.environ["api_hash"])
        except KeyError:
            api_token = None

    return api_token


def get_proxy(arguments):
    """Get proxy tuple from --proxy-host, --proxy-port and --proxy-secret
    and connection to use (depends on proxy - provided or not)"""
    if (
        arguments.proxy_host is not None
        and arguments.proxy_port is not None
        and arguments.proxy_secret is not None
    ):
        logging.debug("Using proxy: %s:%s", arguments.proxy_host, arguments.proxy_port)
        return (
            (arguments.proxy_host, arguments.proxy_port, arguments.proxy_secret),
            ConnectionTcpMTProxyRandomizedIntermediate,
        )

    return None, ConnectionTcpFull


# Exit code for "login is needed": the systemd unit, the Docker entrypoint
# and run.ps1 don't restart on it
EXIT_NEED_LOGIN = 78
# Exit code for "stopped by `.cleanbots`" (another userbot of the account
# keeps working): the same three don't restart on it, or the two would
# answer every command twice again
EXIT_STOPPED = 76
# Exit code for "start me again" on Windows, where `os.execl` can't replace
# the process: run.ps1 starts the userbot again (see `updater.restart`)
EXIT_RESTART = 75

# Docker's HEALTHCHECK looks at the age of this file (see Dockerfile): it is
# touched while at least one account gets answers from Telegram
HEALTH_FILE = "/tmp/ftg-healthy"
HEALTH_INTERVAL = 60


async def _health_beat(clients):
    """In Docker (`FTG_DOCKER`) touch `HEALTH_FILE` every minute when a light
    request of any account succeeds. A process that hangs or lost Telegram
    stops touching it, and the container turns unhealthy"""
    while True:
        for client in clients:
            try:
                await asyncio.wait_for(client(GetStateRequest()), timeout=30)
            except Exception:  # not connected yet, network down, stopped
                continue
            try:
                with open(HEALTH_FILE, "a"):
                    os.utime(HEALTH_FILE)
            except OSError:
                logging.debug("Can't touch the health file", exc_info=True)
            break
        await asyncio.sleep(HEALTH_INTERVAL)


def need_login(reason):
    """Login needs a terminal: stop instead of waiting for input forever"""
    logging.critical(
        f"{reason}. Log in from the console: stop the userbot, run "
        "`uv run --no-dev python -m friendly-telegram` in its directory "
        "(or re-run the installer), then start the userbot again"
    )
    sys.exit(EXIT_NEED_LOGIN)


def bad_api_token(arguments, interactive):
    """Telegram rejected the API id/hash: ask for new ones, which needs a
    terminal like the login does"""
    if not interactive:
        need_login("Telegram rejected the API id/hash")

    if run_config(arguments.data_root) is None:
        need_login("Telegram rejected the API id/hash")


def install_stop_handlers(loop, clients):
    """On SIGTERM (systemctl stop/restart) and SIGINT disconnect clients
    instead of dying at once: `amain` then flushes the database, which is
    saved with a 10s delay, so recent changes are not lost"""

    def stop():
        logging.warning("Stopping, saving the database...")
        for client in clients:
            asyncio.ensure_future(client.disconnect())

    signals = [signal.SIGTERM, signal.SIGINT]
    if hasattr(signal, "SIGBREAK"):  # Windows: Ctrl+Break, closing the console
        signals.append(signal.SIGBREAK)

    for sig in signals:
        try:
            loop.add_signal_handler(sig, stop)
        except NotImplementedError:
            # Windows event loops have no signal handlers
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop))
        except RuntimeError:
            pass

    # Windows has no SIGTERM to stop a process properly. run.ps1 passes its
    # pid: when Task Scheduler stops the task, the launcher is killed and
    # the userbot stops after it
    launcher = os.environ.get("FTG_LAUNCHER_PID", "")
    if not launcher.isdigit():
        return None

    async def watch_launcher():
        while loader._pid_alive(int(launcher)):  # skipcq: PYL-W0212
            await asyncio.sleep(2)

        logging.warning("The launcher has exited, stopping")
        stop()

    return loop.create_task(watch_launcher())


class SuperList(list):
    """
    Makes able: await self.allclients.send_message("foo", "bar")
    """

    def __getattribute__(self, attr):
        if hasattr(list, attr):
            return list.__getattribute__(self, attr)

        for obj in self:  # TODO: find other way
            _ = getattr(obj, attr)
            if callable(_):
                if asyncio.iscoroutinefunction(_):

                    async def foobar(*args, **kwargs):
                        return [await getattr(__, attr)(*args, **kwargs) for __ in self]

                    return foobar
                return lambda *args, **kwargs: [
                    getattr(__, attr)(*args, **kwargs) for __ in self
                ]

            return [getattr(x, attr) for x in self]


def main():  # noqa: C901
    """Main entrypoint"""
    arguments = parse_arguments()
    # Python 3.12+ doesn't create event loop implicitly, so create it
    # explicitly. Telethon's sync helpers (`client.start()`) use this loop too
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    clients = SuperList()
    phones, authtoken = get_phones(arguments)
    api_token = get_api_token(arguments)
    proxy, conn = get_proxy(arguments)

    interactive = has_console()

    while api_token is None:
        if arguments.no_auth:
            return

        # None: cancelled, or the input ended (no one is there to answer)
        if not interactive or run_config(arguments.data_root) is None:
            need_login("API ID and hash are not set")

        api_token = get_api_token(arguments)

    if authtoken:
        for phone, token in authtoken.items():
            try:
                clients += [
                    TelegramClient(
                        StringSession(token),
                        api_token.ID,
                        api_token.HASH,
                        connection=conn,
                        proxy=proxy,
                        connection_retries=None,
                    ).start()
                ]
            except ValueError:
                bad_api_token(arguments, interactive)
                return

            clients[-1].phone = phone  # for consistency

    if not clients and not phones:
        if arguments.no_auth:
            return

        if not interactive:
            need_login("There is no Telegram session")

        phone = input("Please enter your phone: ")
        phones = {phone.split(":", maxsplit=1)[0]: phone}

    for phone_id, phone in phones.items():
        session = os.path.join(
            arguments.data_root or BASE_DIR,
            f"friendly-telegram{(('-' + phone_id) if phone_id else '')}",
        )

        try:
            client = TelegramClient(
                session,
                api_token.ID,
                api_token.HASH,
                connection=conn,
                proxy=proxy,
                connection_retries=None,
            )

            if not interactive:
                # Without a terminal Telethon would ask for the phone via
                # input() and crash, and systemd would restart it forever
                loop.run_until_complete(client.connect())
                if not loop.run_until_complete(client.is_user_authorized()):
                    need_login(f"Session of {phone or 'the account'} is not logged in")

            # Pass the phone, otherwise Telethon asks for it a second time
            if phone:
                client.start(phone=phone)
            else:
                client.start()
            client.phone = phone

            clients.append(client)
        except sqlite3.OperationalError as ex:
            print(
                f"Can't open the session of {phone or 'the account'}: {', '.join(map(str, ex.args))}.\n"  # noqa: T001
                "Check that this is the only instance running and that the session "
                "file is not a copy of a running one. If that doesn't help, delete "
                f"'{os.path.basename(session)}.session' and log in again."
            )
            continue
        except AuthKeyDuplicatedError:
            # Telegram has invalidated this session (it was used from two
            # places at once). Keep the file for inspection, but don't use it
            dead = f"{session}.session.duplicated-{int(time.time())}"
            try:
                # Closes the session file: Windows doesn't rename an open one
                loop.run_until_complete(client.disconnect())
            except Exception:
                logging.debug("Can't disconnect the revoked session", exc_info=True)

            os.replace(f"{session}.session", dead)
            logging.critical(
                f"Session of {phone or 'unknown'} was used in two places at once "
                f"and is revoked by Telegram. Moved it to {dead}, log in again"
            )
            continue
        except (ValueError, ApiIdInvalidError):
            # Bad API hash/ID
            bad_api_token(arguments, interactive)
            return
        except PhoneNumberInvalidError:
            print(
                "Please check the phone number. "
                "Use international format (+XX...)"  # noqa: T001
                " and don't put spaces in it."
            )
            continue

    loop.set_exception_handler(
        lambda _, x: logging.error(
            "Exception on event loop! %s",
            x["message"],
            exc_info=x.get("exception", None),
        )
    )

    if phones and not clients:
        # Every session failed (the reasons are above). Not 0: that would
        # look like a normal stop to the supervisor
        logging.critical("No account could be started")
        sys.exit(1)

    panel = None
    # The panel is opened from the inline bot and checks its token: without
    # the bot (--no-inline) nobody could get in, so no server and no tunnel
    if arguments.miniapp and arguments.use_inline and clients:
        # Kept for the next starts: the panel's address behind a reverse
        # proxy must not change. Only here, so a start that runs nothing
        # (--no-auth) doesn't touch config.json
        save_config_key("port", arguments.port)
        # The environment wins over config.json: Docker sets them for an own
        # domain served by the Caddy container (docker-compose.yml)
        panel = MiniApp(
            arguments.port,
            url=os.environ.get("MINIAPP_URL") or get_config_key("miniapp_url"),
            host=os.environ.get("MINIAPP_HOST") or "127.0.0.1",
        )
        try:
            loop.run_until_complete(panel.start())
        except OSError:
            logging.exception("Can't start mini app server, panel is disabled")
            panel = None

    watcher = install_stop_handlers(loop, clients)

    health = None
    if os.environ.get("FTG_DOCKER") == "1" and clients:
        health = loop.create_task(_health_beat(clients))

    loops = [amain_wrapper(client, clients, panel, arguments) for client in clients]
    started = loop.run_until_complete(asyncio.gather(*loops))

    if watcher is not None:
        watcher.cancel()
    if health is not None:
        health.cancel()

    if panel is not None:
        loop.run_until_complete(panel.stop())

    if not all(started):
        # Not 0: the supervisor (systemd, run.ps1) must start it again
        sys.exit(1)

    if clients and all(getattr(client, "stopped_as_duplicate", False) for client in clients):
        # Every account of this process lost to another userbot: stay down.
        # If only some did, the rest worked on and this is an ordinary exit
        sys.exit(EXIT_STOPPED)


async def stop_duplicate(client):
    """Stop the account of `client` for good: another userbot runs on the
    same account (`.cleanbots`). Other accounts of the process work on"""
    logging.critical(
        f"Account {getattr(client, 'phone', None) or 'unknown'} is stopped by .cleanbots: "
        "another userbot keeps working on it. Remove that one before starting this again"
    )
    client.stopped_as_duplicate = True
    await client.disconnect()


def upstream_ref(repo) -> str:
    """The branch `.update` pulls: the tracking branch of the current one,
    else `origin/<branch>` (`origin/HEAD` on a detached HEAD)"""
    try:
        branch = repo.active_branch
    except TypeError:  # detached HEAD
        return "origin/HEAD"

    tracking = branch.tracking_branch()
    return tracking.name if tracking is not None else f"origin/{branch.name}"


def commits_behind(repo=None) -> list:
    """Commits of the last fetched upstream (`upstream_ref`), which the
    running build doesn't have, newest first. Blocking: run it off the
    event loop. Doesn't fetch"""
    if repo is None:
        import git

        repo = git.Repo(BASE_DIR)

    return list(repo.iter_commits(f"HEAD..{upstream_ref(repo)}"))


async def _print_banner(client):
    """Logo, build and version in the console"""
    build = utils.get_git_info()[0]
    # `git log` is a subprocess: don't block the event loop with it
    try:
        diff = await utils.run_sync(commits_behind)
    except Exception:  # not a git clone, no fetched upstream
        diff = []
    platform = utils.get_platform_name()
    version = utils.get_version_raw()
    user_id = (await client.get_me(True)).user_id
    p = log.paint

    upd = (
        p("Update required", log.BOLD, log.RED)
        if diff
        else p("Up-to-date", log.GREEN)
    )

    flame = [
        ("                                      )", log.YELLOW),
        ("                   (               ( /(", log.YELLOW),
        ("                   ) )   (   (    )())", log.YELLOW),
        ("                  (()/(   )  ) |((_)", log.RED),
        ("                   /((_)_((_)((_)|_((_)", log.RED),
    ]
    letters = [
        "                  (_)/ __| __| __| |/ /",
        "                    | (_ | _|| _|  ' <",
        "                      ___|___|___|_|_\\",
    ]
    dot = p("•", log.MAGENTA)

    print(
        "\n".join(
            [""]
            + [p(line, log.BOLD, color) for line, color in flame]
            + [p(line, log.BOLD, log.CYAN) for line in letters]
            + [
                "",
                f"                     {dot} Build: {p(build[:7], log.BOLD)}",
                f"                     {dot} Version: {p(version, log.BOLD)}",
                f"                     {dot} {upd}",
                f"                     {dot} Platform: {p(platform, log.BOLD)}",
                "                     "
                + p(f"- Started for {user_id} -", log.BOLD, log.CYAN),
            ]
        )
    )

    logging.info(f"=== BUILD: {build} ===")
    logging.info(f"=== VERSION: {version} ===")
    logging.info(f"=== PLATFORM: {platform} ===")


async def amain_wrapper(client, *args, **kwargs):
    """Keep the client connected while `amain` runs. An account that fails
    doesn't take the others down with it: they keep running and flush their
    databases on exit. Returns whether it ran without an error"""
    async with client:
        try:
            await amain(client, *args, **kwargs)
        except Exception:
            logging.exception(
                f"Account {getattr(client, 'phone', None) or 'unknown'} stopped with an error"
            )
            return False

    return True


async def amain(client, allclients, panel, arguments):
    """Entrypoint for async init, run once for each user"""
    parser = HTMLParser()
    client.parse_mode = parser
    parser.start(client)
    # Already started: `main()` and `async with client` in `amain_wrapper`

    db = frontend.Database(backend.CloudBackend(client))
    await db.init()

    try:
        await run_account(client, allclients, panel, arguments, db)
    finally:
        # Reached when the client is disconnected and when the start failed:
        # either way the changes made so far are written
        await db.close()


async def run_account(client, allclients, panel, arguments, db):
    """Start everything of one account and work until it disconnects"""
    handlers = logging.getLogger().handlers

    logging.debug("got db")
    logging.info("Loading logging config...")
    for handler in handlers:
        handler.setLevel(db.get(__name__, "loglevel", logging.WARNING))

    babelfish = Translator(
        db.get(__name__, "langpacks", []),
        db.get(__name__, "language", ["en"]),
    )

    await babelfish.init(client)

    modules = loader.Modules(arguments.use_inline)

    dispatcher = CommandDispatcher(modules, db, arguments.no_nickname)
    client.dispatcher = dispatcher
    await dispatcher.init(client)
    modules.check_security = dispatcher.check_security

    # Telethon awaits handlers one by one, in this order: commands go first,
    # so they don't wait for watchers. `handle_command` changes only a copy
    # of the message, watchers still see the original
    client.add_event_handler(
        dispatcher.handle_command, events.NewMessage(forwards=False)
    )
    client.add_event_handler(dispatcher.handle_command, events.MessageEdited())
    client.add_event_handler(dispatcher.handle_incoming, events.NewMessage)
    client.add_event_handler(dispatcher.handle_incoming, events.ChatAction)
    client.add_event_handler(dispatcher.handle_deleted, events.MessageDeleted())

    modules.register_all()

    modules.send_config(db, babelfish)

    await modules.send_ready(client, db, allclients)

    if panel is not None:
        try:
            await panel.register(client, modules, db)
        except Exception:
            logging.exception("Can't register account in mini app")

    try:
        await _print_banner(client)
    except Exception:
        logging.exception("Badge error")  # only a decoration, go on without it

    await client.run_until_disconnected()
