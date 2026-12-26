"""Talk to the Jarvis that is already running: mute it, or switch its mode."""

import os
import signal
import sys
from collections.abc import Callable
from pathlib import Path

from .pc import RUNTIME, WINDOWS

if WINDOWS:
    import msvcrt
else:
    import fcntl

RUNNING = RUNTIME / "jarvis.pid"
WANTED_MODE = RUNNING.with_name("jarvis.mode")
LESSON = RUNNING.with_name("jarvis.lesson")  # the number of the program that the user reads sentences to right now
LOCK = RUNNING.with_name("jarvis.lock")
_lock = None  # open for as long as this Jarvis runs


def take_requests(toggle_mute: Callable[[], None], set_mode: Callable[[str], None]) -> None:
    """Let other `jarvis` commands reach this one."""
    signal.signal(signal.SIGUSR1, lambda *_: toggle_mute())
    signal.signal(signal.SIGUSR2, lambda *_: set_mode(WANTED_MODE.read_text()))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # so that everything is closed properly
    RUNNING.write_text(str(os.getpid()))


def only_one() -> bool:
    """Claim the place of the one listening Jarvis, also while it is still loading. False if another one has it.

    The system gives the place back when this program ends, even after a crash.
    """
    global _lock
    if _lock:
        return True
    file = LOCK.open("a+b")
    try:
        if WINDOWS:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        file.close()
        return False
    _lock = file
    return True


def alive(pid: int) -> bool:
    """Whether this is a running Jarvis. The number may belong to another program by now."""
    return b"jarvis" in Path(f"/proc/{pid}/cmdline").read_bytes()


def _send(number: int) -> bool:
    try:
        pid = int(RUNNING.read_text())
        if pid == os.getpid() or not alive(pid):  # the signal would close any other program
            return False
        os.kill(pid, number)
    except (OSError, ValueError):
        return False
    return True


def press_mute() -> str:
    return "Done." if _send(signal.SIGUSR1) else "Jarvis isn't running."


def lesson() -> bool:
    """Whether the user reads sentences to teach him his voice right now."""
    try:
        return alive(int(LESSON.read_text()))
    except (OSError, ValueError):
        return False


def stop_running() -> bool:
    """Close the running Jarvis."""
    return _send(signal.SIGTERM)


def switch_running(mode: str) -> bool:
    """Switch the running Jarvis to this mode. False if none is running."""
    WANTED_MODE.write_text(mode)
    return _send(signal.SIGUSR2)


if WINDOWS:
    from .windows.requests import alive, press_mute, stop_running, switch_running, take_requests  # noqa: F811
