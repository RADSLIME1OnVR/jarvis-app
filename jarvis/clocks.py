"""The time in other places, and a stopwatch."""

import re
import time
from datetime import datetime, timedelta, timezone

from . import web
from .commands import Reply
from .timers import _clock, spoken

THERE = re.compile(r"^(?:what(?: is|s| s)? the time|what time is it|time|(?:what(?: is|s| s)? the )?current time)(?: right now| now)? in (?P<place>.+?)(?: right now| now)?$")
START = re.compile(r"^(?:start|begin|run|set)(?: a| the| my)? stop ?watch$|^time me$")
STOP = re.compile(r"^(?:stop|end)(?: the| my)? stop ?watch$|^stop timing(?: me)?$")
READ = re.compile(r"^(?:how long (?:has it been|is it now|on the stop ?watch)|(?:what does|check|show me|read)(?: the| my)? stop ?watch(?: say)?|what(?: is|s| s) (?:on )?the stop ?watch(?: at)?)$")
_since: float | None = None


def _there(place: str) -> str | None:
    town, _, region = place.partition(" in ")
    found = web._get("https://geocoding-api.open-meteo.com/v1/search", name=town, count=5).get("results") or []
    if not found:
        return None
    best = next((f for f in found if region and region in f"{f.get('country', '')} {f.get('admin1', '')}".lower()), found[0])
    try:
        from zoneinfo import ZoneInfo

        now = datetime.now(ZoneInfo(best["timezone"]))
    except Exception:  # Windows doesn't bring the list of time zones
        away = web._get("https://api.open-meteo.com/v1/forecast", latitude=best["latitude"], longitude=best["longitude"], current="temperature_2m", timezone="auto")["utc_offset_seconds"]
        now = datetime.now(timezone(timedelta(seconds=away)))
    here = datetime.now().date()
    day = "" if now.date() == here else ", tomorrow" if now.date() > here else ", yesterday"
    return f"It's {_clock(now)}{day} in {best['name']}, {best.get('country') or best.get('admin1', '')}."


def handle(command: str, said: str) -> Reply | None:
    global _since
    if START.match(command):
        _since = time.monotonic()
        return Reply("Go! Say stop the stopwatch when you're done.")
    if STOP.match(command) or READ.match(command):
        if _since is None:
            return Reply("The stopwatch isn't running.", chat=True) if "watch" in command or "timing" in command else None
        passed = spoken(max(1, time.monotonic() - _since))
        if STOP.match(command):
            _since = None
        return Reply(f"{passed[0].upper()}{passed[1:]}.", chat=True)
    if found := THERE.match(command):
        if re.search(r"\b(?:minecraft|game|minutes|hours|seconds)\b", found["place"]):
            return None
        try:
            if answer := _there(found["place"]):
                return Reply(answer, chat=True)
        except web.Offline:
            return Reply("I couldn't look that up.", chat=True)
        except (KeyError, TypeError):
            return None
    return None
