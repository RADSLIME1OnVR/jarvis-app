"""Starting programs, and seeing which ones run."""

import ctypes
import json
import os
import subprocess
import winreg
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

import psutil

from ..launchers import OTHER_GAME
from .api import program_path, programs
from .files import read_registry

STEAM = r"Software\Valve\Steam"


class _Core(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("kind", ctypes.c_uint32), ("id", ctypes.c_uint32), ("group", ctypes.c_uint16), ("number", ctypes.c_ubyte), ("core", ctypes.c_ubyte), ("cache", ctypes.c_ubyte), ("node", ctypes.c_ubyte), ("speed", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("rest", ctypes.c_ubyte * 12)]


def small_cores() -> list[int]:
    """The efficiency cores of newer Intel processors, or nothing if all cores are the same."""
    ask, size = ctypes.WinDLL("kernel32").GetSystemCpuSetInformation, ctypes.c_uint32()
    ask(None, 0, ctypes.byref(size), None, 0)
    data = ctypes.create_string_buffer(size.value)
    if not size.value or not ask(data, size, ctypes.byref(size), None, 0):
        return []
    cores, place = [], 0
    while place + ctypes.sizeof(_Core) <= size.value:
        core = _Core.from_buffer_copy(data, place)
        if not core.size:
            break
        cores.append(core)
        place += core.size
    slowest = min((c.speed for c in cores), default=0)
    return [c.number for c in cores if c.speed == slowest and not c.group] if len({c.speed for c in cores}) > 1 else []


_small: list[int] = []


def use_small_cores() -> bool:
    """Run Jarvis on the efficiency cores, if this processor has them. Call before loading models."""
    try:
        cores = small_cores()
        if len(cores) < 4:
            return False
        psutil.Process().cpu_affinity(cores)
    except (OSError, AttributeError, psutil.Error):
        return False
    _small[:] = cores
    return True


@contextmanager
def every_core() -> Iterator[None]:
    """Programs that are started in here may use the whole processor. They'd get Jarvis's own limit otherwise."""
    if not _small:
        yield
        return
    myself = psutil.Process()
    myself.cpu_affinity([])
    try:
        yield
    finally:
        myself.cpu_affinity(_small)


def open_detached(command: list[str]) -> None:
    """Start a program that may use every core and stays open when Jarvis closes."""
    with every_core():
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)


def open_path(target: str) -> None:
    """Open a file, folder or link with the program the user picked for it."""
    with every_core():
        os.startfile(target)


def open_app(app, files: Iterable[str] = ()) -> None:
    """Start it through its own shortcut. Nothing spoken ever reaches a shell, only a web address made by Jarvis."""
    target = app.link or str(app.path)
    with every_core():
        if target.startswith("shell:"):
            subprocess.Popen(["explorer.exe", target])
        elif files:
            os.startfile(target, arguments=subprocess.list2cmdline(files))
        else:
            os.startfile(target)


def command_lines() -> Iterable[str]:
    """The games that run, written the way they look on Linux."""
    for number in steam_games():
        yield f"SteamLaunch AppId={number}"
    running = programs()
    for name in epic_games(running):
        yield OTHER_GAME + name
    for pid, name in running.items():
        if name.lower() in ("java.exe", "javaw.exe"):
            try:
                yield " ".join(["javaw", *psutil.Process(pid).cmdline()[1:]])
            except (psutil.Error, OSError):
                continue  # it just closed, or belongs to someone else


EPIC = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
_paths: dict[tuple[int, str], str] = {}


def epic_games(running: dict[int, str], manifests: Path = EPIC) -> set[str]:
    """Epic writes down where each of its games is. A game is on when a program from its folder runs."""
    global _paths
    homes = {}
    for file in manifests.glob("*.item"):
        try:
            game = json.loads(file.read_text(errors="replace"))
            if "games" in game.get("AppCategories", ["games"]):
                homes[str(Path(game["InstallLocation"])).lower() + "\\"] = str(game["DisplayName"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    if not homes:
        return set()
    _paths = {key: _paths[key] if key in _paths else program_path(key[0]).lower() for key in running.items()}
    return {name for home, name in homes.items() if any(path.startswith(home) for path in _paths.values())}


def steam_games() -> list[str]:
    """Steam writes down which of its games run."""
    current = read_registry(STEAM, "RunningAppID")
    if not current:  # also right after a crash, when the list below may be out of date
        return []
    running = {str(current)}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STEAM + r"\Apps") as games:
            numbers = [winreg.EnumKey(games, place) for place in range(winreg.QueryInfoKey(games)[0])]
    except OSError:
        numbers = []
    return sorted(running | {n for n in numbers if read_registry(rf"{STEAM}\Apps\{n}", "Running")})


def cpu_times() -> dict[int, tuple[str, float]]:
    """Name and processor seconds used so far, for each process."""
    found = {}
    for pid, name in programs().items():
        try:
            used = psutil.Process(pid).cpu_times()
        except (psutil.Error, OSError):
            continue  # it just closed, or belongs to Windows itself
        found[pid] = (name.removesuffix(".exe"), used.user + used.system)
    return found


def memory_mb(pid: int) -> int:
    try:
        return psutil.Process(pid).memory_info().rss // 1024**2
    except (psutil.Error, OSError):
        return 0
