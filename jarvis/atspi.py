"""What can be clicked and filled in, in the window in use on Linux.

Apps tell this to screen readers and other helpers over a message bus of its own (AT-SPI). It works the same on
Wayland and X11, and a button is pressed by its name, so the mouse never moves.
"""

import atexit
import time
from collections.abc import Iterator

from jeepney import DBusAddress, HeaderFields, MessageType, Properties, new_method_call
from jeepney.io.blocking import DBusConnection, open_dbus_connection

from .focus import ask_kwin
from .history import note_error
from .reach import Control, Out

ROOT = "/org/a11y/atspi/accessible/root"
REGISTRY = "org.a11y.atspi.Registry"
A11Y = "org.a11y.atspi."
KINDS = {
    43: "button", 129: "button", 62: "button", 7: "check", 8: "check", 130: "check", 44: "choice", 45: "choice", 88: "link", 33: "menu", 35: "menu item", 37: "tab",
    61: "box", 79: "box", 77: "box", 40: "password", 52: "box", 11: "list", 32: "item", 91: "item",
}  # fmt: skip
PAGES = (82, 95)  # a web page, also one inside another
IN_MENUS = (33, 35, 41, 8, 45)  # what is in a closed menu can be used too
TEXTS = (29, 116, 73, 83, 2)  # labels and the like, to know what a question is about
WINDOWS_ = (23, 16, 69, 2)  # frames, dialogs, windows and alerts
ACTIVE, CHECKED, EDITABLE, ENABLED, SENSITIVE, SHOWING = 1, 4, 7, 8, 24, 25
LABELLED_BY = 2
DBUS = DBusAddress("/org/freedesktop/DBus", "org.freedesktop.DBus", "org.freedesktop.DBus")
MOST = 4000  # things in one window
PATIENCE = 3.0  # seconds for one look
PRESSES = ("press", "click", "activate", "toggle", "jump", "open", "check", "uncheck", "select", "showmenu")
_enabled_here = False


class Bus:
    """The helpers' bus. Many questions go out at once, because asking one by one would take seconds."""

    def __init__(self) -> None:
        try:
            with open_dbus_connection(bus="SESSION") as session:
                place = DBusAddress("/org/a11y/bus", "org.a11y.Bus", "org.a11y.Bus")
                answer = session.send_and_get_reply(new_method_call(place, "GetAddress"), timeout=3)
                if answer.header.message_type is MessageType.error:
                    raise Out("Your desktop doesn't let me see the buttons in apps. Install the package at-spi2-core for that.")
                address = answer.body[0]
                self.woke = _wake_apps(session)
            self.connection: DBusConnection = open_dbus_connection(bus=address)
        except (OSError, KeyError, ValueError, TimeoutError) as error:
            raise Out("I couldn't reach the part of your desktop that shows me the buttons in apps.") from error

    def __enter__(self) -> "Bus":
        return self

    def __exit__(self, *_: object) -> None:
        self.connection.close()

    def ask(self, messages: list, until: float) -> list:
        """The answers in the same order, None for those that failed or came too late."""
        answers: list = [None] * len(messages)
        for start in range(0, len(messages), 200):  # an app that is stuck mustn't fill up the bus
            waiting = {}
            for place, message in enumerate(messages[start : start + 200], start):
                number = next(self.connection.outgoing_serial)
                self.connection.send(message, serial=number)
                waiting[number] = place
            while waiting:
                try:
                    answer = self.connection.receive(timeout=max(0.01, until - time.monotonic()))
                except TimeoutError:
                    return answers
                place = waiting.pop(answer.header.fields.get(HeaderFields.reply_serial), None)
                if place is not None and answer.header.message_type is MessageType.method_return:
                    answers[place] = answer.body
        return answers

    def one(self, message, seconds: float = 3.0):
        return self.ask([message], time.monotonic() + seconds)[0]


def _wake_apps(session: DBusConnection) -> bool:
    """Apps only describe themselves while somebody needs it. True if that starts now."""
    global _enabled_here
    status = Properties(DBusAddress("/org/a11y/bus", "org.a11y.Bus", "org.a11y.Status"))
    answer = session.send_and_get_reply(status.get("IsEnabled"), timeout=3)
    if answer.header.message_type is MessageType.error or answer.body[0][1]:
        return False
    session.send_and_get_reply(status.set("IsEnabled", "b", True), timeout=3)
    if not _enabled_here:
        _enabled_here = True
        atexit.register(_let_sleep)
    return True


def _let_sleep() -> None:
    try:
        with open_dbus_connection(bus="SESSION") as session:
            status = Properties(DBusAddress("/org/a11y/bus", "org.a11y.Bus", "org.a11y.Status"))
            session.send_and_get_reply(status.set("IsEnabled", "b", False), timeout=1)
    except Exception as error:  # Jarvis is closing anyway
        note_error("putting the button helper to sleep", error)


def _at(node: tuple[str, str], part: str = "Accessible") -> DBusAddress:
    return DBusAddress(node[1], node[0], A11Y + part)


def _has(state: list[int], bit: int) -> bool:
    return bool(state[bit // 32] >> bit % 32 & 1)


def _look(bus: Bus, nodes: list[tuple[str, str]], until: float) -> Iterator[tuple[tuple[str, str], int, str, list[int], list]]:
    """What these are: (node, role, name, state, children)."""
    questions = [
        q
        for node in nodes
        for q in (new_method_call(_at(node), "GetRole"), Properties(_at(node)).get("Name"), new_method_call(_at(node), "GetState"), new_method_call(_at(node), "GetChildren"))
    ]
    answers = bus.ask(questions, until)
    for n, node in enumerate(nodes):
        role, name, state, children = answers[4 * n : 4 * n + 4]
        if role and state:
            yield node, role[0], str(name[0][1]) if name else "", state[0], [tuple(c) for c in children[0]] if children else []


def _in_use() -> tuple[str, int]:
    """The title and process of the window in use, as KDE sees it."""
    title, _, pid = ask_kwin("workspace.activeWindow ? workspace.activeWindow.caption + '\\n' + workspace.activeWindow.pid : ''", "jarvis-hands").rpartition("\n")
    return title, int(pid) if pid.isdigit() else 0


def _window(bus: Bus, title: str, pid: int, until: float) -> tuple[tuple[str, str], str] | None:
    """The window in use. KDE decides which one that is, because nothing beats clicking in the wrong window."""
    apps = bus.one(new_method_call(DBusAddress(ROOT, REGISTRY, A11Y + "Accessible"), "GetChildren"))
    tops = [child for *_, children in _look(bus, [tuple(a) for a in apps[0]] if apps else [], until) for child in children]
    found = [(node, name, _has(state, ACTIVE)) for node, role, name, state, _ in _look(bus, tops, until) if role in WINDOWS_]
    if not title and not pid:  # no KDE to ask
        found = [f for f in found if f[2]]
    elif named := [f for f in found if f[1] and f[1] == title]:
        found = named
    else:
        owners = bus.ask([new_method_call(DBUS, "GetConnectionUnixProcessID", "s", (f[0][0],)) for f in found], until)
        found = [f for f, owner in zip(found, owners) if owner and owner[0] == pid or f[1] and f[1] in title]
    found.sort(key=lambda f: not f[2])
    return found[0][:2] if found else None


def look(whole: bool = False) -> tuple[str, list[Control], str]:
    """The title of the window in use, what can be used in it, and the other words in it.

    whole also takes what is further down the page.
    """
    title, pid = _in_use()
    with Bus() as bus:
        end = time.monotonic() + (PATIENCE if bus.woke else 0.5)
        while (window := _window(bus, title, pid, time.monotonic() + PATIENCE)) is None and time.monotonic() < end:
            time.sleep(0.2)  # the apps may only just have heard that somebody wants to know
        if window is None:
            return title, [], ""
        controls, texts, level, seen = [], [], [window[0]], set()
        until = time.monotonic() + PATIENCE
        while level and len(seen) < MOST and time.monotonic() < until:
            seen.update(level)
            following = []
            for node, role, name, state, children in _look(bus, level, until):
                if node != window[0] and not whole and not _has(state, SHOWING) and role not in IN_MENUS:
                    continue
                if role in PAGES and not _has(state, SHOWING):
                    continue  # a page in another tab, or an advert further down
                kind = KINDS.get(role, "")
                if kind == "box" and not (_has(state, EDITABLE) or role in (79, 52)):
                    kind = ""
                if role in TEXTS and name:
                    texts.append(name)
                if kind and (_has(state, ENABLED) or _has(state, SENSITIVE)):
                    controls.append(Control(name.strip(), kind, _has(state, SHOWING), _has(state, CHECKED), node))
                following += [c for c in children if c not in seen]
            level = list(dict.fromkeys(following))[: MOST - len(seen)]
        return title or window[1], _named(bus, controls, until), " ".join(texts)[:5000]


def _named(bus: Bus, controls: list[Control], until: float) -> list[Control]:
    """Buttons with only a picture often have their name in the description, and boxes have it in the label next to them."""
    empty = [c for c in controls if not c.name]
    about = bus.ask([Properties(_at(c.handle)).get("Description") for c in empty], until)
    for control, found in zip(empty, about):
        control.name = str(found[0][1]).strip() if found else ""
    empty = [c for c in empty if not c.name]
    relations = bus.ask([new_method_call(_at(c.handle), "GetRelationSet") for c in empty], until)
    for control, found in zip(empty, relations):
        for relation, targets in found[0] if found else []:
            if relation == LABELLED_BY and targets:
                label = bus.one(Properties(_at(tuple(targets[0]))).get("Name"), 1)
                control.name = str(label[0][1]).strip() if label else ""
    return controls


def addresses(controls: list[Control]) -> list[str]:
    """Where these links go to, or "" for those that don't say."""
    with Bus() as bus:
        found = bus.ask([new_method_call(_at(c.handle, "Hyperlink"), "GetURI", "i", (0,)) for c in controls], time.monotonic() + PATIENCE)
    return [str(f[0]) if f else "" for f in found]


def press(control: Control) -> bool:
    with Bus() as bus:
        actions = bus.one(new_method_call(_at(control.handle, "Action"), "GetActions"))
        names = [str(a[0]).lower().replace(" ", "") for a in actions[0]] if actions else []
        which = next((names.index(p) for p in PRESSES if p in names), 0)
        if not names:
            return False
        # A button that opens a dialog may only answer when that dialog is closed again. No answer is fine then.
        answer = bus.one(new_method_call(_at(control.handle, "Action"), "DoAction", "i", (which,)), 1.5)
        return answer is None or bool(answer[0])


def fill(control: Control, text: str) -> bool:
    with Bus() as bus:
        answer = bus.one(new_method_call(_at(control.handle, "EditableText"), "SetTextContents", "s", (text,)))
        return bool(answer and answer[0])


def focus(control: Control) -> bool:
    with Bus() as bus:
        answer = bus.one(new_method_call(_at(control.handle, "Component"), "GrabFocus"))
        return bool(answer and answer[0])
