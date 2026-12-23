"""Modes trade how much Jarvis uses for how much it does. "Jarvis, gaming mode" switches."""

import re
from dataclasses import dataclass

from .commands import normalize, strip_wake_word


@dataclass(frozen=True)
class Mode:
    name: str
    keep_loaded: str | None  # how long the brain keeps graphics memory; None means the user's setting
    conversation: bool  # keep listening after an answer
    wake_threshold: float  # higher means fewer checks while you talk to other people
    hello: str
    processor_threads: int | None = None  # a limit for the brain; None means the usual one
    searches_open_browser: bool = True  # False means Jarvis looks it up and says the answer
    talkative: bool = True  # False means only answers to questions are spoken


NORMAL = Mode("normal", None, True, 0.03, "Normal mode.")
# The brain leaves graphics memory straight after each answer, and teammates can't be mistaken for you replying.
GAMING = Mode("gaming", "0s", False, 0.07, "Gaming mode. I'll stay out of your way.", processor_threads=4, searches_open_browser=False, talkative=False)
MODES = {m.name: m for m in (NORMAL, GAMING)}

SWITCH = re.compile(
    r"^(?:please )?(?:(?:go|switch|change|turn)(?: (?:in|to|into|on|back to))? |enter |start |activate |set )?(?:the )?"
    r"(?P<name>gaming|game|games|normal|regular|default) (?:mode|jarvis)(?: on| please)?$"
)
OFF = re.compile(r"^(?:turn off|exit|leave|stop|end|disable) (?:the )?gam(?:e|ing) mode$|^gam(?:e|ing) mode off$")


def requested_mode(text: str) -> Mode | None:
    # "Gaming Jarvis" ends with the wake word, so nothing would be left after removing it.
    command = strip_wake_word(text) or normalize(text).removeprefix("hey ")
    if OFF.match(command):
        return NORMAL
    if found := SWITCH.match(command):
        return GAMING if found["name"].startswith("gam") else NORMAL
    return None
