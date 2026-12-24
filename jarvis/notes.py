"""Notes by voice, in one text file in Documents that any editor can open."""

import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from .apps import normalize
from .commands import Reply
from .folders import special
from .pc import DATA_HOME

NAME = "Jarvis notes.md"
WAIT = 45  # seconds in which the next words are the note
TAKE = re.compile(r"^(?:please |can you |could you )*(?:(?:take|make|write|add|start) (?:down )?(?:a |another )?(?:quick |new )?note|write (?:this|something) down|note this(?: down)?)(?P<rest> .+)?$")
DOWN = re.compile(r"^(?:please |can you |could you )*(?:note(?: down)?|write down|jot down) (?:that )?(?P<rest>.+)$")
READ = re.compile(r"^(?:read(?: me)?|what(?: is| are| were| was| s|s)?|show(?: me)?|tell me) (?:in |on )?my (?:(?P<last>last|latest) )?(?:(?:voice|jarvis) )?notes?(?: (?:from )?(?P<when>today|yesterday))?$|^what did i (?:write|note) down(?: (?P<day>today|yesterday))?$|^what was my last note$")
OPEN = re.compile(r"^(?:open|show me) my (?:voice|jarvis) notes(?: file)?$")
FORGET = re.compile(r"^(?:delete|remove|scratch) (?:my |the |that )?(?:last )?(?:voice )?note$")
LINE = re.compile(r"^- (\d{4}-\d\d-\d\d) (\d\d:\d\d): (.+)$", re.MULTILINE)

_waiting = 0.0
tidy = str  # what puts misheard words right, if there is something


def file() -> Path:
    return (special("documents") or DATA_HOME / "jarvis") / NAME


def load() -> list[tuple[str, str, str]]:
    try:
        return LINE.findall(file().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return []


def _add(words: str) -> Reply:
    words = tidy(words).strip(" .,:;")
    words = words[:1].upper() + words[1:]
    path = file()
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", encoding="utf-8") as notes:
        notes.write(("# Jarvis notes\n\n" if new else "") + f"- {time.strftime('%Y-%m-%d %H:%M')}: {words}\n")
    return Reply(f"Noted: {words}.", private=True)


def _as_said(rest: str, said: str) -> str:
    found = re.search(r"[\W_]+".join(map(re.escape, rest.split())) + r"\W*$", said, re.IGNORECASE)
    return found[0] if found else rest


def handle(command: str, said: str) -> Reply | None:
    global _waiting
    if _waiting and time.monotonic() < _waiting:
        _waiting = 0.0
        if re.fullmatch(r"(?:never ?mind|cancel|nothing|no|stop)", command):
            return Reply("OK, no note.")
        return _add(said)
    if OPEN.match(command):
        if not file().exists():
            return Reply("You have no notes yet. Say: take a note.")
        from .process import open_path

        open_path(str(file()))
        return Reply("Opening your notes.")
    if found := READ.match(command):
        notes = load()
        groups = found.groupdict()
        if groups["last"] or "last" in command.split():
            return Reply(f"Your last note: {notes[-1][2]}." if notes else "You have no notes yet.", chat=True, private=True)
        when = groups["when"] or groups["day"]
        if when:
            day = (datetime.now() - timedelta(days=when == "yesterday")).strftime("%Y-%m-%d")
            notes = [n for n in notes if n[0] == day]
        if not notes:
            return Reply(f"You wrote nothing down {when}." if when else "You have no notes yet. Say: take a note.", chat=True)
        shown = notes[-5:]
        return Reply(f"{'The last five of your ' + str(len(notes)) + ' notes' if len(notes) > 5 else 'Your notes'}: {'. '.join(n[2] for n in shown)}.", chat=True, private=True)
    if FORGET.match(command):
        notes = load()
        if not notes:
            return Reply("You have no notes yet.")
        text = file().read_text(encoding="utf-8")
        start = [m.start() for m in LINE.finditer(text)][-1]
        end = text.find("\n", start)
        file().write_text(text[:start] + (text[end + 1 :] if end >= 0 else ""), encoding="utf-8")
        return Reply(f"I deleted this note: {notes[-1][2]}.", private=True)
    if found := TAKE.match(command) or DOWN.match(command):
        rest = re.sub(r"^\s*(?:that|saying|to say|to|about|which says)\b ?", lambda m: "" if "about" not in m[0] else m[0].strip() + " ", found["rest"] or "").strip()
        if normalize(rest) in ("", "this", "down", "for me"):
            _waiting = time.monotonic() + WAIT
            return Reply("What should I write down?", chat=True)
        return _add(_as_said(rest, said))
    return None


def is_waiting() -> bool:
    return time.monotonic() < _waiting


def is_about(command: str) -> bool:
    return bool(TAKE.match(command) or DOWN.match(command))
