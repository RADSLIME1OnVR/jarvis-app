"""Find installed apps: the Start menu's shortcuts, apps from the Microsoft Store and Steam games."""

import json
import re
import subprocess
import threading
import time
from pathlib import Path

from ..apps import App, normalize
from ..pc import CACHE
from ..process import QUIET
from ..steam import installed_games
from .files import START_MENUS, shortcut_target

STORE = CACHE / "store-apps.json"
FRESH = 600  # seconds before looking in the Store again, which takes a second or two
NOT_APPS = re.compile(r"\b(?:uninstall\w*|deinstall\w*|remove|readme|read me|release notes|documentation|manual|license|website|web site|help|faqs?)\b", re.IGNORECASE)
ALWAYS = [
    App("File Explorer", Path("File Explorer"), "explorer", "Files and folders", "explorer.exe"),
    App("Settings", Path("Settings"), "systemsettings", "Windows settings", "ms-settings:"),
    App("Task Manager", Path("Task Manager"), "taskmgr", "", "taskmgr.exe"),
    App("Notepad", Path("Notepad"), "notepad", "", "notepad.exe"),
    App("Command Prompt", Path("Command Prompt"), "cmd", "", "cmd.exe"),
]
_targets: dict[tuple[Path, int], str] = {}  # reading a shortcut takes a moment, so do it once
_looking: threading.Thread | None = None


def _look_in_store() -> None:
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; ConvertTo-Json @(Get-StartApps | Where-Object { $_.AppID -like '*!*' })"
    try:
        found = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, check=True, timeout=30, **QUIET).stdout
        apps = {str(a["Name"]): str(a["AppID"]) for a in json.loads(found.decode("utf-8-sig") or "[]")}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(apps))


def store_apps() -> dict[str, str]:
    """Names and ids. The list from last time is used while a new one is made."""
    global _looking
    try:
        age = time.time() - STORE.stat().st_mtime
    except OSError:
        age = None
    if (age is None or age > FRESH) and not (_looking and _looking.is_alive()):
        _looking = threading.Thread(target=_look_in_store, daemon=True)
        _looking.start()
        if age is None:
            _looking.join(15)
    try:
        return json.loads(STORE.read_text())
    except (OSError, ValueError):
        return {}


def _window_program(shortcut: Path) -> str | None:
    """The program that will own the window, "discord" for example. None if this shortcut isn't an app."""
    key = (shortcut, shortcut.stat().st_mtime_ns)
    if key not in _targets:
        target, words = shortcut_target(shortcut)
        # Discord and others start through an updater that is told the real program.
        real = re.search(r'--processStart(?:=|\s+)"?([^"\s]+)\.exe', words, re.IGNORECASE)
        if real:
            _targets[key] = real[1].lower()
        elif not target:  # made by Windows itself or by an installer; it still opens
            _targets[key] = ""
        else:
            _targets[key] = Path(target.replace("\\", "/")).stem.lower() if target.lower().endswith((".exe", ".bat", ".cmd", ".jar")) else "?"
    return None if _targets[key] == "?" else _targets[key]


def find_apps(menus: list[Path] | None = None) -> list[App]:
    apps: dict[str, App] = {}
    for menu in START_MENUS if menus is None else menus:
        for path in sorted(menu.rglob("*.lnk")):
            if NOT_APPS.search(path.stem):
                continue
            try:
                program = _window_program(path)
            except OSError:
                continue
            if program is not None:
                apps.setdefault(normalize(path.stem), App(path.stem, path, program))
        for path in sorted(menu.rglob("*.url")):  # many game launchers make these
            apps.setdefault(normalize(path.stem), App(path.stem, path, path.stem))
    if menus is None:
        for name, number in store_apps().items():
            apps.setdefault(normalize(name), App(name, Path(name), "", "", f"shell:AppsFolder\\{number}"))
        for name, number in installed_games().items():
            apps[normalize(name)] = App(name, Path(name), name, "Game on Steam", f"steam://rungameid/{number}")
    for app in ALWAYS:
        apps.setdefault(normalize(app.name), app)
    return list(apps.values())
