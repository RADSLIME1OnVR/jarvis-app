"""Notice when a game is running, so gaming mode can turn itself on and off."""

import re
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from .apps import load_config, normalize
from .history import note_error
from .launchers import OTHER_GAME, look
from .pc import WINDOWS
from .steam import installed_games

CHECK_EVERY = 5  # seconds
since = 0.0  # when the running game started
_now: str | None = None
# Things that sit on the desktop and aren't really games.
ALWAYS_IGNORE = ["Bongo Cat", "Epic Games Store", "Epic Games Launcher", "EA App", "Battle.net", "Ubisoft Connect", "GOG Galaxy", "Rockstar Games Launcher"]
# Steam starts every game through a small helper that runs until the game closes.
STEAM_GAME = re.compile(r"\bSteamLaunch\b.*?\bAppId=(\d+)")
# Lunar Client, Prism Launcher and the official launcher all run the game itself in Java.
MINECRAFT = ("lunarclient", "moonsworth", "net.minecraft", "prismlauncher", ".minecraft")


def now() -> str | None:
    """The game that is running, if Jarvis has been watching."""
    return _now


def command_lines() -> Iterable[str]:
    running = []
    for process in Path("/proc").iterdir():
        if process.name.isdigit():
            try:
                command = (process / "cmdline").read_bytes()
            except OSError:
                continue  # it just closed, or belongs to someone else
            if command:  # the others are parts of Linux itself
                running.append((process, command))
                yield command.replace(b"\0", b" ").decode(errors="replace")
    yield from look(running)


if WINDOWS:
    from .windows.process import command_lines  # noqa: F811


def running_game(commands: Iterable[str], names: dict[str, str], ignore: list[str]) -> str | None:
    """The name of a running game, or None. names maps Steam numbers to names."""
    ignored = {normalize(name) for name in ignore}
    for command in commands:
        if found := STEAM_GAME.search(command):
            name = names.get(found[1], "a Steam game")
            if normalize(name) not in ignored:
                return name
        if command.startswith(OTHER_GAME) and normalize(command) not in ignored:
            return command.removeprefix(OTHER_GAME)
        program = command.split(" ", 1)[0].rsplit("/", 1)[-1]
        if program in ("java", "javaw") and any(sign in command.lower() for sign in MINECRAFT):
            if "minecraft" not in ignored:
                return "Minecraft"
    return None


def watch(changed: Callable[[str | None], None], closed: Callable[[str, float], None] = lambda game, seconds: None) -> None:
    """Call changed with the game's name when one starts, and with None when the last one closes.

    Every game that closes also goes to closed, with how many seconds it ran.
    """

    def loop() -> None:
        playing: str | None = None
        names: dict[str, str] = {}

        def check() -> None:
            global _now, since
            nonlocal playing, names
            settings = load_config().get("games", {})  # read every time, so changes work right away
            commands = [] if settings.get("automatic") is False else list(command_lines())
            numbers = {m[1] for c in commands if (m := STEAM_GAME.search(c))}
            if numbers - names.keys():  # a game we haven't seen, perhaps newly installed
                names = {n: "a Steam game" for n in numbers} | {i: name for name, i in installed_games().items()}
            game = running_game(commands, names, [*ALWAYS_IGNORE, *map(str, settings.get("ignore", []))])
            if game != _now:
                last, seconds = _now, time.monotonic() - since
                _now, since = game, time.monotonic()
                if last:
                    closed(last, seconds)
            if bool(game) != bool(playing):
                changed(game)
            playing = game

        while True:
            try:
                check()
            except Exception as error:  # otherwise one bad moment would end automatic switching for good
                note_error("looking for games", error)
            time.sleep(CHECK_EVERY)

    threading.Thread(target=loop, daemon=True).start()
