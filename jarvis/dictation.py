"""Type everything the user says into the window they are using, until they say stop."""

import re
import time

from .apps import normalize
from .commands import Reply
from .typing import CannotType, type_text

START = re.compile(r"^(?:please )?(?:(?:start|begin|turn on) (?:the )?(?:dictation|dictating|dictation mode)|dictation(?: mode)?|take dictation|type (?:down )?(?:everything|what) i say|start typing what i say)$")
STOP = re.compile(r"^(?:(?:please )?(?:stop|end|quit|turn off)(?: (?:the )?(?:dictation|dictating|dictation mode|typing|writing))?|i m done(?: (?:dictating|typing))?|done|that s all|thats all)$")
ENTER = re.compile(r"^(?:press|hit) enter$|^send (?:it|that)$")
QUIET = 60.0  # seconds without a word before he stops by himself

_last: float | None = None


def is_on() -> bool:
    return _last is not None and time.monotonic() - _last < QUIET + 30


def handle(command: str, said: str) -> Reply | None:
    global _last
    if not START.match(command):
        return None
    _last = time.monotonic()
    return Reply("Go ahead, I'll type what you say. Say stop when you're done.", chat=True)


def hear(text: str) -> Reply:
    """Type this sentence. The text is as it was heard, with its capitals and punctuation."""
    global _last
    words = " ".join(text.split())
    command = normalize(words)
    without_name = re.sub(r"^(?:hey |ok |okay )?jarvis ?", "", command)
    if STOP.match(without_name):
        _last = None
        return Reply("Done typing.", chat=False)
    _last = time.monotonic()
    try:
        if ENTER.match(without_name):  # only when that is all they said
            type_text("", True)
            return Reply("Pressed Enter.", important=False)
        type_text(f"{words} ", False)
    except CannotType as error:
        _last = None
        return Reply(str(error))
    return Reply(f"Typed: {words}", important=False, private=True)
