"""Commands that go on from the last one: "search for castles" on the site that was just opened, "open the second result"."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import web
from .apps import App, load_config, match_app, normalize
from .commands import GOOGLE, Reply, clean, search_request, strip_wake_word
from .focus import active_title
from .search import SITES, open_result, web_search_site
from .typing import CannotType, type_text

REMEMBERED = 180  # seconds after which "search for ..." means the web again
RESULTS_LAST = 1800  # and "the second result" means nothing
SEARCHABLE = {*SITES, "spotify", "steam"} - {"google", "the web", "the internet"}
THERE = ("there", "it", "here", "that")

COUNT = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split(), 1)} | {
    w: n for n, w in enumerate("one two three four five six seven eight nine ten".split(), 1)
}  # fmt: skip
THING = r"(?:(?:search |youtube |google )?results?|videos?|links?|pages?|sites?|websites?|ones?)"
RESULT = re.compile(
    rf"^(?:please |can you |could you |now )?(?:open(?: up)?|click(?: on)?|play|go to|show(?: me)?|pick|watch|put on|select)(?: the)? "
    rf"(?:(?P<nth>{'|'.join(list(COUNT)[:10])}|\d+(?:st|nd|rd|th)|(?P<next>next|previous)(?= (?:search |youtube |google )?(?:result|link|one))) {THING}"
    rf"|(?:{THING} )?(?:number )(?P<number>{'|'.join(list(COUNT)[10:])}|\d+))(?: (?:on|from|in) (?:youtube|google|the (?:list|page)))?(?: please| now)?$"
)
_IT = r"(?:it|this|that|(?:the|this|that|my) (?:video|window|screen|game|app|stream))"
FULL = re.compile(
    rf"^(?:please |now )?(?:(?:put|make|go|turn|show|set|play|enter)(?: {_IT})?(?: (?:in|to|into|on))? |exit |leave |(?:get|take) (?:{_IT} )?out of )?(?:the )?"
    rf"full ?screen(?: mode)?(?: {_IT})?(?: please| now)?$"
)
PRESSES_F = re.compile(r"\b(?:youtube|twitch)\b", re.IGNORECASE)  # F is their own full screen key


@dataclass
class Last:
    place: str = ""  # where the user is, as far as he knows
    when: float = float("-inf")
    query: str = ""  # the last search there
    searched: float = float("-inf")
    searched_in: str = ""
    results: list[tuple[str, str]] = field(default_factory=list)
    opened: int = 0  # which of them
    video: bool = False


last = Last()


def went(place: str, query: str = "") -> None:
    """Remember where the user just went, and what they searched for there."""
    last.place, last.when, last.video = place, time.monotonic(), False
    if query:
        last.query, last.searched, last.searched_in = query, last.when, place
        last.results, last.opened = [], 0


def with_place(text: str, apps: list[App], aliases: dict[str, list[str]]) -> str:
    """ "Search for castles" right after "open YouTube" is a search on YouTube."""
    if last.place not in SEARCHABLE or time.monotonic() - last.when > REMEMBERED:
        return text
    command = strip_wake_word(text)
    asked = search_request(command)
    if not asked:
        return text
    query = next((q for place, q in asked if place in THERE), None)
    if query is None:
        found = GOOGLE.match(command)
        named = any(web_search_site(p, apps, aliases) or match_app(p, apps, aliases, True) for p, _ in asked[: -1 if found else None])
        if not found or named or "google" in command.split()[:2] or re.search(r"\b(?:online|(?:the )?(?:web|internet))\b", command):
            return text
        query = clean(found["query"])
    return f"Jarvis, search {last.place} for {query}"


def is_result(command: str) -> bool:
    return bool(RESULT.match(command))


def is_full_screen(command: str) -> bool:
    return bool(FULL.match(command))


def _find() -> str:
    """Look up the results of the last search. Returns what went wrong, if anything."""
    if not last.query or time.monotonic() - last.searched > RESULTS_LAST:
        return "Search for something first, and then I can open one of the results."
    look = {"youtube": web.youtube, "google": web.google}.get(last.searched_in)
    if look is None:
        return "I can only open results from YouTube and Google."
    if load_config().get("brain", {}).get("internet") is False:
        return "I can't see the results, because internet is off in my settings."
    if not last.results:
        try:
            last.results = look(last.query)
        except web.Offline as error:
            return f"I couldn't get the results, because {error}."
    return "" if last.results else "I found no results for that."


def open_nth(command: str) -> Reply:
    found = RESULT.match(command)
    if problem := _find():
        return Reply(problem)
    if found["next"]:
        number = last.opened + (1 if found["next"] == "next" else -1)
    else:
        word = found["nth"] or found["number"]
        number = COUNT.get(word) or int(re.match(r"\d+", word)[0])
    if not 1 <= number <= len(last.results):
        return Reply(f"I only have results 1 to {len(last.results)}.")
    title, link = last.results[number - 1]
    open_result(link)
    last.opened, last.when, last.video = number, time.monotonic(), last.searched_in == "youtube"
    # Always with the title, because the page can show another order than the one he got.
    return Reply(f"Opening number {number}: {title or link}.")


def full_screen(command: str, window: Callable[[], Reply]) -> Reply:
    """The video itself if there is one, or else the window."""
    if (last.video or re.search(r"\b(?:video|stream)\b", command)) and PRESSES_F.search(active_title()):
        try:
            type_text("f", False)
        except CannotType as error:
            return Reply(str(error))
        return Reply("Changed full screen for the video.", important=False)
    return window()


def place_of(place: str, apps: list[App], aliases: dict[str, list[str]]) -> str:
    """The name to remember for a place the user searched in."""
    return web_search_site(place, apps, aliases) or normalize(place).removesuffix(" app").removeprefix("my ")
