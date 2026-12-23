"""Open a game's folder, its saves or its Steam settings, and press keys and own commands in a game."""

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import games, routines
from .apps import NUMBERS, initials, load_aliases, normalize
from .commands import Reply, strip_wake_word
from .folders import show
from .pc import WINDOWS
from .process import open_path
from .steam import game_folders, installed_games

OPEN = r"^(?:please )?(?:open(?: up)?|show(?: me)?|go to|take me to)"
THIS = ("this", "this game", "the game", "my game", "game", "it", "current game", "the current game")
SAVES = [
    re.compile(rf"{OPEN} (?:my |the )?(?P<name>.+?) (?:saves?(?: files?| games?)?|save data|worlds?)(?: folder)?$"),
    re.compile(rf"{OPEN} (?:my |the )?(?:saves?(?: files?| games?)?|save data|worlds?)(?: folder)? (?:of|for|from|in) (?:the game )?(?P<name>.+)$"),
]
FOLDER = [
    re.compile(rf"{OPEN} (?:my |the )?(?P<name>.+?) (?:game |install(?:ation)? |mods? )?(?:folder|files|directory)$"),
    re.compile(rf"{OPEN} (?:my |the )?(?:game |install(?:ation)? )?(?:folder|files|directory) (?:of|for|from|with) (?:the game )?(?P<name>.+)$"),
]
SETTINGS = [
    re.compile(rf"{OPEN} (?:my |the )?(?P<name>.+?) (?:game )?(?:settings|properties|launch options)(?: (?:in|on) steam)?$"),
    re.compile(rf"{OPEN} (?:my |the )?(?:game )?(?:settings|properties|launch options) (?:of|for) (?:the game )?(?P<name>.+)$"),
]
KEY = r"(?:the )?(?P<key>(?:(?:control|ctrl|shift|alt|super|windows|win)(?: and | plus | ))*(?:[a-z]|f\d{1,2}|\d|space(?: ?bar)?|tab|escape|backspace|delete|insert|home|end|page ?up|page ?down|(?:up|down|left|right)(?: arrow)?|zero|one|two|three|four|five|six|seven|eight|nine|enter))(?: key| button)?"
PRESS = re.compile(rf"^(?:press|hit|push|tap) {KEY}(?: (?P<times>twice|two times|three times))?$")
MAKE = [
    re.compile(r"^(?:in|when i(?: a)?m (?:in|playing)|while playing) (?P<game>.+?),? (?:and i say|when(?:ever)? i say) (?P<say>.+?)[,:]\s*(?:please )?(?P<steps>.+)$", re.IGNORECASE),
    re.compile(r"^(?:in|when i(?: a)?m (?:in|playing)|while playing) (?P<game>.+?),? (?:and i say|when(?:ever)? i say) (?P<say>.+?)\s+(?P<steps>(?:press|hit|type|open|say|start|take|set|turn|clip|mute|record|pause|play)\b.+)$", re.IGNORECASE),
]


@dataclass(frozen=True)
class Game:
    name: str
    number: str = ""


def find_game(said: str) -> Game | None:
    """An installed game by its name, its first letters ("GD"), a nickname or the start of its name. None if no game is meant for sure."""
    said = " ".join(NUMBERS.get(w, w) for w in normalize(said).split())
    if said in THIS:
        if not (playing := games.now()):
            return None
        said = normalize(playing)
    known = {normalize(name): Game(name, number) for name, number in installed_games().items()}
    for name in [said, *(normalize(n) for n in load_aliases().get(said, []))]:
        if name in known:
            return known[name]
    if said == "minecraft":
        return Game("Minecraft")
    tight = said.replace(" ", "")
    if 2 <= len(tight) <= 5 and (short := [g for n, g in known.items() if len(n.split()) > 1 and initials(n) == tight]):
        return short[0]
    if len(said) >= 4:
        if begins := [n for n in known if n.startswith(f"{said} ")]:
            return known[min(begins, key=len)]
        if close := difflib.get_close_matches(said, known, n=1, cutoff=0.85):
            return known[close[0]]
    return None


def save_folder(game: Game, home: Path | None = None) -> Path | None:
    """Where the game most likely keeps its saves. Games pick any place, so this looks for a folder with its name."""
    home = home or Path.home()
    if game.name == "Minecraft":
        places = [home / ".minecraft/saves", home / "AppData/Roaming/.minecraft/saves", home / ".lunarclient/offline/multiver/saves"]
        return next((p for p in places if p.is_dir()), None)
    tops = [home / ".local/share", home / ".config", home / ".config/unity3d"]
    if WINDOWS:
        tops = [home]
    # Windows games on Linux have their own small Windows, one for each game.
    for library in {f.parent.parent.parent for f in game_folders().values()}:
        tops.append(library / "steamapps/compatdata" / game.number / "pfx/drive_c/users/steamuser")
    below = ("AppData/Local", "AppData/LocalLow", "AppData/Roaming", "Documents", "Documents/My Games", "Saved Games")
    wanted = normalize(game.name).replace(" ", "")
    for top in tops:
        for place in [top, *(top / b for b in below)]:
            for folder in _folders(place):
                if normalize(folder.name).replace(" ", "") == wanted:
                    return folder
            for folder in (f for maker in _folders(place) for f in _folders(maker)):  # "AppData/LocalLow/Team Cherry/Hollow Knight"
                if normalize(folder.name).replace(" ", "") == wanted:
                    return folder
    return None


def _folders(place: Path) -> list[Path]:
    try:
        return [f for f in place.iterdir() if f.is_dir()]
    except OSError:
        return []


def _open_folder(game: Game) -> Reply:
    folder = game_folders().get(game.number)
    if game.name == "Minecraft":
        folder = next((p for p in (Path.home() / ".minecraft", Path.home() / "AppData/Roaming/.minecraft") if p.is_dir()), None)
    if not folder:
        return Reply(f"I can't find the folder of {game.name}.")
    show(folder)
    return Reply(f"Opening the folder of {game.name}.")


def _open_saves(game: Game) -> Reply:
    if not (folder := save_folder(game)):
        return Reply(f"I can't find where {game.name} keeps its saves. Many games keep them in the cloud or in a place of their own.")
    show(folder)
    return Reply(f"Opening the folder where {game.name} keeps its saves, as far as I can tell.")


def _open_settings(game: Game) -> Reply:
    if not game.number:
        return Reply(f"I can only open settings for Steam games, and {game.name} isn't one.")
    open_path(f"steam://gameproperties/{game.number}")
    return Reply(f"Opening Steam's settings for {game.name}. The game's own settings are inside the game.")


def handle_game_files(text: str) -> Reply | None:
    command = strip_wake_word(text)
    for patterns, do in ((SAVES, _open_saves), (SETTINGS, _open_settings), (FOLDER, _open_folder)):
        for pattern in patterns:
            if (found := pattern.match(command)) and (game := find_game(found["name"])):
                return do(game)
    return None


def _shortcut(words: str) -> str:
    """ "Control and shift f5" as the keyboard part writes it: "ctrl+shift+f5"."""
    said = words.replace("control", "ctrl").replace("windows", "win").replace("space bar", "space").replace("spacebar", "space")
    said = re.sub(r"\bpage (up|down)\b", r"page\1", said).replace(" arrow", "")
    return "+".join(NUMBERS.get(w, w) for w in said.split() if w not in ("and", "plus"))


def press(command: str) -> Callable[[], Reply] | None:
    """The action for "press H" or "press control and F5", not done yet. "Press enter" is a typing command."""
    if not (found := PRESS.match(command)) or found["key"] == "enter":
        return None
    keys, times = _shortcut(found["key"]), {None: 1, "three times": 3}.get(found["times"], 2)

    def do() -> Reply:
        from .typing import CannotType, press_shortcut

        try:
            for _ in range(times):
                press_shortcut(keys)
        except (CannotType, RuntimeError) as error:
            return Reply(str(error))
        return Reply(f"Pressed {keys.replace('+', ' ')}.", important=False)

    return do


# ---- own words for each game, kept in the config as "Terraria: heal me" = ["press H"]


def make(spoken: str) -> Reply | None:
    """ "In Terraria, when I say heal me, press H"."""
    for pattern in MAKE:
        if not (found := pattern.match(spoken.strip())):
            continue
        said, steps = found["say"].strip(" ,.\"'“”"), routines.split(found["steps"])
        game = find_game(found["game"])
        name = game.name if game else found["game"].strip(" ,.")
        if not said or not steps:
            continue
        routines.save("game_commands", f"{name}: {said}", steps)
        return Reply(f"Got it. In {name}, when you say {said}, I'll do this: {', then '.join(steps)}.")
    return None
