"""Playlists and albums in Spotify. The user's own ones need a saved link, because without a login nobody can look them up.

"Jarvis, save this playlist as gym" keeps the link that was just copied in Spotify, in [playlists] of config.toml.
"""

import difflib
import re
from dataclasses import dataclass

from . import routines
from .apps import load_config, normalize
from .commands import WAKE, Reply, strip_wake_word

LINK = re.compile(r"(?:open\.spotify\.com/(?:intl-[a-z]+/)?|spotify:)(?P<kind>playlist|album|artist|track)[/:](?P<id>[A-Za-z0-9]{22})(?![A-Za-z0-9])")
LIKED = re.compile(r"^(?:all )?(?:my |the )?(?:liked|saved|favou?rited?) (?:songs?|music|tracks?)(?: playlist)?$")
LIKED_SONGS = "spotify:collection:tracks"
KIND = r"(?P<kind>play ?lists?|albums?)"
ASKED = [
    re.compile(rf"^(?P<whose>my |our |the |a |some )?{KIND} (?:called |named |of )?(?P<name>.+)$"),
    re.compile(rf"^(?P<whose>my |our |the |a |some )?(?P<name>.+?) {KIND}(?P<by> (?:by|from) .+)?$"),
]
ONLY = re.compile(r"^(?:my |our |the |a |some )?play ?lists?$")
SAVE = [
    re.compile(r"^(?:please )?(?:save|add|remember|keep|call|name) (?:this|that|the|my)(?: spotify)? (?:play ?list|album|link)(?: as| called| named)?,? (?P<name>.+)$", re.IGNORECASE),
    re.compile(r"^(?:please )?(?:save|add|remember|keep) (?:this|that) as (?:the |my )?(?P<name>.+?) (?:play ?list|album)$", re.IGNORECASE),
]  # fmt: skip
LIST = re.compile(r"^(?:(?:what|which) play ?lists (?:do i have|are there|do you (?:have|know))|what are my play ?lists|(?:list|show)(?: me)?(?: my| the)? play ?lists)$")
DELETE = re.compile(r"^(?:forget|delete|remove) (?:(?:the |my )?play ?list (?:called |named )?(?P<a>.+)|(?:the |my )?(?P<b>.+) play ?list)$")
HOW = "In Spotify, click the three dots on the playlist, then Share, then Copy link."


@dataclass(frozen=True)
class Wanted:
    name: str  # what to call it in the answer
    link: str = ""  # Spotify's own link, or empty to look it up
    kind: str = "playlist"  # what to look up
    problem: str = ""  # what to tell the user instead of playing


def to_link(text: str) -> str | None:
    """Spotify's own link for a web link or link copied there."""
    found = LINK.search(text)
    return f"spotify:{found['kind']}:{found['id']}" if found else None


def saved() -> dict[str, str]:
    """The user's names and links."""
    entries = load_config().get("playlists", {})
    links = {str(name): to_link(str(v[0] if isinstance(v, list) and v else v)) for name, v in entries.items()}
    return {name: link for name, link in links.items() if link}


def _tidy(name: str) -> str:
    return re.sub(r"^(?:my|our|the) | (?:play ?list|album)$", "", normalize(name))


def find_saved(name: str) -> tuple[str, str] | None:
    names = {_tidy(n).replace(" ", ""): (n, link) for n, link in saved().items()}
    said = _tidy(name).replace(" ", "")  # "work out" may come back as "workout"
    close = [said] if said in names else difflib.get_close_matches(said, [n for n in names if len(n) >= 5], n=1, cutoff=0.8)
    return names[close[0]] if close else None


def wanted(query: str) -> Wanted | None:
    """The playlist or album this asks for, or None if it is about a song."""
    query = normalize(query)
    if known := next((n for n in saved().items() if _tidy(n[0]) == _tidy(query)), None):
        return Wanted(*known)
    if LIKED.match(query):
        return Wanted("liked songs", LIKED_SONGS)
    if ONLY.match(query):
        known = list(saved().items())
        if len(known) == 1:
            return Wanted(*known[0])
        names = " or ".join(name for name, _ in known)
        return Wanted("", problem=f"Which one? You saved {names}." if known else f"Which one? You haven't saved any yet. {HOW} Then say: save this playlist as, and a name.")
    found = next((m for pattern in ASKED if (m := pattern.match(query))), None)
    if not found:
        return None
    kind = "album" if found["kind"].startswith("album") else "playlist"
    name = found["name"].strip()
    if known := find_saved(name):
        return Wanted(*known)
    if (found["whose"] or "").strip() in ("my", "our"):  # a stranger's playlist with that name isn't what was meant
        return Wanted(name, problem=f"I don't have your {name} {kind} yet. {HOW.replace('playlist', kind)} Then say: save this {kind} as {name}.")
    return Wanted(name + (found.groupdict().get("by") or ""), kind=kind)


def handle_playlists(text: str) -> Reply | None:
    """Save, list or forget the user's own playlists. Playing one is up to search.py."""
    spoken, command = WAKE.sub("", text.strip(), count=1), strip_wake_word(text)
    if LIST.match(command):
        names = ", ".join(saved())
        return Reply(f"Your playlists: {names}." if names else f"You haven't saved any playlists yet. {HOW} Then say: save this playlist as, and a name.", chat=True)
    if found := DELETE.match(command):
        name = found["a"] or found["b"]
        if not (known := find_saved(name)):
            return Reply(f"You have no saved playlist called {name}.")
        routines.save("playlists", known[0], None)
        return Reply(f"I forgot the playlist {known[0]}. It's still in Spotify.")
    if not (found := next((m for pattern in SAVE if (m := pattern.match(spoken))), None)):
        return None
    name = found["name"].strip(" ,.!?\"'\u201c\u201d")
    if not name:
        return None
    from .clipboard import clipboard

    link = to_link(clipboard())
    if link is None:
        return Reply(f"I didn't find a Spotify link that you copied. {HOW} Then ask me again.")
    routines.save("playlists", name, link)
    return Reply(f"Saved. Say: play my {_tidy(name) or name} playlist.")
