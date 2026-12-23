"""Keep Jarvis out of the way of games, without holding back the apps it opens."""

import os
import subprocess
from pathlib import Path

from .pc import WINDOWS

ALL_CORES = set() if WINDOWS else os.sched_getaffinity(0)
# Programs without a window of their own would flash a black one on Windows.
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
# Newer Intel processors list their small "efficiency" cores here. Games use the big ones.
SMALL_CORES = Path("/sys/devices/cpu_atom/cpus")


def parse_cores(text: str) -> set[int]:
    """Read a list such as "16-23,30"."""
    cores: set[int] = set()
    for part in text.strip().split(","):
        first, _, last = part.partition("-")
        if first.isdigit():
            cores |= set(range(int(first), int(last or first) + 1))
    return cores


def use_small_cores() -> bool:
    """Run Jarvis on the efficiency cores, if this processor has them. Call before loading models."""
    try:
        cores = parse_cores(SMALL_CORES.read_text()) & ALL_CORES
        if len(cores) < 4:
            return False
        os.sched_setaffinity(0, cores)
    except OSError:
        return False
    return True


def open_detached(command: list[str]) -> None:
    """Start a program that may use every core and stays open when Jarvis closes."""
    subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        preexec_fn=lambda: os.sched_setaffinity(0, ALL_CORES),
    )


def open_path(target: str) -> None:
    """Open a file, folder or link with the program the user picked for it."""
    open_detached(["gio", "open", target])


if WINDOWS:
    from .windows.process import open_detached, open_path, use_small_cores  # noqa: F811
