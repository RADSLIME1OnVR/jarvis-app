"""The time in other places, and a stopwatch."""

import re
import time
from datetime import datetime, timedelta, timezone

from . import web
from .apps import normalize
from .commands import Reply
from .timers import _clock, spoken

THERE = re.compile(r"^(?:what(?: is|s| s)? the time|what time is it|time|(?:what(?: is|s| s)? the )?current time)(?: right now| now)? (?:over )?(?:in|for|at) (?P<place>.+?)(?: right now| now)?(?: please)?$")
BARE_STOP = re.compile(r"^(?:(?:ok|okay|and|alright|now) )?stop(?: (?:stop|it|now|there|timing|the (?:stop ?)?watch|the time|the clock))*$")
START = re.compile(r"^(?:start|begin|run|set)(?: a| the| my)? stop ?watch$|^time me$")
STOP = re.compile(r"^(?:stop|end)(?: the| my)? stop ?watch$|^stop timing(?: me)?$")
READ = re.compile(r"^(?:how long (?:has it been|is it now|on the stop ?watch)|(?:what does|check|show me|read)(?: the| my)? stop ?watch(?: say)?|what(?: is|s| s) (?:on )?the stop ?watch(?: at)?)$")
_since: float | None = None
_stopped = 0.0  # when the user said "stop", because understanding it takes a moment

# Places that aren't the name of a time zone.
ALSO = {
    "japan": "Asia/Tokyo", "tokio": "Asia/Tokyo", "osaka": "Asia/Tokyo", "kyoto": "Asia/Tokyo", "korea": "Asia/Seoul", "south korea": "Asia/Seoul", "china": "Asia/Shanghai", "beijing": "Asia/Shanghai", "taiwan": "Asia/Taipei",
    "india": "Asia/Kolkata", "mumbai": "Asia/Kolkata", "delhi": "Asia/Kolkata", "new delhi": "Asia/Kolkata", "philippines": "Asia/Manila", "the philippines": "Asia/Manila", "dubai": "Asia/Dubai",
    "uk": "Europe/London", "the uk": "Europe/London", "england": "Europe/London", "britain": "Europe/London", "scotland": "Europe/London", "wales": "Europe/London", "ireland": "Europe/Dublin", "france": "Europe/Paris", "germany": "Europe/Berlin", "munich": "Europe/Berlin",
    "spain": "Europe/Madrid", "italy": "Europe/Rome", "netherlands": "Europe/Amsterdam", "the netherlands": "Europe/Amsterdam", "poland": "Europe/Warsaw", "sweden": "Europe/Stockholm", "norway": "Europe/Oslo", "finland": "Europe/Helsinki", "greece": "Europe/Athens", "ukraine": "Europe/Kyiv",
    "new york city": "America/New_York", "florida": "America/New_York", "miami": "America/New_York", "boston": "America/New_York", "atlanta": "America/New_York", "texas": "America/Winnipeg", "dallas": "America/Winnipeg", "houston": "America/Winnipeg",
    "california": "America/Los_Angeles", "san francisco": "America/Los_Angeles", "seattle": "America/Los_Angeles", "las vegas": "America/Los_Angeles", "hawaii": "Pacific/Honolulu", "alaska": "America/Anchorage", "new zealand": "Pacific/Auckland",
}  # fmt: skip


def running() -> bool:
    return _since is not None


def just_stop(text: str, ago: float) -> str:
    """The whole command, if somebody only says "stop" while the stopwatch runs. They said it this many seconds ago."""
    global _stopped
    if not running() or not BARE_STOP.match(normalize(text)):
        return ""
    _stopped = time.monotonic() - ago
    return "Jarvis, stop the stopwatch"


def _zone(place: str) -> tuple[str, str] | None:
    """The time zone and the name of a well-known place. Needs no internet, but Windows doesn't bring the list."""
    from zoneinfo import available_timezones

    zones = available_timezones()
    known = {z.rsplit("/", 1)[-1].replace("_", " ").lower(): z for z in sorted(zones) if "/" in z and not z.startswith(("Etc/", "posix", "right", "US/"))}
    known |= {name: z for name, z in ALSO.items() if z in zones}
    words = place.split()
    for size in range(len(words), 0, -1):
        name, rest = " ".join(words[:size]), " ".join(words[size:])
        if zone := known.get(name):
            # "Tokyo, Japan" is clear, but "Paris, Texas" is another Paris.
            if rest and known.get(rest) != zone:
                return None
            return zone, "the UK" if name.endswith("uk") else re.sub(r"\bThe\b", "the", name.title())
    return None


def _said(now: datetime, name: str) -> str:
    here = datetime.now().date()
    day = "" if now.date() == here else " tomorrow" if now.date() > here else " yesterday"
    return f"It's {_clock(now)}{day} in {name}."


def _there(place: str) -> str | None:
    place = re.sub(r",| in ", " ", place)
    if near := _zone(place):
        from zoneinfo import ZoneInfo

        return _said(datetime.now(ZoneInfo(near[0])), near[1])
    words, found, region = place.split(), [], ""
    for size in range(len(words), 0, -1):  # "paris texas" is a town and what it is in
        town, region = " ".join(words[:size]), " ".join(words[size:])
        if found := web._get("https://geocoding-api.open-meteo.com/v1/search", name=town, count=10).get("results") or []:
            break
    if not found:
        return None
    best = next((f for f in found if region and region in f"{f.get('country', '')} {f.get('admin1', '')}".lower()), found[0])
    try:
        from zoneinfo import ZoneInfo

        now = datetime.now(ZoneInfo(best["timezone"]))
    except Exception:  # Windows doesn't bring the list of time zones
        away = web._get("https://api.open-meteo.com/v1/forecast", latitude=best["latitude"], longitude=best["longitude"], current="temperature_2m", timezone="auto")["utc_offset_seconds"]
        now = datetime.now(timezone(timedelta(seconds=away)))
    return _said(now, f"{best['name']}, {best.get('country') or best.get('admin1', '')}")


def handle(command: str, said: str) -> Reply | None:
    global _since
    if START.match(command):
        _since = time.monotonic()
        return Reply("Go! Just say stop.")
    if STOP.match(command) or READ.match(command):
        if _since is None:
            return Reply("The stopwatch isn't running.", chat=True) if "watch" in command or "timing" in command else None
        end = _stopped if STOP.match(command) and time.monotonic() - _stopped < 5 and _stopped > _since else time.monotonic()
        passed = spoken(max(1, end - _since))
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
