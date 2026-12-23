"""Where Jarvis keeps his files, on Linux and on Windows."""

import os
import sys
import time
from pathlib import Path

WINDOWS = sys.platform == "win32"


def _folder(name: str, usual: Path) -> Path:
    return Path(os.environ.get(name) or usual)


if WINDOWS:
    _settings = _folder("APPDATA", Path.home() / "AppData" / "Roaming")
    _local = _folder("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    CONFIG_HOME, DATA_HOME, STATE_HOME = _settings, _local, _local
    CACHE = _local / "jarvis" / "cache"
    RUNTIME = _local / "jarvis" / "running"
    RUNTIME.mkdir(parents=True, exist_ok=True)
else:
    CONFIG_HOME = _folder("XDG_CONFIG_HOME", Path.home() / ".config")
    DATA_HOME = _folder("XDG_DATA_HOME", Path.home() / ".local" / "share")
    STATE_HOME = _folder("XDG_STATE_HOME", Path.home() / ".local" / "state")
    CACHE = Path.home() / ".cache" / "jarvis"
    RUNTIME = _folder("XDG_RUNTIME_DIR", Path("/tmp"))


def replace(new: Path, old: Path) -> None:
    """Put a finished file in the place of an old one."""
    for tries in range(20, -1, -1):
        try:
            return os.replace(new, old)
        except PermissionError:  # on Windows, while another program reads the old one
            if not WINDOWS or not tries:
                raise
            time.sleep(0.01)
