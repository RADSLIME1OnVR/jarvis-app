"""A normal Windows notification, for when his screen is off."""

import winreg
from xml.sax.saxutils import escape

from .modern import ask_windows

ID = "Jarvis"
_known = False


def _introduce() -> None:
    """Windows only shows notifications from names it knows."""
    global _known
    if not _known:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{ID}") as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "Jarvis")
        _known = True


async def _show(message: str) -> None:
    from winrt.windows.data.xml.dom import XmlDocument
    from winrt.windows.ui.notifications import ToastNotification, ToastNotificationManager

    page = XmlDocument()
    page.load_xml(f'<toast><visual><binding template="ToastGeneric"><text>Jarvis</text><text>{escape(message)}</text></binding></visual><audio silent="true"/></toast>')
    note = ToastNotification(page)
    note.tag = "jarvis"  # each one replaces the one before
    ToastNotificationManager.create_toast_notifier_with_id(ID).show(note)


def popup(message: str) -> None:
    try:
        _introduce()
        ask_windows(_show(message))
    except Exception as error:  # he still says it, and it is in the window
        print(f"I couldn't show a notification: {error}", flush=True)
