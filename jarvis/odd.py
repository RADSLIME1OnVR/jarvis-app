""" "Jarvis, that was weird" keeps the last few messages, so the user can show them to whoever works on him. Only on this PC."""

import re
import time

from . import chat
from .commands import Reply
from .pc import STATE_HOME, replace

FILE = STATE_HOME / "jarvis" / "odd-chats.txt"
COPIED = FILE.with_name("odd-chats-copied.txt")
ODD = re.compile(
    r"^(?:(?:ok|okay|um|uh|lol|bro|dude|what|well|no) )*(?:that (?:was|sounded|s) (?:(?:so|really|kinda|a bit|pretty|very|super|just|such) )*(?:a )?(?:weird|odd|strange|wrong|off|nonsense|dumb|stupid)(?: (?:answer|reply|thing to say|response))?"
    r"|that (?:made|makes) no sense|(?:you re|you are|stop) (?:being )?(?:acting )?weird|weird(?: answer| reply)?|(?:save|flag|report|mark) (?:that|this|the last|this last) (?:chat|answer|reply|conversation|message)(?: as (?:weird|odd|wrong))?)$"
)
LAST = 6  # messages
LARGEST = 60_000  # letters; the oldest go first


def save(note: str = "") -> int:
    """Keep the last messages. Returns how many."""
    lines = chat.read()
    if lines and lines[-1]["who"] == "you" and ODD.match(re.sub(r"[^\w ]", " ", lines[-1]["words"].lower()).replace("jarvis", "").strip()):
        lines = lines[:-1]
    lines = lines[-LAST:]
    if not lines:
        return 0
    from .update import version

    try:
        before = FILE.read_text(encoding="utf-8")
    except OSError:
        before = ""
    words = "\n".join(f"{'You' if m['who'] == 'you' else 'Jarvis'}: {m['words']}" for m in lines)
    if before.rstrip().endswith(words):
        return len(lines)  # the same ones again
    FILE.parent.mkdir(parents=True, exist_ok=True)
    new = FILE.with_suffix(".new")
    new.unlink(missing_ok=True)
    new.touch(mode=0o600)
    new.write_text(f"{before}--- {time.strftime('%Y-%m-%d %H:%M')}, version {version()}{', ' + note if note else ''}\n{words}\n\n"[-LARGEST:], encoding="utf-8")
    replace(new, FILE)
    return len(lines)


def count() -> int:
    try:
        return FILE.read_text(encoding="utf-8").count("\n--- ") + 1
    except OSError:
        return 0


def take() -> str:
    """All of them, for the clipboard. They are kept once more under another name."""
    try:
        text = FILE.read_text(encoding="utf-8").strip()
        replace(FILE, COPIED)
    except OSError:
        return ""
    return text


def handle(command: str, said: str) -> Reply | None:
    if not ODD.match(command):
        return None
    if not save():
        return Reply("I have nothing to save yet.")
    return Reply("Sorry about that. I saved it. The Chat page of my app can copy all the odd ones at once.")
