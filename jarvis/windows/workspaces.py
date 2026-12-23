"""Where every window is, and moving it back there."""

import ctypes
from ctypes import wintypes

from . import api

user32 = api.user32


def _whole(handle: int) -> bool:
    """Whether it fills the screen, taskbar included."""
    screen = api._Monitor(size=ctypes.sizeof(api._Monitor))
    if not user32.GetMonitorInfoW(wintypes.HMONITOR(user32.MonitorFromWindow(handle, 2)), ctypes.byref(screen)):
        return False
    return api.frame(handle) == (screen.all.left, screen.all.top, screen.all.right, screen.all.bottom)


def open_windows() -> list[dict]:
    api.real_pixels()
    found = []
    for window in reversed(api.windows()):
        small, big = bool(user32.IsIconic(window.handle)), bool(user32.IsZoomed(window.handle))
        left, top, right, bottom = api.frame(window.handle)
        found.append({
            "names": [window.program], "title": window.title, "place": [left, top, right - left, bottom - top],
            "small": small, "big": big, "whole": not small and not big and _whole(window.handle), "desktop": "",
        })  # fmt: skip
    return found


def put(wanted: list[dict]) -> int:
    api.real_pixels()
    used: set[int] = set()
    for saved in wanted:
        fits = [w for w in api.windows() if w.handle not in used and w.program in saved["names"]]
        if not fits:
            continue
        window = next((w for w in fits if w.title == saved["title"]), fits[0])
        used.add(window.handle)
        if saved["whole"]:
            continue  # the app has to do that by itself
        if saved["small"]:  # Windows doesn't tell where a small one was
            user32.ShowWindow(window.handle, api.SW_MINIMIZE)
            continue
        user32.ShowWindow(window.handle, api.SW_RESTORE)
        left, top, wide, tall = saved["place"]
        outer, seen = wintypes.RECT(), api.frame(window.handle)
        user32.GetWindowRect(window.handle, ctypes.byref(outer))
        user32.SetWindowPos(
            window.handle, None, left - (seen[0] - outer.left), top - (seen[1] - outer.top),
            wide + (seen[0] - outer.left) + (outer.right - seen[2]), tall + (seen[1] - outer.top) + (outer.bottom - seen[3]), 0x0014,
        )  # fmt: skip
        if saved["big"]:
            user32.ShowWindow(window.handle, api.SW_MAXIMIZE)
    return len(used)
