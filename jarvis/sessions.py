"""What happened in each gaming session: the game, how long, and how many clips, recordings and screenshots."""

import json
import re
import time
from datetime import date

from . import clips
from .apps import load_config, normalize
from .commands import Reply, strip_wake_word
from .pc import STATE_HOME

FILE = STATE_HOME / "jarvis" / "sessions.jsonl"
SHORTEST = 120  # seconds; anything less was opened by accident
MOST = 300
LAST = re.compile(r"^(?:how (?:was|did|long was) my (?:last|latest) (?:gaming |game )?session(?: go)?|how long did i (?:just )?play(?: for)?|(?:show(?: me)?|tell me about|what was|whats) my (?:last|latest) (?:gaming |game )?session|session summary|(?:summari[sz]e|sum up) my (?:last |gaming |game )*session)$")
DAY = re.compile(r"^(?:how (?:long|much) (?:have i|did i) (?:play(?:ed)?|gamed?|been gaming)|what (?:have i|did i) (?:play(?:ed)?|been playing)) (?P<when>today|yesterday|this week)$")


def closed(game: str, seconds: float) -> str:
    """Write the session down, and say how it was. Empty if it was too short, or the user doesn't want this."""
    settings = load_config()
    if seconds < SHORTEST or settings.get("games", {}).get("summary") is False:
        return ""
    began = time.time() - seconds
    made = {kind: len(clips.files(kind, after=began)) for kind in ("clips", "recordings", "screenshots")}
    session = {"game": game, "began": round(began), "seconds": round(seconds), **made}
    if settings.get("voice", {}).get("history") is not False:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        lines = [*_lines(), json.dumps(session, ensure_ascii=False)][-MOST:]
        FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return spoken(session)


def _lines() -> list[str]:
    try:
        return FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def past() -> list[dict]:
    found = []
    for line in _lines():
        try:
            session = json.loads(line)
            session["game"], session["began"], session["seconds"]
            found.append(session)
        except (ValueError, KeyError, TypeError):
            continue
    return found


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def spoken(session: dict) -> str:
    from .playtime import _spoken

    made = [f"{n} {kind[:-1] if n == 1 else kind}" for kind in ("clips", "recordings", "screenshots") if (n := session.get(kind))]
    return f"You played {session['game']} for {_spoken(session['seconds'] / 60)}{f' and made {_and(made)}' if made else ''}."


def handle_sessions(text: str) -> Reply | None:
    from .playtime import _spoken

    command = strip_wake_word(text)
    if LAST.match(command):
        known = past()
        return Reply(spoken(known[-1]) if known else "I haven't seen a gaming session yet. I start counting when a game opens while I'm on.", chat=True)
    if not (found := DAY.match(command)):
        return None
    start, end = clips.span(found["when"], date.today())
    played: dict[str, float] = {}
    for session in past():
        if start <= session["began"] < end:
            name = next((n for n in played if normalize(n) == normalize(session["game"])), session["game"])
            played[name] = played.get(name, 0) + session["seconds"]
    if not played:
        return Reply(f"I saw no finished games {found['when']}.", chat=True)
    listed = _and([f"{name} for {_spoken(s / 60)}" for name, s in sorted(played.items(), key=lambda p: -p[1])])
    total = f" That is {_spoken(sum(played.values()) / 60)} in total." if len(played) > 1 else ""
    return Reply(f"{found['when'].capitalize()} you played {listed}.{total}", chat=True)
