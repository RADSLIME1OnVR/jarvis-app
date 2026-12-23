"""New features that may still change. Each has its own switch on the Experimental page."""

import re

from . import lists, maths, picks
from .apps import load_config, normalize
from .commands import WAKE, Reply, strip_wake_word

# The setting, whether it is on unless the user says otherwise, and what answers. Each gets the command and the words as they were said.
FEATURES = [
    ("lists", True, lists.handle),
    ("math", True, maths.handle),
    ("picks", True, picks.handle),
]


def is_on(name: str, usual: bool = True) -> bool:
    value = load_config().get("experimental", {}).get(name, usual)
    return value is not False if usual else value is True


def handle_experimental(text: str) -> Reply | None:
    command = normalize(strip_wake_word(text) or text)
    said = re.sub(r"[\s.!?]+$", "", WAKE.sub("", text.strip(), count=1))
    for name, usual, handle in FEATURES:
        if (reply := handle(command, said)) and is_on(name, usual):
            return reply
    return None
