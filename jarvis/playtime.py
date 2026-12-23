"""How long the user has played, from the files Steam keeps on this PC."""

import difflib
import re
import time
from pathlib import Path

from . import games
from .apps import NUMBERS, normalize
from .commands import Reply
from .steam import ROOTS, installed_games

SESSION = re.compile(r"^how long (?:have i been|am i|ive been|i ve been) (?:playing|gaming|on)(?: (?:this(?: game)?|for|today|now))?$")
MOST = re.compile(r"^(?:what(?: is|s| s)? my most played(?: steam)? games?|what (?:game )?(?:have|do) i play(?:ed)? (?:the )?most|which game (?:have|do) i play(?:ed)? (?:the )?most)$")
LATELY = re.compile(r"^(?:what|how much) (?:games? )?have i (?:been playing|played)(?: (?:lately|recently|this week|the last two weeks|the past two weeks))$")
ONE = [
    re.compile(r"^(?:what(?: is|s| s) my|show(?: me)? my|tell me my)(?: steam)? play ?time (?:in|on|for|of) (?P<sure>.+)$"),
    re.compile(r"^how (?:many hours|much time|much play ?time) (?:do i have|have i (?:got|spent|played|put))(?: (?:in|on|into))? (?P<sure>.+)$"),
    re.compile(r"^how (?:long|much|many hours) (?:have i|did i|ive|i ve) (?:played?|spent (?:in|on|playing)) (?P<game>.+)$"),
]
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')


def _tree(text: str) -> dict:
    """Steam's file format: names with a value, or with more names between braces."""
    top: dict = {}
    levels, name = [top], None
    for found in TOKEN.finditer(text):
        word, brace = found[1], found[2]
        if brace == "{":
            levels.append(levels[-1].setdefault((name or "").lower(), {}))
            name = None
        elif brace == "}":
            if len(levels) > 1:
                levels.pop()
        elif name is None:
            name = word
        else:
            levels[-1][name.lower()] = word
            name = None
    return top


def minutes_played(home: Path | None = None) -> dict[str, tuple[int, int]]:
    """Minutes for each Steam number: in total, and in the last two weeks."""
    home = home or Path.home()
    files = {f.resolve() for root in ROOTS for f in (home / root).glob("userdata/*/config/localconfig.vdf")}
    if not files:
        return {}
    place = _tree(max(files, key=lambda f: f.stat().st_mtime).read_text(errors="replace"))  # the account used last
    for step in ("userlocalconfigstore", "software", "valve", "steam", "apps"):
        place = place.get(step, {})
        if not isinstance(place, dict):
            return {}
    played = {}
    for number, facts in place.items():
        if isinstance(facts, dict) and str(facts.get("playtime", "")).isdigit():
            lately = str(facts.get("playtime2wks", "0"))
            played[number] = (int(facts["playtime"]), int(lately) if lately.isdigit() else 0)
    return played


def _spoken(minutes: float) -> str:
    minutes = round(minutes)
    if minutes < 60:
        return f"{minutes} minute{'s' * (minutes != 1)}"
    hours, rest = divmod(minutes, 60)
    more = f" and {rest} minute{'s' * (rest != 1)}" if rest and hours < 10 else ""
    return f"{hours} hour{'s' * (hours != 1)}{more}"


def handle_playtime(command: str) -> Reply | None:
    if SESSION.match(command):
        if not (game := games.now()):
            return Reply("I don't see a game running.", chat=True)
        return Reply(f"You've been playing {game} for {_spoken((time.monotonic() - games.since) / 60)}.", chat=True)
    if MOST.match(command) or LATELY.match(command):
        recent = bool(LATELY.match(command))
        played = minutes_played()
        names = {number: name for name, number in installed_games().items()}
        top = sorted(((played[n][recent], names[n]) for n in played.keys() & names.keys()), reverse=True)[:3]
        top = [(minutes, name) for minutes, name in top if minutes]
        if not top:
            return Reply("Steam hasn't written down any time for your installed games.", chat=True)
        listed = ", ".join(f"{name} with {_spoken(minutes)}" for minutes, name in top)
        when = "In the last two weeks" if recent else "Your most played installed games"
        return Reply(f"{when}: {listed}.", chat=True)
    for pattern in ONE:
        if not (found := pattern.match(command)):
            continue
        sure = "sure" in found.re.groupindex
        said = " ".join(NUMBERS.get(w, w) for w in normalize(found["sure" if sure else "game"]).split())
        said = re.sub(r"^(?:playing|the game) | (?:on steam|in total|so far)$", "", said)
        if said in ("this", "this game", "it") and games.now():
            said = normalize(games.now())
        installed = {normalize(name): (name, number) for name, number in installed_games().items()}
        partial = sorted((n for n in installed if f" {said} " in f" {n} "), key=len)
        close = partial or difflib.get_close_matches(said, installed, n=1, cutoff=0.75)
        if not close:  # "how long have I played guitar" isn't about Steam
            return Reply(f"I can't find {said} in your installed Steam games.", chat=True) if sure else None
        name, number = installed[close[0]]
        total, lately = minutes_played().get(number, (0, 0))
        if not total:
            return Reply(f"Steam hasn't written down any time for {name} yet.", chat=True)
        return Reply(f"You've played {name} for {_spoken(total)}{f', {_spoken(lately)} of that in the last two weeks' if lately else ''}.", chat=True)
    return None
