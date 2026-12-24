"""New features that may still change. Each has its own switch on the Experimental page."""

import re

from . import aloud, clocks, countdown, dictation, downloads, feed, finder, gamenews, lists, maths, notes, picks, quiz, screentime
from .apps import load_config, normalize
from .commands import WAKE, Reply, strip_wake_word
from .memory import Memory

# The setting, whether it is on unless the user says otherwise, and what answers. Each gets the command and the words as they were said.
FEATURES = [
    ("notes", True, notes.handle),  # first, because he may be waiting for the words of a note
    ("dictation", True, dictation.handle),
    ("read_aloud", True, aloud.handle),
    ("countdown", True, countdown.handle),
    ("clocks", True, clocks.handle),
    ("downloads", True, downloads.handle),
    ("find_files", True, finder.handle),
    ("lists", True, lists.handle),
    ("math", True, maths.handle),
    ("picks", True, picks.handle),
    ("screen_time", True, screentime.handle),  # it says itself that it is off
]


def is_on(name: str, usual: bool = True) -> bool:
    value = load_config().get("experimental", {}).get(name, usual)
    return value is not False if usual else value is True


def handle_experimental(text: str, brain=None) -> Reply | None:
    command = normalize(strip_wake_word(text) or text)
    said = re.sub(r"[\s.!?]+$", "", WAKE.sub("", text.strip(), count=1))
    for name, usual, handle in FEATURES:
        if (name == "screen_time" or is_on(name, usual)) and (reply := handle(command, said)):
            return reply
    if gamenews.ASKED.match(command) and is_on("game_news") and load_config().get("brain", {}).get("internet") is not False:
        if reply := gamenews.handle(command, said, brain):
            return reply
    if quiz.START.match(command) and is_on("quiz"):
        return _with_brain(quiz.handle, command, said, brain)
    if feed.START.match(command) and is_on("youtube_taste"):
        return _with_brain(feed.handle, command, said, brain)
    if feed.SUGGEST.match(command) and is_on("youtube_taste"):
        return feed.suggest(brain.memory if brain else Memory())
    return None


def _with_brain(handle, command: str, said: str, brain) -> Reply | None:
    from .brain import NoBrain

    try:
        return handle(command, said, brain)
    except NoBrain as error:
        print(f"The brain didn't work: {error}", flush=True)
        return Reply("My brain didn't answer. Ask me how my brain is.")
