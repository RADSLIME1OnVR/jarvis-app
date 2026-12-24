"""Focus mode: closes the apps the user finds distracting and holds back notifications until the time is up.

It is a timer called "focus", so it rings at the end and survives a restart like any other timer.
"""

import re
import threading
import time

from . import timers
from .apps import load_config, normalize
from .commands import Reply, find_named, strip_wake_word
from .history import note_error
from .pc import WINDOWS

NAME = "focus"
CLOSES = ("discord", "steam", "epic games")  # unless the user picks others
USUAL = 25 * 60
START = re.compile(
    r"^(?:(?:start|begin|turn on|enable|activate) )?(?:a |the |my )?(?:focus(?: (?:mode|time|session|timer))?|pomodoro|(?:i need to|i want to|i have to|let me|help me|let s|lets) (?:focus|concentrate|lock in)|lock in|do not disturb|don t disturb me)"
    r"(?: on (?P<on>.+?))?(?: (?:for )?(?P<long>(?:\d|an? |half|one|two|three|five|ten|fifteen|twenty|thirty|forty|fifty|sixty|ninety).*))?$"
)
STOP = re.compile(r"^(?:(?:stop|end|quit|cancel|leave|exit|turn off|disable) (?:the |my )?(?:focus(?:ing)?(?: (?:mode|time|session|timer))?|pomodoro|do not disturb)|i m done focusing|im done focusing|i m done with (?:focusing|homework|studying))$")
LEFT = re.compile(r"^(?:how (?:long|much time|much longer)(?: is| do i have| have i got| left| until)* (?:to focus|focusing|of focus|in focus(?: mode)?|focus(?: mode| time)?)(?: left)?|how much (?:focus|focus time) is left)$")
OPENS = re.compile(r"^(?:please |can you |could you )*(?:open|launch|start|run|play|switch to|go to|show)\b")
_holding = threading.Event()


def _timer() -> dict | None:
    return next((t for t in timers.load() if t["kind"] == "timer" and t["name"] == NAME and t["at"] > time.time()), None)


def is_on() -> bool:
    return _timer() is not None


def distracting() -> list[str]:
    found = load_config().get("extras", {}).get("focus_closes", CLOSES)
    return [str(n) for n in ([found] if isinstance(found, str) else found)]


def _left() -> str:
    found = _timer()
    return timers.spoken(max(60, round((found["at"] - time.time()) / 60) * 60)) if found else ""


def hold_notifications(going=is_on, every: float = 3.0) -> None:
    """Ask the desktop to keep notifications for later. It does so for as long as this connection stays open."""
    if WINDOWS or _holding.is_set():
        return

    def hold() -> None:
        from jeepney import DBusAddress, new_method_call
        from jeepney.io.blocking import open_dbus_connection

        _holding.set()
        try:
            with open_dbus_connection(bus="SESSION") as bus:
                place = DBusAddress("/org/freedesktop/Notifications", "org.freedesktop.Notifications", "org.freedesktop.Notifications")
                bus.send_and_get_reply(new_method_call(place, "Inhibit", "ssa{sv}", ("jarvis", "Focus mode", {})), timeout=3)
                while going():
                    time.sleep(every)
        except Exception as error:  # focus mode works without it
            note_error("holding back notifications", error)
        finally:
            _holding.clear()

    threading.Thread(target=hold, daemon=True).start()


def handle_focus(text: str, apps: list, aliases: dict[str, list[str]], close) -> Reply | None:
    """close(name) closes an app's window and tells whether there was one."""
    command = normalize(strip_wake_word(text) or text)
    if STOP.match(command):
        if not is_on():
            return Reply("Focus mode isn't on.")
        with timers._lock:
            timers._save([t for t in timers.load() if t["name"] != NAME])
        return Reply("Focus mode is off. Welcome back.")
    if LEFT.match(command):
        return Reply(f"About {_left()} left." if is_on() else "Focus mode isn't on.", chat=True)
    if found := START.match(command):
        seconds = timers.duration(found["long"]) if found["long"] else USUAL
        if found["on"] and not found["long"] and ("window" in found["on"] or find_named(found["on"], apps, aliases, exact=True)[0]):
            return None  # "focus on Discord" is about a window
        if not seconds:
            return None
        if not 60 <= seconds <= 12 * 3600:
            return Reply("I can do that for one minute up to twelve hours.")
        with timers._lock:
            timers._save([t for t in timers.load() if t["name"] != NAME])
        timers._add("timer", time.time() + seconds, NAME, seconds)
        hold_notifications()
        # Only what is really installed, so that nothing with a similar name gets closed.
        names = [n for n in distracting() if find_named(normalize(n), apps, aliases, exact=True)[0] and close(n)]
        about = f" on {found['on']}" if found["on"] else ""
        closed = f" I closed {timers._and([n.title() if n.islower() else n for n in names])}." if names else ""
        return Reply(f"Focus{about} for {timers.spoken(seconds)}.{closed} I'll tell you when the time is up.", important=True)
    if OPENS.match(command) and (names := distracting()) and is_on():
        wanted = OPENS.sub("", command).strip()
        for name in names:
            app = find_named(normalize(name), apps, aliases, exact=True)[0]
            asked = find_named(wanted, apps, aliases, exact=True)[0]
            if normalize(name) in wanted.split() or normalize(name) == wanted or app and app == asked:
                return Reply(f"You're focusing for another {_left()}. If you really need {name}, say: stop focusing.", chat=True)
    return None
