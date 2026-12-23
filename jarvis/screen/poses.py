"""The pictures for the Tenna theme: one or more for listening, thinking and talking. The user can put others in their place."""

import struct
import zipfile
from pathlib import Path

from ..apps import CONFIG

FOLDER = CONFIG.with_name("tenna")
OURS = Path(__file__).with_name("tenna")
KINDS = ("listening", "thinking", "talking")
BIGGEST = 20_000_000  # bytes for one picture
HEIGHT = 262  # how tall the tallest pose is on the screen
WIDTH = 236


def _size(picture: Path) -> tuple[int, int] | None:
    """Width and height of a PNG file, or None if it isn't one."""
    try:
        with picture.open("rb") as file:
            start = file.read(24)
    except OSError:
        return None
    return struct.unpack(">II", start[16:24]) if start.startswith(b"\x89PNG") and len(start) == 24 else None


def poses(folder: Path | None = None) -> dict:
    """The user's own pictures, or else the ones that come with Jarvis."""
    return _poses(folder or FOLDER) or _poses(OURS)


def _poses(folder: Path) -> dict:
    """The pictures for each moment and one scale for all, or nothing if a moment has none."""
    files = sorted(folder.glob("*.png"))
    sizes = {f: size for f in files if f.name.lower().startswith(KINDS) and (size := _size(f)) and all(size)}
    found = {kind: [f.as_uri() for f in sizes if f.name.lower().startswith(kind)] for kind in KINDS}
    if not all(found.values()):
        return {}
    scale = min(HEIGHT / max(h for _, h in sizes.values()), WIDTH / max(w for w, _ in sizes.values()))
    return found | {"all": [f.as_uri() for f in sizes], "scale": round(min(scale, 4), 4)}


def install(source: Path) -> str:
    """Copy the pictures out of a zip file or folder."""
    source = source.expanduser()
    if source.is_dir():
        pictures = {f.name: f.read_bytes() for f in source.glob("*.png") if f.stat().st_size <= BIGGEST}
    elif zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as packed:
            # Only the last part of each name counts, so nothing can land outside the folder.
            pictures = {Path(i.filename).name: packed.read(i) for i in packed.infolist() if i.filename.lower().endswith(".png") and i.file_size <= BIGGEST}
    else:
        raise RuntimeError(f"{source} isn't a folder or a zip file.")
    pictures = {name: data for name, data in pictures.items() if name.lower().startswith(KINDS)}
    missing = [kind for kind in KINDS if not any(name.lower().startswith(kind) for name in pictures)]
    if missing:
        raise RuntimeError(f"I need PNG pictures called {', '.join(f'{kind}.png' for kind in KINDS)}. Missing: {', '.join(missing)}.")
    remove()
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, data in pictures.items():
        (FOLDER / name).write_bytes(data)
    return f"I have {len(pictures)} new pictures. Say: Jarvis, change your theme to Tenna."


def remove() -> str:
    """Go back to the usual pictures. Only touches the pictures this program uses."""
    for file in FOLDER.glob("*.png"):
        if file.name.lower().startswith(KINDS):
            file.unlink()
    return "I'm back to my usual pictures."
