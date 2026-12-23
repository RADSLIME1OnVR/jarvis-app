"""Where the app lives on this PC: its menu entry, its commands and starting with the PC."""

import os
import shutil
import sys
from pathlib import Path

from ..pc import CONFIG_HOME, DATA_HOME, WINDOWS

HERE = Path(__file__).parent
ID = "jarvis-app"
MENU = DATA_HOME / "applications" / f"{ID}.desktop"
ICON = DATA_HOME / "icons" / "hicolor" / "scalable" / "apps" / f"{ID}.svg"
AUTOSTART = CONFIG_HOME / "autostart" / f"{ID}.desktop"
APPS = Path.home() / "Applications"
COMMANDS = Path.home() / ".local" / "bin"


def appimage() -> Path | None:
    """The file the user started, if this runs from an AppImage."""
    file = os.environ.get("JARVIS_APPIMAGE")
    return Path(file) if file else None


def command(*words: str) -> list[str]:
    """How to start another part of this same program."""
    if file := appimage():
        return [str(file), *words]
    return [sys.executable, "-m", "jarvis.start", *words]


def environment() -> dict[str, str]:
    """What other programs may see: not the choices this window made for itself."""
    return {k: v for k, v in os.environ.items() if k not in ("QT_QPA_PLATFORMTHEME", "QT_QUICK_CONTROLS_STYLE", "JARVIS_APPIMAGE", "JARVIS_BUNDLE")}


def _entry(words: list[str], more: str = "") -> str:
    quoted = " ".join('"' + w.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`").replace("%", "%%") + '"' for w in words)
    return (
        f"[Desktop Entry]\nType=Application\nName=Jarvis\nComment=Your voice assistant\nExec={quoted}\nIcon={ID}\n"
        f"Terminal=false\nCategories=Utility;\nStartupWMClass={ID}\n{more}"
    )


def in_menu() -> bool:
    file = appimage()
    return MENU.exists() and (file is None or file.resolve() == (APPS / "Jarvis.AppImage").resolve())


def add_to_menu() -> str:
    """Put the app where it can stay, with a menu entry, and make `jarvis` in a terminal start this one."""
    global_command = command("app")
    if file := appimage():
        home = APPS / "Jarvis.AppImage"
        APPS.mkdir(parents=True, exist_ok=True)
        if file.resolve() != home.resolve():
            new = home.with_suffix(".new")
            shutil.copy2(file, new)
            new.chmod(0o755)
            os.replace(new, home)  # also works while an older one is running
        os.environ["JARVIS_APPIMAGE"] = str(home)
        global_command = command("app")
        COMMANDS.mkdir(parents=True, exist_ok=True)
        for name in ("jarvis", "gamingjarvis"):
            link = COMMANDS / name
            if link.is_symlink() or not link.exists():  # never something the user wrote there
                link.unlink(missing_ok=True)
                link.symlink_to(home)
    ICON.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "icon.svg", ICON)
    MENU.parent.mkdir(parents=True, exist_ok=True)
    MENU.write_text(_entry(global_command))
    if AUTOSTART.exists():
        start_with_pc(True)
    return "Jarvis is in your app menu now."


def starts_with_pc() -> bool:
    return AUTOSTART.exists()


def start_with_pc(wanted: bool) -> None:
    if not wanted:
        AUTOSTART.unlink(missing_ok=True)
        return
    AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
    AUTOSTART.write_text(_entry(command("listen"), "X-KDE-autostart-after=panel\n"))


if WINDOWS:
    from ..windows.places import add_to_menu, command, in_menu, start_with_pc, starts_with_pc  # noqa: F811
