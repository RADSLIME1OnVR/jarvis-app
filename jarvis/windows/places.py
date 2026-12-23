"""How to start the parts of this program, and starting with Windows. The installer makes the Start menu entry."""

import os
import subprocess
import sys
import time
import winreg
from pathlib import Path

from .. import state

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Jarvis"


def command(*words: str, python: str = "pythonw.exe") -> list[str]:
    """How to start another part of this same program. pythonw.exe has no black window."""
    installed = os.environ.get("JARVIS_BUNDLE")
    start = ["-I", str(Path(installed) / "jarvis-boot.py")] if installed else ["-m", "jarvis.start"]
    return [str(Path(sys.executable).with_name(python)), "-X", "utf8", *start, *words]


def in_terminal(*words: str) -> None:
    """Run a part that asks questions, in a window of its own that stays until a key is pressed."""
    subprocess.Popen(command(*words, python="python.exe"), creationflags=subprocess.CREATE_NEW_CONSOLE, env=os.environ | {"JARVIS_WAIT": "1"})


def start_again(*parts: list[str] | None) -> None:
    for _ in range(50):  # the old one says goodbye first
        if not state.read():
            break
        time.sleep(0.1)
    for words in parts:
        if words:
            subprocess.Popen(command(*words), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=Path.home())


def in_menu() -> bool:
    return True


def add_to_menu() -> str:
    return "Jarvis is already in your Start menu."


def starts_with_pc() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
    except OSError:
        return False


def start_with_pc(wanted: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if wanted:
            # Windows shows the name and picture of the program in its list of startup apps.
            program = os.environ.get("JARVIS_PROGRAM")
            words = [program, "listen"] if program else command("listen")
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(words))
        elif starts_with_pc():
            winreg.DeleteValue(key, NAME)
