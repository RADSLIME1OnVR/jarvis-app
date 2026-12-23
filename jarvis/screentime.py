"""How long each app was in use, and a word about a break after a long game. Both are off until the user turns them on.

Only the names of the apps are written down, never what is in their windows, and only on this PC.
"""

import json
import re
import threading
import time
from collections.abc import Callable
from datetime import date, timedelta

from . import focusing, games
from .apps import DEFAULT_ALIASES, App, load_config, normalize
from .commands import Reply
from .history import note_error
from .pc import STATE_HOME, WINDOWS

FILE = STATE_HOME / "jarvis" / "screentime.json"
EVERY = 60  # seconds
KEEP = 30  # days
TOTAL = re.compile(r"^(?:(?:what(?: is|s| s)?|show(?: me)?|tell me|how much(?: is)?) )?my screen ?time(?: (?:for |was )?(?P<when>today|yesterday|this week))?$|^how (?:long|much time) (?:have i been|was i|did i spend|have i spent) (?:on|at) (?:my |the )?(?:pc|computer)(?: (?P<day>today|yesterday|this week))?$|^what (?:apps )?(?:have i|did i) (?:used?|been using)(?: the)?(?: most)?(?: (?P<then>today|yesterday|this week))?$")
ONE = re.compile(r"^how (?:long|much time|much) (?:have i|did i) (?:been )?(?:using|on|used?|spen[dt](?: on| in)?) (?P<app>.+?)(?: (?P<when>today|yesterday|this week))?$")
OFF = "That needs Screen time, which is off. You can turn it on, on the Experimental page of my app."
_lock = threading.Lock()


def _settings() -> dict:
    return load_config().get("experimental", {})


def is_on() -> bool:
    return _settings().get("screen_time") is True


def load() -> dict[str, dict[str, float]]:
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
        return {str(d): {str(a): float(s) for a, s in apps.items()} for d, apps in found.items()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def add(app: str, seconds: float, day: date | None = None) -> None:
    today = (day or date.today()).isoformat()
    oldest = ((day or date.today()) - timedelta(days=KEEP)).isoformat()
    with _lock:
        known = {d: apps for d, apps in load().items() if d >= oldest}
        apps = known.setdefault(today, {})
        apps[app] = round(apps.get(app, 0) + seconds)
        FILE.parent.mkdir(parents=True, exist_ok=True)
        fresh = FILE.with_suffix(".new")
        fresh.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
        fresh.replace(FILE)


def _locked() -> bool:
    if WINDOWS:
        return False  # no window is in use then
    from jeepney import DBusAddress, new_method_call
    from jeepney.io.blocking import open_dbus_connection

    try:
        with open_dbus_connection(bus="SESSION") as bus:
            place = DBusAddress("/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "org.freedesktop.ScreenSaver")
            return bus.send_and_get_reply(new_method_call(place, "GetActive"), timeout=2).body[0] is True
    except Exception:  # another desktop; then he counts it
        return False


def in_use(apps: list[App]) -> str:
    """The name of the app in front, "" if there is none."""
    if game := games.now():
        return game
    if WINDOWS:
        from .windows import api

        window = api.active()
        program = window.program if window else ""
    else:
        from .focus import ask_kwin

        program = "" if _locked() else ask_kwin('workspace.activeWindow ? workspace.activeWindow.resourceClass : ""', "jarvis-in-use")
    if not program:
        return ""
    known = next((a.name for a in apps if program.lower() in (a.path.stem.lower(), a.path.stem.rsplit(".", 1)[-1].lower(), a.wm_class.lower())), None)
    return known or program.rsplit(".", 1)[-1].replace("-", " ").strip().capitalize()


def _spoken(seconds: float) -> str:
    from .playtime import _spoken as spoken

    return spoken(max(1, seconds / 60))


def break_due(played: float, every: float, told: int) -> int:
    """How many breaks he should have mentioned by now, if that is one more than he did. Otherwise 0."""
    due = int(played // every) if every > 0 else 0
    return due if due > told else 0


def watch(tell: Callable[[str], None], apps: Callable[[], list[App]], going: Callable[[], bool] = lambda: True) -> None:
    """Count the minutes, and call tell when it is time for a break."""

    def loop() -> None:
        told, game = 0, None
        while going():
            time.sleep(EVERY)
            try:
                if games.now() != game:
                    game, told = games.now(), 0
                every = float(_settings().get("break_every", 0) or 0) * 60
                if game and (due := break_due(time.monotonic() - games.since, every, told)) and not focusing.is_on():
                    told = due
                    tell(f"You've been playing for {_spoken(time.monotonic() - games.since)}. Good moment to stretch and drink something.")
                if is_on() and (app := in_use(apps())):
                    add(app, EVERY)
            except Exception as error:  # one bad moment must not stop the counting
                note_error("counting screen time", error)

    threading.Thread(target=loop, daemon=True).start()


def _days(when: str) -> tuple[list[str], str]:
    today = date.today()
    if when == "yesterday":
        return [(today - timedelta(days=1)).isoformat()], "yesterday"
    if when == "this week":
        return [(today - timedelta(days=n)).isoformat() for n in range(today.weekday() + 1)], "this week"
    return [today.isoformat()], "today"


def handle(command: str, said: str) -> Reply | None:
    total, one = TOTAL.match(command), ONE.match(command)
    if not total and not one:
        return None
    known = load()
    if total:
        if not is_on():
            return Reply(OFF, chat=True)
        days, when = _days(total["when"] or total["day"] or total["then"] or "")
        apps: dict[str, float] = {}
        for day in days:
            for app, seconds in known.get(day, {}).items():
                apps[app] = apps.get(app, 0) + seconds
        if not apps:
            return Reply(f"I haven't counted anything {when} yet. I count while I'm on.", chat=True)
        top = sorted(apps.items(), key=lambda a: -a[1])[:3]
        return Reply(f"{_spoken(sum(apps.values()))} {when}. Most of it: {', '.join(f'{a} {_spoken(s)}' for a, s in top)}.", chat=True)
    days, when = _days(one["when"] or "")
    wanted = normalize(one["app"])
    names = {wanted, *DEFAULT_ALIASES.get(wanted, [])}
    seconds = sum(s for day in days for app, s in known.get(day, {}).items() if normalize(app) in names)
    if not is_on():
        return None  # the question may be about something else
    if not seconds:
        return None
    return Reply(f"{_spoken(seconds)} {when}.", chat=True)
