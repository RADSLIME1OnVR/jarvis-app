"""Headset or speakers, brightness, and locking or shutting down Windows."""

import ctypes
import subprocess
from ctypes import wintypes

from ..hardware import Device
from ..process import open_path

QUIET = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
OUTPUTS, INPUTS, ACTIVE = 0, 1, 1
MONITOR = wintypes.HANDLE


def _audio():
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    return AudioUtilities


def devices(microphone: bool) -> list[Device]:
    audio = _audio()
    flow = INPUTS if microphone else OUTPUTS
    try:
        now = audio.GetDeviceEnumerator().GetDefaultAudioEndpoint(flow, 0).GetId()
    except Exception:  # none at all
        return []
    return [Device(d.id, d.FriendlyName, current=d.id == now) for d in audio.GetAllDevices(flow, ACTIVE) if d.FriendlyName]


def use(device: Device, microphone: bool) -> None:
    from pycaw.constants import ERole

    try:
        _audio().SetDefaultDevice(device.id, [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
    except Exception as error:
        raise OSError(str(error)) from error


def _settings(page: str) -> None:
    try:
        open_path(f"ms-settings:{page}")
    except OSError:
        pass


def bluetooth(on: bool) -> str:
    _settings("bluetooth")
    return f"On Windows I can't turn Bluetooth {'on' if on else 'off'} myself, so I opened its settings for you."


def connect(wanted: str, on: bool) -> str:
    _settings("bluetooth")
    return f"I can't {'connect' if on else 'disconnect'} Bluetooth devices on Windows, so I opened the settings for you."


class _Physical(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("name", wintypes.WCHAR * 128)]


def change_brightness(level: int | None, step: int) -> list[int]:
    """Monitors answer over their cable (DDC/CI). A laptop's own screen goes through Windows instead."""
    user32, dxva2 = ctypes.WinDLL("user32"), ctypes.WinDLL("dxva2")
    screens: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    def each(screen, *_) -> bool:
        screens.append(screen)
        return True

    user32.EnumDisplayMonitors(None, None, each, 0)
    done = []
    for screen in screens:
        count = wintypes.DWORD()
        if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(screen), ctypes.byref(count)) or not count.value:
            continue
        monitors = (_Physical * count.value)()
        if not dxva2.GetPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(screen), count, monitors):
            continue
        for monitor in monitors:
            least, now, most = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
            handle = wintypes.HANDLE(monitor.handle)
            if dxva2.GetMonitorBrightness(handle, ctypes.byref(least), ctypes.byref(now), ctypes.byref(most)) and most.value > least.value:
                room = most.value - least.value
                wanted = max(0, min(100, level if level is not None else round(100 * (now.value - least.value) / room) + step))
                if dxva2.SetMonitorBrightness(handle, least.value + round(room * wanted / 100)):
                    done.append(wanted)
        dxva2.DestroyPhysicalMonitors(count, monitors)
    return done or _laptop(level, step)


def _laptop(level: int | None, step: int) -> list[int]:
    wanted = str(int(level)) if level is not None else f"[Math]::Max(0,[Math]::Min(100,$now+({int(step)})))"
    script = (
        "$ErrorActionPreference='Stop'; $now=(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness;"
        f"$to={wanted}; Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=[uint32]1;Brightness=[byte]$to}} | Out-Null; $to"
    )
    try:
        answer = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=15, check=True, **QUIET).stdout
        return [int(answer.split()[-1])]
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return []


def lock() -> bool:
    return bool(ctypes.WinDLL("user32").LockWorkStation())


def sleep() -> bool:
    return bool(ctypes.WinDLL("powrprof").SetSuspendState(False, False, False))


def batteries() -> list[tuple[str, str, int, bool]]:
    """Only the laptop's own. Windows doesn't tell other programs about controllers and headsets."""
    import psutil

    found = psutil.sensors_battery()
    return [("The PC", "computer", round(found.percent), bool(found.power_plugged))] if found else []


def empty_trash() -> bool:
    quietly = 1 | 2 | 4  # no question, no window, no sound
    # It also says no when the bin is empty already.
    return ctypes.WinDLL("shell32").SHEmptyRecycleBinW(None, None, quietly) in (0, -2147418113)


def power(what: str) -> bool:
    """Without force, so an app with unsaved work can still stop it."""
    how = ["/l"] if what == "log out" else ["/r" if what == "restart" else "/s", "/t", "5"]
    return subprocess.run(["shutdown", *how], capture_output=True, timeout=10, check=False, **QUIET).returncode == 0
