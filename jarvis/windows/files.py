"""Special folders, shortcuts and Steam's folder, as Windows knows them."""

import ctypes
import os
import uuid
import winreg
from pathlib import Path

KINDS = {
    "DESKTOP": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "DOCUMENTS": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "DOWNLOAD": "374DE290-123F-4565-9164-39C4925E467B",
    "MUSIC": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "PICTURES": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "VIDEOS": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}


def desktop_folder(kind: str) -> Path | None:
    """Where the user keeps "PICTURES" and the like, also after moving it to another disk or OneDrive."""
    if kind not in KINDS:
        return None
    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    place = ctypes.c_wchar_p()
    name = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(KINDS[kind]).bytes_le)
    try:
        if shell32.SHGetKnownFolderPath(ctypes.byref(name), 0, None, ctypes.byref(place)) or not place.value:
            return None
        return Path(place.value)
    finally:
        ole32.CoTaskMemFree(place)


def read_registry(key: str, name: str) -> object:
    """A value of this user, or None."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as place:
            return winreg.QueryValueEx(place, name)[0]
    except OSError:
        return None


START_MENUS = [
    Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
]
STEAM = (str(read_registry(r"Software\Valve\Steam", "SteamPath") or r"C:\Program Files (x86)\Steam"),)


def shortcut_target(shortcut: Path) -> tuple[str, str]:
    """The program a shortcut starts and the words it gives it. Empty if Windows won't say."""
    import comtypes
    from comtypes.persist import IPersistFile
    from comtypes.shelllink import IShellLinkW, ShellLink

    comtypes.CoInitialize()  # each thread needs this once, and more often does no harm
    try:
        link = comtypes.CoCreateInstance(ShellLink._reg_clsid_, interface=IShellLinkW)
        link.QueryInterface(IPersistFile).Load(str(shortcut), 0)
        return link.GetPath(0), link.GetArguments()
    except (OSError, comtypes.COMError):
        return "", ""
