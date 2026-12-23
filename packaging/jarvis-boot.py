"""The first thing the installed app runs. It picks the newest version of Jarvis's code: the one packed in here, or an update."""

import os
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
WINDOWS = sys.platform == "win32"
HOME = Path(os.environ.get("LOCALAPPDATA" if WINDOWS else "XDG_DATA_HOME") or Path.home() / ".local" / "share") / "jarvis-app"


def about(folder: Path) -> tuple[tuple[int, ...], int]:
    project = tomllib.loads((folder / "pyproject.toml").read_text())
    return tuple(int(n) for n in project["project"]["version"].split(".")), project["tool"]["jarvis"]["engine"]


def updates() -> list[Path]:
    """Where jarvis/update.py puts newer code: a folder for each version, or a git copy."""
    try:
        names = (HOME / "versions" / "in-use").read_text().split()[:1]
    except OSError:
        names = []
    return [HOME / "code", *(HOME / "versions" / name for name in names)]


def newest() -> Path:
    best, (version, ours) = HERE, about(HERE)
    for folder in updates():
        try:
            other, engine = about(folder)
        except (OSError, KeyError, ValueError):
            continue
        if engine == ours and other > version and (folder / "jarvis" / "start.py").exists():
            best, version = folder, other
    return best


os.environ["JARVIS_BUNDLE"] = str(HERE)
if WINDOWS:
    os.environ["JARVIS_PROGRAM"] = str(HERE.parent / "Jarvis.exe")
sys.path.insert(0, str(newest()))
from jarvis.start import main  # noqa: E402

main()
