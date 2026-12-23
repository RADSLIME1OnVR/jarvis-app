"""Games from Epic, GOG and Amazon that Heroic runs, and any game that Lutris runs."""

import json
from collections.abc import Iterator
from pathlib import Path

OTHER_GAME = "\1"  # in front of a game's name, among the command lines of everything that runs
HEROIC = [Path.home() / p / "heroic" for p in (".config", ".var/app/com.heroicgameslauncher.hgl/config")]
LISTS = ("store_cache/*library*.json", "sideload_apps/library.json")
# Parts of Wine that can stay for a while after a game closed.
NOT_THE_GAME = ("wineserver", "services.exe", "winedevice.exe", "plugplay.exe", "svchost.exe", "explorer.exe", "rpcss.exe", "tabtip.exe", "conhost.exe", "steam.exe", "start.exe")

_seen: dict[tuple[str, bytes], str] = {}
_names: dict[str, str] = {}


def _titles(found: object) -> Iterator[tuple[str, str]]:
    if isinstance(found, dict):
        if isinstance(found.get("app_name"), str) and isinstance(found.get("title"), str):
            yield found["app_name"], found["title"]
        found = list(found.values())
    if isinstance(found, list):
        for part in found:
            yield from _titles(part)


def heroic_name(number: str, folders: list[Path] | None = None) -> str:
    """What Heroic calls this game."""
    if number not in _names:
        for folder in HEROIC if folders is None else folders:
            for file in (f for pattern in LISTS for f in folder.glob(pattern)):
                try:
                    _names.update(_titles(json.loads(file.read_text(errors="replace"))))
                except (OSError, ValueError, RecursionError):
                    continue
        _names.setdefault(number, "a game from Heroic")
    return _names[number]


def game_of(process: Path, command: bytes) -> str:
    """The name of the game that this process belongs to, or nothing. Both launchers write it down for the programs they start."""
    program = command.partition(b"\0")[0].decode(errors="replace").replace("\\", "/").rsplit("/", 1)[-1].lower()
    if program.startswith(NOT_THE_GAME):
        return ""
    settings = dict(s.partition("=")[::2] for s in (process / "environ").read_bytes().decode(errors="replace").split("\0"))
    if number := settings.get("HEROIC_APP_NAME"):
        return heroic_name(number)
    return settings.get("GAME_NAME", "") if "LUTRIS_GAME_UUID" in settings else ""


def look(processes: list[tuple[Path, bytes]]) -> Iterator[str]:
    """The games among these. Each process is only looked at once, so this costs next to nothing."""
    global _seen
    now = {}
    for process, command in processes:
        key = (process.name, command)
        try:
            now[key] = _seen[key] if key in _seen else game_of(process, command)
        except OSError:
            now[key] = ""  # it just closed, or belongs to someone else
    _seen = now
    for name in sorted(set(now.values()) - {""}):
        yield OTHER_GAME + name
