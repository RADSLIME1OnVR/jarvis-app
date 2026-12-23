"""Talk to the Jarvis that is already running, through signals that Windows keeps for this user."""

import ctypes
import os
import signal
import sys
import threading
from collections.abc import Callable

import psutil

from ..mute import RUNNING, WANTED_MODE
from .api import kernel32

MUTE, MODE, STOP = (rf"Local\jarvis-{what}" for what in ("mute", "mode", "stop"))
CHANGE_EVENT = 2


def alive(pid: int) -> bool:
    """Whether this is a running Jarvis. The number may belong to another program by now."""
    try:
        return "jarvis" in " ".join(psutil.Process(pid).cmdline()).lower()
    except (psutil.Error, OSError):
        return False


def take_requests(toggle_mute: Callable[[], None], set_mode: Callable[[str], None]) -> None:
    """Let other `jarvis` commands reach this one."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # so that everything is closed properly
    events = (ctypes.c_void_p * 3)(*(kernel32.CreateEventW(None, False, False, name) for name in (MUTE, MODE, STOP)))

    def wait() -> None:
        while True:
            which = kernel32.WaitForMultipleObjects(3, events, False, 0xFFFFFFFF)
            if which == 0:
                toggle_mute()
            elif which == 1:
                set_mode(WANTED_MODE.read_text())
            else:
                signal.raise_signal(signal.SIGTERM)
                return

    threading.Thread(target=wait, daemon=True).start()
    RUNNING.write_text(str(os.getpid()))


def _send(name: str) -> bool:
    try:
        pid = int(RUNNING.read_text())
    except (OSError, ValueError):
        return False
    if pid == os.getpid() or not alive(pid) or not (event := kernel32.OpenEventW(CHANGE_EVENT, False, name)):
        return False
    try:
        return bool(kernel32.SetEvent(event))
    finally:
        kernel32.CloseHandle(event)


def press_mute() -> str:
    return "Done." if _send(MUTE) else "Jarvis isn't running."


def stop_running() -> bool:
    """Close the running Jarvis."""
    return _send(STOP)


def switch_running(mode: str) -> bool:
    """Switch the running Jarvis to this mode. False if none is running."""
    WANTED_MODE.write_text(mode)
    return _send(MODE)
