"""Bring an app's window to the front on KDE Plasma.

Wayland doesn't let programs steal focus, so Jarvis asks KDE's window manager to do it.
"""

import json
import re
import time

from jeepney import DBusAddress, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection

from .pc import CACHE, WINDOWS

NO_KDE = (OSError, KeyError, ValueError, RuntimeError)  # no session bus, no KWin, or no answer in time
SCRIPTS = CACHE / "kwin"

# Raises a window the app already has and tells Jarvis whether there was one.
# Then raises any window the app opens in the next 30 seconds.
SCRIPT = """
const names = %(names)s;
const wantNew = %(new)s;
const started = Date.now();
function tell(open) {
    callDBus("%(reply_to)s", "/", "org.jarvis.Focus", "Result", open);
}
function matches(w) {
    if (!w.normalWindow || w.skipTaskbar) return false;
    return [w.desktopFileName, w.resourceClass].some(n => names.includes(String(n).toLowerCase()));
}
function raise(w) {
    w.minimized = false;
    workspace.activeWindow = w;
}
workspace.windowAdded.connect(w => {
    if (Date.now() - started < 30000 && matches(w)) {
        raise(w);
        tell(true);
    }
});
const open = workspace.stackingOrder.filter(matches);
const found = !wantNew && open.length > 0;
if (found) raise(open[open.length - 1]);
tell(found);
"""


def window_names(app_id: str, wm_class: str = "") -> list[str]:
    """Names the app's windows may carry: "dev.vencord.Vesktop" also shows up as "vesktop"."""
    names = {n.lower() for n in (app_id, app_id.rsplit(".", 1)[-1], wm_class, wm_class.replace(" ", ""))}
    return sorted(names - {""})


class Watcher:
    """Goes to the app's open window, or notices when it gets one.

    Start this before launching the app. Without KDE it does nothing and was_open stays False.
    With new=True, windows that are already open are left alone.
    """

    def __init__(self, app_id: str, wm_class: str = "", new: bool = False) -> None:
        self.was_open = False
        self.bus = None
        plugin = "jarvis-" + re.sub(r"\W", "-", app_id)
        script = SCRIPTS / f"{plugin}.js"
        away = "jarvis-away-" + re.sub(r"\W", "-", app_id)  # "play X", and right after it "open Spotify"
        try:
            self.bus = open_dbus_connection(bus="SESSION")
            SCRIPTS.mkdir(parents=True, exist_ok=True)
            names = json.dumps(window_names(app_id, wm_class))
            script.write_text(SCRIPT % {"names": names, "new": json.dumps(new), "reply_to": self.bus.unique_name})
            kwin = DBusAddress("/Scripting", "org.kde.KWin", "org.kde.kwin.Scripting")
            for old in (away, plugin):
                self.bus.send_and_get_reply(new_method_call(kwin, "unloadScript", "s", (old,)), timeout=2)
            load = new_method_call(kwin, "loadScript", "ss", (str(script), plugin))
            loaded = self.bus.send_and_get_reply(load, timeout=2)
            if loaded.header.message_type is MessageType.error or loaded.body[0] < 0:
                return
            # KWin reuses script numbers, so running by number can hit an old script.
            # "start" runs whatever is loaded but not running yet.
            self.bus.send(new_method_call(kwin, "start"))
            self.was_open = self._next_answer(1.5)
        except NO_KDE:
            pass

    def wait_until_open(self, seconds: float) -> bool:
        try:
            return self._next_answer(seconds)
        except NO_KDE:
            return False

    def _next_answer(self, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while self.bus and (left := deadline - time.monotonic()) > 0:
            message = self.bus.receive(timeout=left)
            if message.header.message_type is MessageType.method_call and message.body:
                return message.body[0] is True
        return False

    def __enter__(self) -> "Watcher":
        return self

    def __exit__(self, *_: object) -> None:
        if self.bus:
            self.bus.close()


# Keeps an app off the screen while it does something in the background. If it comes to the front by itself, the window that was
# in use goes back there, and a window that was minimized or is new gets minimized. Not more than a few times, or the user could
# never open the app himself.
KEEP_AWAY = """
(() => {
const names = %(names)s;
const started = Date.now();
const active = () => workspace.activeWindow || workspace.activeClient;
const before = active();
const hidden = [];
let left = 4;
function matches(w) {
    if (!w || !w.normalWindow) return false;
    const title = String(w.caption).toLowerCase().replace(/ (premium|free)$/, "");
    return [w.desktopFileName, w.resourceClass].some(n => names.includes(String(n).toLowerCase())) || names.includes(title);
}
const all = () => Array.from(workspace.stackingOrder || workspace.clientList());
const id = w => String(w.internalId);
const order = all();
const known = order.map(id);
for (const w of order) if (matches(w) && w.minimized) hidden.push(id(w));
const inUse = matches(before);
function away(w) {
    if (inUse || left <= 0 || Date.now() - started > %(seconds)s * 1000 || !matches(w)) return;
    left--;
    if (hidden.includes(id(w)) || !known.includes(id(w))) w.minimized = true;
    const now = all().map(id);
    if (workspace.raiseWindow) for (const o of order) if (now.includes(id(o)) && !matches(o)) workspace.raiseWindow(o);
    if (before && now.includes(id(before)) && !before.minimized) {
        if (workspace.activeWindow !== undefined) workspace.activeWindow = before; else workspace.activeClient = before;
    }
}
(workspace.windowAdded || workspace.clientAdded).connect(w => {
    away(w);
    // Some apps only say who they are after their window is there.
    for (const late of [w.windowClassChanged, w.desktopFileNameChanged, w.captionChanged]) if (late) late.connect(() => { if (w === active()) away(w); });
});
(workspace.windowActivated || workspace.clientActivated).connect(away);
})();
"""


def keep_away(app_id: str, wm_class: str = "", seconds: float = 8) -> None:
    """For this many seconds, the app doesn't get in front of what the user is doing. If he is using it right now, it stays."""
    plugin = "jarvis-away-" + re.sub(r"\W", "-", app_id)
    script = SCRIPTS / f"{plugin}.js"
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            SCRIPTS.mkdir(parents=True, exist_ok=True)
            script.write_text(KEEP_AWAY % {"names": json.dumps(window_names(app_id, wm_class)), "seconds": json.dumps(seconds)})
            kwin = DBusAddress("/Scripting", "org.kde.KWin", "org.kde.kwin.Scripting")
            # The script of an earlier "open Spotify" still brings new windows to the front.
            for old in (plugin, "jarvis-" + re.sub(r"\W", "-", app_id)):
                bus.send_and_get_reply(new_method_call(kwin, "unloadScript", "s", (old,)), timeout=2)
            bus.send_and_get_reply(new_method_call(kwin, "loadScript", "ss", (str(script), plugin)), timeout=2)
            bus.send_and_get_reply(new_method_call(kwin, "start"), timeout=2)
    except NO_KDE:
        pass


def switch_to(app_id: str, wm_class: str = "", new: bool = False) -> bool:
    """Go to the app's open window. False if it has none, so the caller should launch it."""
    with Watcher(app_id, wm_class, new) as window:
        return window.was_open


# "(1) Discord | #general", "Discord", or "#general - Vesktop", but not a video about Discord.
DISCORD_TITLE = re.compile(r"^\W*(?:\d+\W+)?(?:discord|vesktop)\s*(?:\||$)|[|-]\s*(?:discord|vesktop)$", re.IGNORECASE)


def active_title() -> str:
    """The title of the window in use, such as "Discord | Zorchard". Empty if unknown."""
    return ask_kwin('workspace.activeWindow ? workspace.activeWindow.caption : ""')


def window_titles() -> list[str]:
    """The titles of all windows, the one in use first."""
    titles = ask_kwin('Array.from(workspace.stackingOrder).map(w => w.caption).reverse().join("\\n")')
    return [active_title(), *titles.splitlines()]


def ask_kwin(question: str, called: str = "jarvis-title") -> str:
    """The answer to a bit of JavaScript inside KWin, or "" if there is none. Two at the same time need different names."""
    script = SCRIPTS / f"{called}.js"
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            SCRIPTS.mkdir(parents=True, exist_ok=True)
            script.write_text(
                f'callDBus("{bus.unique_name}", "/", "org.jarvis.Focus", "Title", String({question}));'
            )
            kwin = DBusAddress("/Scripting", "org.kde.KWin", "org.kde.kwin.Scripting")
            bus.send_and_get_reply(new_method_call(kwin, "unloadScript", "s", (called,)), timeout=2)
            bus.send_and_get_reply(new_method_call(kwin, "loadScript", "ss", (str(script), called)), timeout=2)
            bus.send(new_method_call(kwin, "start"))
            deadline = time.monotonic() + 1.5
            while (left := deadline - time.monotonic()) > 0:
                message = bus.receive(timeout=left)
                if message.header.message_type is MessageType.method_call and message.body:
                    return str(message.body[0])
    except NO_KDE:
        pass
    return ""


if WINDOWS:
    from .windows.focus import Watcher, active_title, keep_away, switch_to, window_titles  # noqa: F811
