"""A small picture next to the clock while he runs in the background. A click opens the window, the middle button mutes him.

It talks to the desktop directly, so no window toolkit has to stay in memory for it. Linux only.
"""

import gzip
import os
import threading
from collections.abc import Callable
from pathlib import Path

from . import state
from .history import note_error
from .pc import WINDOWS

PATH, FACE = "/StatusNotifierItem", "org.kde.StatusNotifierItem"
PROPERTIES = "org.freedesktop.DBus.Properties"
WATCHER = "org.kde.StatusNotifierWatcher"
SIZE = 48
PICTURES = Path(__file__).parent / "app" / "tray.gz"  # two pictures of SIZE x SIZE, four bytes a dot: listening and muted


def words(now: dict) -> str:
    return "Learning your voice" if now.get("lesson") else "Muted" if now.get("muted") else "Watching your screen" if now.get("watching") else "Listening, in gaming mode" if now.get("gaming") else "Listening"


def properties(now: dict) -> dict[str, tuple[str, object]]:
    pictures = gzip.decompress(PICTURES.read_bytes())
    one = SIZE * SIZE * 4
    picture = [(SIZE, SIZE, pictures[one:] if now.get("muted") else pictures[:one])]
    return {
        "Category": ("s", "ApplicationStatus"), "Id": ("s", "jarvis"), "Title": ("s", "Jarvis"), "Status": ("s", "Active"), "WindowId": ("i", 0),
        "IconName": ("s", ""), "IconPixmap": ("a(iiay)", picture), "OverlayIconName": ("s", ""), "AttentionIconName": ("s", ""), "ItemIsMenu": ("b", False),
        "ToolTip": ("(sa(iiay)ss)", ("", [], "Jarvis", words(now))),
    }  # fmt: skip


def open_window() -> None:
    from .app import places
    from .process import open_detached

    open_detached(places.command("app"))


def show(toggle_mute: Callable[[], None]) -> None:
    if WINDOWS or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return

    def stay() -> None:
        try:
            _stay(toggle_mute)
        except Exception as error:  # he works without it
            note_error("the picture next to the clock", error)

    threading.Thread(target=stay, daemon=True).start()


def _stay(toggle_mute: Callable[[], None]) -> None:
    from jeepney import DBusAddress, HeaderFields, MatchRule, MessageType, message_bus, new_error, new_method_call, new_method_return, new_signal
    from jeepney.io.blocking import open_dbus_connection

    connection = open_dbus_connection(bus="SESSION")
    here = DBusAddress(PATH, interface=FACE)

    def register() -> None:
        connection.send(new_method_call(DBusAddress("/StatusNotifierWatcher", WATCHER, WATCHER), "RegisterStatusNotifierItem", "s", (connection.unique_name,)))

    # The panel may come later than he does, or start again.
    rule = MatchRule(type="signal", sender=message_bus.bus_name, interface=message_bus.interface, member="NameOwnerChanged", path=message_bus.object_path)
    rule.add_arg_condition(0, WATCHER)
    connection.send_and_get_reply(message_bus.AddMatch(rule), timeout=5)
    register()
    shown = words(state.now())
    while True:
        try:
            message = connection.receive(timeout=1.0)
        except TimeoutError:
            if (new := words(state.now())) != shown:
                shown = new
                connection.send(new_signal(here, "NewIcon"))
                connection.send(new_signal(here, "NewToolTip"))
            continue
        fields = message.header.fields
        what = fields.get(HeaderFields.member)
        if message.header.message_type == MessageType.signal:
            if what == "NameOwnerChanged" and message.body[2]:
                register()
            continue
        if message.header.message_type != MessageType.method_call:
            continue
        if fields.get(HeaderFields.interface) == PROPERTIES and what == "GetAll":
            connection.send(new_method_return(message, "a{sv}", (properties(state.now()),)))
        elif fields.get(HeaderFields.interface) == PROPERTIES and what == "Get" and message.body[1] in (known := properties(state.now())):
            connection.send(new_method_return(message, "v", (known[message.body[1]],)))
        elif what in ("Activate", "ContextMenu", "SecondaryActivate", "Scroll"):
            connection.send(new_method_return(message))
            if what == "SecondaryActivate":
                toggle_mute()
            elif what != "Scroll":
                open_window()
        else:
            connection.send(new_error(message, "org.freedesktop.DBus.Error.UnknownMethod"))
