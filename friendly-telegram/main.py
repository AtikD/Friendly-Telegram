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

import argparse
import asyncio
import collections
import importlib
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
    MessageNotModifiedError,
    ApiIdInvalidError,
    AuthKeyDuplicatedError,
)
from telethon.network.connection import ConnectionTcpFull
from telethon.network.connection import ConnectionTcpMTProxyRandomizedIntermediate
from telethon.sessions import StringSession

from . import log, utils, loader
from .database import backend, frontend
from .dispatcher import CommandDispatcher
from .miniapp import MiniApp
from .translations.core import Translator

__version__ = (3, 3, 0)

# Repo root: sessions, `api_token.txt` and the database live here
BASE_DIR = os.path.dirname(utils.get_base_dir())
# Process-level settings (see `loader.use_fs_for_modules` too)
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


def run_config(db, data_root, phone=None, modules=None):
    """Load configurator.py"""
    from . import configurator

    return configurator.run(db, data_root, phone, phone is None, modules)


def get_config_key(key):
    """Parse and return key from config"""
    try:
        with open(CONFIG_PATH, "r") as f:
            config = json.loads(f.read())

        return config.get(key, False)
    except FileNotFoundError:
        return False


def save_config_key(key, value):
    try:
        with open(CONFIG_PATH, "r") as f:
            config = json.loads(f.read())
    except FileNotFoundError:
        # It will be created now
        config = {}

    if key in config and config[key] == value:
        return True  # Don't rewrite the file for nothing

    config[key] = value

    with open(CONFIG_PATH, "w") as f:
        f.write(json.dumps(config))

    return True


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("localhost", port)) == 0


def gen_port():
    """Local port of mini app server: saved in config or random free one"""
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
    parser.add_argument("--setup", "-s", action="store_true")
    parser.add_argument(
        "--port", dest="port", action="store", default=gen_port(), type=int
    )
    parser.add_argument("--phone", "-p", action="append")
    parser.add_argument("--token", "-t", action="append", dest="tokens")
    parser.add_argument("--no-nickname", "-nn", dest="no_nickname", action="store_true")
    parser.add_argument("--no-inline", dest="use_inline", action="store_false")
    parser.add_argument("--default-app", "-da", dest="default_app", action="store_true")
    parser.add_argument(
        "--no-miniapp",
        dest="miniapp",
        action="store_false",
        help="Don't start the control panel (Telegram Mini App) and its tunnel",
    )
    # Web panel was removed. The flag is accepted, so old systemd units still work
    parser.add_argument("--no-web", action="store_true", help=argparse.SUPPRESS)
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
    logging.debug(arguments)
    return arguments


def get_phones(arguments):
    """Get phones from the --token, --phone, and environment"""
    phones = {
        phone.split(":", maxsplit=1)[0]: phone
        for phone in map(
            lambda f: f[18:-8],
            filter(
                lambda f: f.startswith("friendly-telegram-") and f.endswith(".session"),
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
        for token in arguments.tokens:
            phone = sorted(filter(lambda phone: ":" not in phone, phones.values()))[0]
            del phones[phone]
            authtoken[phone] = token

    return phones, authtoken


def get_api_token(arguments, use_default_app=False):
    """Get API Token from disk or environment"""
    api_token_type = collections.namedtuple("api_token", ("ID", "HASH"))

    # Allow user to use default API credintials
    # These are android ones
    if use_default_app:
        return api_token_type(2040, "b18441a1ff607e10a989891a5462e627")

    # Try to retrieve credintials from file, or from env vars
    try:
        with open(
            os.path.join(
                arguments.data_root or BASE_DIR,
                "api_token.txt",
            )
        ) as f:
            api_token = api_token_type(*[line.strip() for line in f.readlines()])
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


# Exit code for "login is needed": systemd unit doesn't restart on it
EXIT_NEED_LOGIN = 78


def need_login(reason):
    """Login needs a terminal: stop instead of waiting for input forever"""
    logging.critical(
        f"{reason}. Log in from the console: stop the service, run "
        "`uv run python -m friendly-telegram` in the userbot directory "
        "(or re-run install.sh), then start the service again"
    )
    sys.exit(EXIT_NEED_LOGIN)


def install_stop_handlers(loop, clients):
    """On SIGTERM (systemctl stop/restart) and SIGINT disconnect clients
    instead of dying at once: `amain` then flushes the database, which is
    saved with a 10s delay, so recent changes are not lost"""

    def stop():
        logging.warning("Stopping, saving the database...")
        for client in clients:
            asyncio.ensure_future(client.disconnect())

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop)
        except (NotImplementedError, RuntimeError):
            pass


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
    api_token = get_api_token(arguments, arguments.default_app)
    proxy, conn = get_proxy(arguments)

    save_config_key("port", arguments.port)

    interactive = sys.stdin.isatty()

    while api_token is None:
        if arguments.no_auth:
            return

        if not interactive:
            need_login("API ID and hash are not set")

        run_config({}, arguments.data_root)
        importlib.invalidate_caches()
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
                run_config({}, arguments.data_root)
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
                f"Error initialising phone"
                f"{(phone or 'unknown')} {','.join(ex.args)}\n"  # noqa
                ": this is probably your fault."
                "Try checking that this is"
                "the only instance running and"
                "that the session is not copied."
                "If that doesn't help, delete the file named"
                f"'friendly-telegram-{phone if phone else ''}.session'"
            )
            continue
        except AuthKeyDuplicatedError:
            # Telegram has invalidated this session (it was used from two
            # places at once). Keep the file for inspection, but don't use it
            dead = f"{session}.session.duplicated-{int(time.time())}"
            os.replace(f"{session}.session", dead)
            logging.critical(
                f"Session of {phone or 'unknown'} was used in two places at once "
                f"and is revoked by Telegram. Moved it to {dead}, log in again"
            )
            continue
        except (ValueError, ApiIdInvalidError):
            # Bad API hash/ID
            run_config({}, arguments.data_root)
            return
        except PhoneNumberInvalidError:
            print(
                "Please check the phone number."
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

    panel = None
    if arguments.miniapp and clients:
        panel = MiniApp(arguments.port, url=get_config_key("miniapp_url"))
        try:
            loop.run_until_complete(panel.start())
        except OSError:
            logging.exception("Can't start mini app server, panel is disabled")
            panel = None

    install_stop_handlers(loop, clients)

    loops = [amain_wrapper(client, clients, panel, arguments) for client in clients]
    loop.run_until_complete(asyncio.gather(*loops))

    if panel is not None:
        loop.run_until_complete(panel.stop())


def _commits_behind_origin():
    """`git log --oneline` of commits in the last fetched origin/master,
    which the running build doesn't have"""
    import git

    return git.Repo(BASE_DIR).git.log(["HEAD..origin/master", "--oneline"])


async def amain_wrapper(client, *args, **kwargs):
    """
    Wrapper around amain so we don't have to
    manually clear all locals on soft restart
    """
    async with client:
        first = True
        while await amain(first, client, *args, **kwargs):
            first = False


async def amain(first, client, allclients, panel, arguments):
    """Entrypoint for async init, run once for each user"""
    setup = arguments.setup
    client.parse_mode = "HTML"
    # Already started: `main()` and `async with client` in `amain_wrapper`

    handlers = logging.getLogger().handlers
    db = backend.CloudBackend(client)

    if setup:
        await db.init()
        jdb = await db.do_download()

        try:
            pdb = json.loads(jdb)
        except (json.decoder.JSONDecodeError, TypeError):
            pdb = {}

        modules = loader.Modules(arguments.use_inline)
        babelfish = Translator([], [], arguments.data_root)
        await babelfish.init(client)
        modules.register_all()
        fdb = frontend.Database(db, True)
        await fdb.init()
        modules.send_config(fdb, babelfish)
        await modules.send_ready(
            client, fdb, allclients
        )  # Allow normal init even in setup

        for handler in handlers:
            handler.setLevel(50)

        pdb = run_config(
            pdb,
            arguments.data_root,
            getattr(client, "phone", "Unknown Number"),
            modules,
        )

        if pdb is None:
            return  # Nothing to save

        try:
            await db.do_upload(json.dumps(pdb))
        except MessageNotModifiedError:
            pass

        return False

    db = frontend.Database(
        db
    )
    await db.init()

    logging.debug("got db")
    logging.info("Loading logging config...")
    for handler in handlers:
        handler.setLevel(db.get(__name__, "loglevel", logging.WARNING))

    to_load = None

    babelfish = Translator(
        db.get(__name__, "langpacks", []),
        db.get(__name__, "language", ["en"]),
        arguments.data_root,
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

    modules.register_all(to_load)

    modules.send_config(db, babelfish)

    await modules.send_ready(client, db, allclients)

    if panel is not None:
        try:
            await panel.register(client, modules, db)
        except Exception:
            logging.exception("Can't register account in mini app")

    if first:
        try:
            build = utils.get_git_info()[0]
            # `git log` is a subprocess: don't block the event loop with it
            diff = await utils.run_sync(_commits_behind_origin)
            _platform = utils.get_platform_name()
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
            version = ".".join(list(map(str, list(__version__))))
            user_id = (await client.get_me(True)).user_id

            logo1 = "\n".join(
                [""]
                + [p(line, log.BOLD, color) for line, color in flame]
                + [p(line, log.BOLD, log.CYAN) for line in letters]
                + [
                    "",
                    f"                     {dot} Build: {p(build[:7], log.BOLD)}",
                    f"                     {dot} Version: {p(version, log.BOLD)}",
                    f"                     {dot} {upd}",
                    f"                     {dot} Platform: {p(_platform, log.BOLD)}",
                    "                     "
                    + p(f"- Started for {user_id} -", log.BOLD, log.CYAN),
                ]
            )

            print(logo1)

            logging.info(f"=== BUILD: {build} ===")
            logging.info(
                f"=== VERSION: {'.'.join(list(map(str, list(__version__))))} ==="
            )
            logging.info(
                f"=== PLATFORM: {utils.get_platform_name()} ==="
            )
        except Exception:
            logging.exception(
                "Badge error"
            )  # This part is not so necessary, so if error occures, ignore it

    await client.run_until_disconnected()

    # Previous line will stop code execution, so this part is
    # reached only when client is by some reason disconnected
    # At this point we need to close database
    await db.close()
    return False
