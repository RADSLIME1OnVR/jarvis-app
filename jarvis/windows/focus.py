"""Bring an app's window to the front, and read what the windows are called."""

import re
import threading
import time

from . import api
from .files import read_registry

LOOK_EVERY = 0.2  # seconds
NEW_WINDOWS = 30  # seconds in which a new window of an app that was just opened comes to the front


def matches(window: api.Window, app_id: str, program: str) -> bool:
    """app_id is the app's name in the Start menu."""
    if program and window.program == program.lower():
        return True
    if window.program in BROWSERS and app_id.lower() not in window.title.lower().rsplit(" - ", 1)[-1]:
        return False  # a web page about Spotify isn't Spotify
    name, title = app_id.lower(), window.title.lower()
    return title == name or title.endswith((f" - {name}", f" — {name}", f" | {name}")) or title.startswith((f"{name} - ", f"{name} | "))


BROWSERS = ("chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "zen")


class Watcher:
    """Goes to the app's open window, or notices when it gets one. Start this before launching the app.

    With new=True, windows that are already open are left alone.
    """

    def __init__(self, app_id: str, wm_class: str = "", new: bool = False) -> None:
        global _away
        _away += 1
        self.app_id, self.program = app_id, wm_class
        open_now = [w for w in api.windows() if matches(w, app_id, wm_class)]
        self.known = {w.handle for w in open_now}
        self.was_open = bool(open_now) and not new
        self.found = threading.Semaphore(0)
        if self.was_open:
            api.bring_to_front(open_now[0].handle)
        else:
            threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self) -> None:
        end = time.monotonic() + NEW_WINDOWS
        while time.monotonic() < end:
            for window in api.windows():
                if window.handle not in self.known and matches(window, self.app_id, self.program):
                    self.known.add(window.handle)
                    api.bring_to_front(window.handle)
                    self.found.release()
            time.sleep(LOOK_EVERY)

    def wait_until_open(self, seconds: float) -> bool:
        return self.found.acquire(timeout=seconds)

    def __enter__(self) -> "Watcher":
        return self

    def __exit__(self, *_: object) -> None:
        pass


_away = 0  # goes up when something else should happen with the windows


def keep_away(app_id: str, wm_class: str = "", seconds: float = 8) -> None:
    """For this many seconds, the app doesn't get in front of what the user is doing. If he is using it right now, it stays."""
    global _away
    _away += 1
    mine, before = _away, api.active()
    if before and matches(before, app_id, wm_class):
        return
    open_now = {w.handle: bool(api.user32.IsIconic(w.handle)) for w in api.windows() if matches(w, app_id, wm_class)}

    def watch() -> None:
        end, left = time.monotonic() + seconds, 4
        while time.monotonic() < end and left and mine == _away:
            front = api.active()
            if front and matches(front, app_id, wm_class):
                left -= 1
                if open_now.get(front.handle, True):
                    api.user32.ShowWindow(front.handle, api.SW_MINIMIZE)
                if before:
                    api.bring_to_front(before.handle)
            time.sleep(0.1)

    threading.Thread(target=watch, daemon=True).start()


def switch_to(app_id: str, wm_class: str = "", new: bool = False) -> bool:
    """Go to the app's open window. False if it has none, so the caller should launch it."""
    return Watcher(app_id, wm_class, new).was_open


def active_title() -> str:
    """The title of the window in use, such as "#general | Zorchard - Discord". Empty if unknown."""
    window = api.active()
    return window.title if window else ""


def window_titles() -> list[str]:
    """The titles of all windows, the one in use first."""
    return [active_title(), *(w.title for w in api.windows())]


def default_browser() -> str:
    """Its name, the way its window ends."""
    chosen = str(read_registry(r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice", "ProgId") or "")
    known = {"chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Mozilla Firefox", "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi"}
    return next((name for part, name in known.items() if re.search(part, chosen, re.IGNORECASE)), "")
