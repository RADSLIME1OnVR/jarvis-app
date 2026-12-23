"""Read what the user copied. Only when they ask for something that needs it."""

import subprocess

from jeepney import DBusAddress, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection

from .pc import WINDOWS

KLIPPER = DBusAddress("/klipper", "org.kde.klipper", "org.kde.klipper.klipper")


def clipboard() -> str:
    """The copied text, or nothing."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            answer = bus.send_and_get_reply(new_method_call(KLIPPER, "getClipboardContents"), timeout=2)
            if answer.header.message_type is not MessageType.error:
                return str(answer.body[0])
    except (OSError, KeyError, ValueError, RuntimeError, IndexError):
        pass
    try:  # without KDE's clipboard
        return subprocess.run(["wl-paste", "--no-newline"], capture_output=True, timeout=2).stdout.decode(errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""


if WINDOWS:
    from .windows.api import clipboard  # noqa: F811
