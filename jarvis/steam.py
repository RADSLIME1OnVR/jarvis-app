"""Find installed Steam games, so "open Terraria" works without a desktop shortcut."""

import re
from pathlib import Path

from .pc import WINDOWS

ROOTS = (".local/share/Steam", ".steam/steam", ".var/app/com.valvesoftware.Steam/.local/share/Steam")
if WINDOWS:
    from .windows.files import STEAM as ROOTS  # noqa: F811
NOT_GAMES = re.compile(r"^(?:Proton\b|Steam Linux Runtime|Steamworks Common|SteamVR$)", re.IGNORECASE)


def _values(text: str, key: str) -> list[str]:
    return re.findall(rf'"{key}"\s+"([^"]+)"', text)


def installed_games(home: Path | None = None) -> dict[str, str]:
    """Game names and their Steam numbers, from every Steam library folder."""
    home = home or Path.home()
    libraries: list[Path] = []
    for root in ROOTS:
        steam = home / root
        libraries.append(steam)
        try:
            listed = _values((steam / "steamapps/libraryfolders.vdf").read_text(errors="replace"), "path")
        except OSError:
            continue
        libraries += map(Path, listed)
    games: dict[str, str] = {}
    for library in dict.fromkeys(libraries):
        for manifest in sorted((library / "steamapps").glob("appmanifest_*.acf")):
            try:
                text = manifest.read_text(errors="replace")
            except OSError:
                continue
            name, number = _values(text, "name"), _values(text, "appid")
            if name and number and number[0].isdigit() and not NOT_GAMES.match(name[0]):
                games.setdefault(name[0], number[0])
    return games
