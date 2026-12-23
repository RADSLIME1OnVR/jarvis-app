"""Open and create folders by name."""

import difflib
import os
import re
import subprocess
from pathlib import Path

from .apps import normalize
from .pc import WINDOWS
from .process import open_path

SPECIAL = {
    "downloads": "DOWNLOAD",
    "download": "DOWNLOAD",
    "documents": "DOCUMENTS",
    "pictures": "PICTURES",
    "photos": "PICTURES",
    "music": "MUSIC",
    "videos": "VIDEOS",
    "desktop": "DESKTOP",
}
OPEN = r"\b(?:open(?: up)?|go to|show(?: me)?|find)"
OPEN_FOLDER = [
    re.compile(OPEN + r" (?:the |my |a )?folder (?:called |named )?(?P<name>.+?)(?: (?:in|on|inside) (?:the |my )?(?P<where>.+?)(?: folder)?)?$"),
    re.compile(OPEN + r" (?:the |my )?(?P<name>.+?) folder(?: (?:in|on|inside) (?:the |my )?(?P<where>.+?)(?: folder)?)?$"),
    re.compile(OPEN + r" (?:my |the )?(?P<name>downloads|documents|pictures|photos|videos)(?P<where>)$"),
]
# "Make a folder on my desktop called homework", or without a name.
CREATE_THERE = re.compile(
    r"\b(?:create|make)(?: me)? (?:a |an |the )?(?:new )?folder (?:in|on|inside) (?:the |my )?(?P<where>.+?)(?: folder)?"
    r"(?: (?:and )?(?:called|named|call it|name it) (?P<name>.+))?$"
)
CREATE = re.compile(
    r"\b(?:create|make)(?: me)? (?:a |an |the )?(?:new )?folder (?:called |named )?(?P<name>.+?)"
    r"(?: (?:in|on|inside) (?:the |my )?(?P<where>.+?)(?: folder)?)?$"
)
MAX_DEPTH = 4
MAX_FOLDERS = 20_000


def desktop_folder(kind: str) -> Path | None:
    """Where the desktop keeps "PICTURES" and the like."""
    try:
        found = subprocess.run(["xdg-user-dir", kind], capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        found = ""
    return Path(found) if found else None


if WINDOWS:
    from .windows.files import desktop_folder  # noqa: F811


def special(name: str) -> Path | None:
    """Folders every desktop has, wherever the user moved them."""
    if name in ("home", "home folder"):
        return Path.home()
    if name not in SPECIAL:
        return None
    return desktop_folder(SPECIAL[name]) or Path.home() / name.capitalize()


def find_folder(name: str, where: str = "") -> Path | None:
    """The folder with this name, or the closest spelling, nearest to the top."""
    name = normalize(name)
    if not where and (known := special(name)):
        return known
    top = find_folder(where) if where else Path.home()
    if top is None:
        return None
    found: dict[str, Path] = {}
    level, seen = [top], 0
    for _ in range(MAX_DEPTH):
        below: list[Path] = []
        for parent in level:
            try:
                children = sorted(e.path for e in os.scandir(parent) if e.is_dir(follow_symlinks=False))
            except OSError:
                continue
            for child in map(Path, children):
                if child.name.startswith(".") or child.name == "node_modules":
                    continue
                found.setdefault(normalize(child.name), child)
                below.append(child)
            seen += len(children)
            if seen > MAX_FOLDERS:
                break
        if name in found:
            return found[name]
        level = below
    close = difflib.get_close_matches(name, found, n=1, cutoff=0.8)
    return found[close[0]] if close else None


def show(folder: Path) -> None:
    open_path(str(folder))


def handle_folder(command: str) -> str | None:
    """Do a folder command and say so, or return None if this isn't one."""
    if found := CREATE_THERE.search(command) or CREATE.search(command):
        name, where = (found["name"] or "new folder").strip(), found["where"] or "desktop"
        parent = find_folder(where)
        if parent is None:
            return f"I couldn't find a folder called {where}."
        folder = parent / name  # names come from normalize(), so they can't contain slashes or dots
        if folder.exists():
            show(folder)
            return f"{name} is already there. Opening it."
        try:
            folder.mkdir(parents=True)
        except OSError:
            return f"I couldn't create {name} in {parent.name}."
        show(folder)
        return f"Created {name} in {parent.name}."
    for pattern in OPEN_FOLDER:
        if found := pattern.search(command):
            folder = find_folder(found["name"], found["where"] or "")
            if folder is None or not folder.is_dir():
                return f"I couldn't find a folder called {found['name']}."
            show(folder)
            return f"Opening {found['name']}."
    return None
