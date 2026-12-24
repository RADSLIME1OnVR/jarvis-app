""" "Good morning, Jarvis": the weather, what is planned for today, and this week's free games, in a few sentences."""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from . import seasons, timers, web
from .apps import load_config, normalize
from .commands import Reply, greeting, strip_wake_word

ASKED = re.compile(
    r"^(?:(?:can you |could you |please )?(?:give me|read(?: me)?|tell me|start|whats|what s|what is|do) )?(?:my |the |a |todays )?(?:daily |morning )?briefing(?: please)?$"
    r"|^brief me$|^(?:whats|what s|what is) (?:happening|going on|planned|on) (?:for )?today$|^(?:how does|how s|hows|whats|what does|what s|what is) my day (?:look(?: like)?|looking(?: like)?)(?: today)?$"
)
MORNING = re.compile(r"^good morning$")
FREE = re.compile(
    r"^(?:(?:whats|what s|what is|what are|which|what|are there|tell me|any|show me) )?(?:the |any |this weeks |this week s )?(?:games? (?:is|are) free|free (?:epic )?games?)"
    r"(?: (?:is|are|do) (?:there|they|on epic))?(?: (?:on|at|from|in) (?:the )?epic(?: games)?(?: store)?)?(?: (?:right now|now|this week|today))?$"
)
EPIC = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
_greeted = ""  # the day he already gave the briefing after "good morning"


def free_games(now: str = "") -> list[tuple[str, str]]:
    """What Epic gives away right now, each with the last day."""
    now = now or time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    try:
        elements = web._get(EPIC, locale="en-US")["data"]["Catalog"]["searchStore"]["elements"]
        found = []
        for game in elements:
            groups = (game.get("promotions") or {}).get("promotionalOffers") or []
            for offer in (o for g in groups for o in g.get("promotionalOffers") or []):
                price = game.get("price", {}).get("totalPrice", {}).get("discountPrice")
                if price == 0 and offer["discountSetting"]["discountPercentage"] == 0 and offer["startDate"] <= now < offer["endDate"]:
                    found.append((str(game["title"]), str(offer["endDate"])))
        return list(dict.fromkeys(found))
    except (KeyError, TypeError, AttributeError) as error:
        raise web.Offline("Epic's list looks different than before") from error


def _free() -> str:
    games = free_games()
    if not games:
        return "I found no free games at Epic right now."
    ends = {datetime.fromisoformat(end.replace("Z", "+00:00")).astimezone().strftime("%A") for _, end in games}
    until = f", until {ends.pop()}" if len(ends) == 1 else ""
    names = timers._and([title for title, _ in games])
    return f"Free at Epic{until}: {names}."


def _weather(city: str) -> str:
    """ "It's 41 degrees and cloudy, with a high of 45. 60 percent chance of rain or snow." """
    report = web.weather(city)
    now = re.search(r"Now (-?\d+) degrees, feels like -?\d+, ([^,]+),", report)
    today = re.search(r"Today: ([^,]+), high (-?\d+), low -?\d+, chance of rain or snow (\d+)%", report)
    if not now or not today:
        return ""
    wet = f" There's a {today[3]} percent chance of rain or snow." if int(today[3]) >= 30 else ""
    return f"It's {now[1]} degrees and {now[2]}, with a high of {today[2]}.{wet}"


def _plans(now: datetime | None = None) -> str:
    """The alarms and reminders that are still to come today."""
    now = now or datetime.now()
    today = sorted((t for t in timers.load() if t["kind"] != "timer" and now.timestamp() < t["at"] and datetime.fromtimestamp(t["at"]).date() == now.date()), key=lambda t: t["at"])
    if not today:
        return "You have no reminders today."
    parts = [f"{t['name'] or ('an alarm' if t['kind'] == 'alarm' else 'a reminder')} at {timers._clock(datetime.fromtimestamp(t['at']))}" for t in today[:4]]
    more = f", and {len(today) - 4} more" if len(today) > 4 else ""
    return f"Today: {timers._and(parts) if not more else ', '.join(parts)}{more}."


def _try(part, *given) -> str:
    try:
        return part(*given)
    except web.Offline:
        return ""


def tell(name: str, city: str, online: bool, epic: bool) -> str:
    now = datetime.now()
    # At the same time, so a slow site doesn't hold up the other.
    with ThreadPoolExecutor(2) as both:
        weather = both.submit(_try, _weather, city) if online and city else None
        free = both.submit(_try, _free) if online and epic else None
        parts = [f"{greeting(name)} It's {now.strftime('%A')}, {now.strftime('%B')} {now.day}. {seasons.countdown()}".strip(), weather.result() if weather else "", _plans(now), free.result() if free else ""]
    if online and not city:
        parts.insert(1, "For the weather, fill in your city on the Brain page.")
    elif weather and not parts[1]:
        parts[1] = "I couldn't get the weather."
    return " ".join(p for p in parts if p)


def handle_briefing(text: str, name: str = "") -> Reply | None:
    global _greeted
    said = normalize(strip_wake_word(text) or text)
    settings = load_config().get("brain", {})
    online = settings.get("internet") is not False
    if FREE.match(said):
        if not online:
            return Reply("I can't look that up, because internet is off in my settings.", chat=True)
        try:
            return Reply(_free(), chat=True)
        except web.Offline as error:
            return Reply(f"That didn't work: {error}.", chat=True)
    today = time.strftime("%Y-%m-%d")
    first = bool(MORNING.match(said)) and settings.get("briefing") is not False and _greeted != today and time.localtime().tm_hour < 12
    if not first and not ASKED.match(said):
        return None
    _greeted = today
    city = ", ".join(str(settings[k]) for k in ("city", "state") if settings.get(k))
    return Reply(tell(name, city, online, settings.get("free_games") is not False), chat=True)
