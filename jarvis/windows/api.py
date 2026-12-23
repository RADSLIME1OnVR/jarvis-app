"""Windows's own functions, called directly, so they need no extra programs."""

import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
kernel32.OpenProcess.restype = kernel32.CreateEventW.restype = kernel32.OpenEventW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
for name in ("GetForegroundWindow", "GetWindow"):
    getattr(user32, name).restype = wintypes.HWND
for name in ("IsWindowVisible", "IsIconic", "GetWindowTextLengthW", "SetForegroundWindow", "BringWindowToTop"):
    getattr(user32, name).argtypes = [wintypes.HWND]
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

GW_OWNER, GWL_EXSTYLE, WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = 4, -20, 0x80, 0x40000
DWM_FRAME, DWM_CLOAKED = 9, 14
SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9
WM_CLOSE = 0x10

# ---- programs


class _Process(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("used", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
        ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260),
    ]  # fmt: skip


kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
for name in ("Process32FirstW", "Process32NextW"):
    getattr(kernel32, name).argtypes = [wintypes.HANDLE, ctypes.POINTER(_Process)]


def programs() -> dict[int, str]:
    """The number and file name of everything that runs. Quick enough to ask every few seconds."""
    found, one = {}, _Process(size=ctypes.sizeof(_Process))
    list_ = kernel32.CreateToolhelp32Snapshot(2, 0)
    more = kernel32.Process32FirstW(list_, ctypes.byref(one))
    while more:
        if one.pid:  # number 0 is Windows doing nothing
            found[one.pid] = one.name
        more = kernel32.Process32NextW(list_, ctypes.byref(one))
    kernel32.CloseHandle(list_)
    return found


def program_path(pid: int) -> str:
    """Where a running program is on the disk. Empty if Windows won't say."""
    process = kernel32.OpenProcess(0x1000, False, pid)
    if not process:
        return ""
    try:
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return path.value if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)) else ""
    finally:
        kernel32.CloseHandle(process)


# ---- keys

VK = {"shift": 0x10, "ctrl": 0x11, "alt": 0x12, "win": 0x5B, "enter": 0x0D, "left": 0x25, "right": 0x27, "f11": 0x7A, "next": 0xB0, "previous": 0xB1, "play": 0xB3, "nothing": 0xE8}
EXTENDED, UP, UNICODE, SCANCODE = 1, 2, 4, 8


class _Key(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _Mouse(ctypes.Structure):  # the largest kind of input, which decides the size
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _Either(ctypes.Union):
    _fields_ = [("key", _Key), ("mouse", _Mouse)]


class _Input(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("it", _Either)]


def send_key(vk: int = 0, scan: int = 0, flags: int = 0) -> bool:
    """Press a key, or let it go with UP. False if Windows refused, such as for a window that runs as administrator."""
    event = _Input(1, _Either(key=_Key(vk, scan, flags, 0, 0)))
    return user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) == 1


def press(*names: str) -> None:
    """A shortcut of keys from VK or single letters, such as press("win", "d")."""
    codes = [VK.get(name) or ord(name.upper()) for name in names]
    more = [EXTENDED if name in ("win", "left", "right", "next", "previous", "play") else 0 for name in names]
    for code, flag in zip(codes, more):
        send_key(code, flags=flag)
    time.sleep(0.05)
    for code, flag in reversed(list(zip(codes, more))):
        send_key(code, flags=flag | UP)


# ---- windows


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    program: str  # "discord" for Discord.exe


def _program(handle: int) -> str:
    number = wintypes.DWORD()
    user32.GetWindowThreadProcessId(handle, ctypes.byref(number))
    return Path(program_path(number.value)).stem.lower()


def _title(handle: int) -> str:
    text = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(handle) + 1)
    user32.GetWindowTextW(handle, text, len(text))
    return text.value


def _in_taskbar(handle: int) -> bool:
    if not user32.IsWindowVisible(handle) or not user32.GetWindowTextLengthW(handle):
        return False
    style = user32.GetWindowLongW(handle, GWL_EXSTYLE)
    if style & WS_EX_TOOLWINDOW or (user32.GetWindow(handle, GW_OWNER) and not style & WS_EX_APPWINDOW):
        return False
    hidden = wintypes.DWORD()  # Store apps that sleep, and windows on another desktop
    dwmapi.DwmGetWindowAttribute(handle, DWM_CLOAKED, ctypes.byref(hidden), 4)
    return hidden.value in (0, 2)  # 2 is another virtual desktop, where going to it is fine


def windows() -> list[Window]:
    """All windows with a place in the taskbar, the front one first."""
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(handle: int, _: int) -> bool:
        if _in_taskbar(handle):
            found.append(handle)
        return True

    user32.EnumWindows(each, 0)
    return [Window(h, _title(h), _program(h)) for h in found]


def active() -> Window | None:
    handle = user32.GetForegroundWindow()
    return Window(handle, _title(handle), _program(handle)) if handle and _in_taskbar(handle) else None


def bring_to_front(handle: int) -> bool:
    if user32.IsIconic(handle):
        user32.ShowWindow(handle, SW_RESTORE)
    # Windows only lets a program change the front window right after it got input, so give it a key that does nothing.
    send_key(VK["nothing"])
    send_key(VK["nothing"], flags=UP)
    for _ in range(5):
        if user32.GetForegroundWindow() == handle:
            return True
        user32.BringWindowToTop(handle)
        user32.SetForegroundWindow(handle)
        time.sleep(0.05)
    return user32.GetForegroundWindow() == handle


def real_pixels() -> None:
    """Measure in real pixels, also when Windows shows everything bigger."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


def frame(handle: int) -> tuple[int, int, int, int]:
    """Left, top, right and bottom of what the user sees of this window, without its invisible border."""
    box = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(handle, DWM_FRAME, ctypes.byref(box), ctypes.sizeof(box)):
        user32.GetWindowRect(handle, ctypes.byref(box))
    return box.left, box.top, box.right, box.bottom


class _Monitor(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def fill_half(handle: int, right: bool) -> bool:
    """Give the window the left or right half of its screen, above the taskbar."""
    real_pixels()
    user32.ShowWindow(handle, SW_RESTORE)
    screen = _Monitor(size=ctypes.sizeof(_Monitor))
    if not user32.GetMonitorInfoW(wintypes.HMONITOR(user32.MonitorFromWindow(handle, 2)), ctypes.byref(screen)):
        return False
    outer, seen, work = wintypes.RECT(), frame(handle), screen.work
    user32.GetWindowRect(handle, ctypes.byref(outer))
    half = (work.right - work.left) // 2
    left, top = work.left + half * right - (seen[0] - outer.left), work.top - (seen[1] - outer.top)
    wide = half + (seen[0] - outer.left) + (outer.right - seen[2])
    tall = work.bottom - work.top + (seen[1] - outer.top) + (outer.bottom - seen[3])
    return bool(user32.SetWindowPos(handle, None, left, top, wide, tall, 0x0014))  # keep the order, don't activate


user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [wintypes.HANDLE], ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
kernel32.GlobalAlloc.argtypes, kernel32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HANDLE
kernel32.GlobalFree.argtypes = [wintypes.HANDLE]
user32.SetClipboardData.argtypes, user32.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE


def _open_clipboard() -> bool:
    for _ in range(5):  # another program may be using it
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.05)
    return False


def copy(text: str) -> bool:
    """Put text on the clipboard."""
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    memory = kernel32.GlobalAlloc(2, size)  # Windows owns it once the clipboard has it
    if not memory:
        return False
    ctypes.memmove(kernel32.GlobalLock(memory), data, size)
    kernel32.GlobalUnlock(memory)
    if _open_clipboard():
        try:
            user32.EmptyClipboard()
            if user32.SetClipboardData(13, memory):
                return True
        finally:
            user32.CloseClipboard()
    kernel32.GlobalFree(memory)
    return False


def clipboard() -> str:
    """The text the user copied, or nothing."""
    if not _open_clipboard():
        return ""
    try:
        data = user32.GetClipboardData(13)  # text
        place = kernel32.GlobalLock(data) if data else None
        if not place:
            return ""
        try:
            return ctypes.wstring_at(place)
        finally:
            kernel32.GlobalUnlock(data)
    finally:
        user32.CloseClipboard()
