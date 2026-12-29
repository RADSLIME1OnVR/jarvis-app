"""New features that may still change. Each has its own switch on the Experimental page."""

import re

from . import aloud, backup, blender, careful, clocks, coach, countdown, dictation, downloads, feed, filming, finder, gamenews, games, lists, live, maths, notes, notices, odd, picks, quiz, screentime
from .apps import load_config, normalize
from .commands import WAKE, Reply, strip_wake_word
from .memory import Memory

# The setting, whether it is on unless the user says otherwise, and what answers. Each gets the command and the words as they were said.
FEATURES = [
    ("notes", True, notes.handle),  # first, because he may be waiting for the words of a note
    ("dictation", True, dictation.handle),
    ("blender", True, blender.handle),
    ("read_aloud", True, aloud.handle),
    ("countdown", True, countdown.handle),
    ("clocks", True, clocks.handle),
    ("downloads", True, downloads.handle),
    ("find_files", True, finder.handle),
    ("lists", True, lists.handle),
    ("math", True, maths.handle),
    ("picks", True, picks.handle),
    ("filming", True, filming.handle),
    ("notifications", True, notices.handle),
    ("screen_time", True, screentime.handle),  # it says itself that it is off
]


def is_on(name: str, usual: bool = True) -> bool:
    value = load_config().get("experimental", {}).get(name, usual)
    return value is not False if usual else value is True


def handle_experimental(text: str, brain=None) -> Reply | None:
    command = normalize(strip_wake_word(text) or text)
    said = re.sub(r"[\s.!?]+$", "", WAKE.sub("", text.strip(), count=1))
    if reply := careful.handle(command) or odd.handle(command, said) or backup.handle(command, said):
        return reply
    notes.tidy = (lambda words: careful.tidy(words, brain, games.now() or "")) if brain and (careful.is_on() or not getattr(brain, "gaming", True)) else str
    for name, usual, handle in FEATURES:
        if (name == "screen_time" or is_on(name, usual)) and (reply := handle(command, said)):
            return reply
    if gamenews.ASKED.match(command) and is_on("game_news") and load_config().get("brain", {}).get("internet") is not False:
        if reply := gamenews.handle(command, said, brain):
            return reply
    if live.is_about(command) and is_on("live_vision"):
        return _with_brain(live.handle, command, said, brain)
    if coach.is_about(command) and is_on("game_coach"):
        return _with_brain(coach.handle, command, said, brain)
    if filming.TITLES.match(command) and is_on("filming"):
        return _with_brain(lambda *words: filming.titles(words[0], words[2]), command, said, brain)
    if quiz.START.match(command) and is_on("quiz"):
        return _with_brain(quiz.handle, command, said, brain)
    if feed.START.match(command) and is_on("youtube_taste"):
        return _with_brain(feed.handle, command, said, brain)
    if feed.SUGGEST.match(command) and is_on("youtube_taste"):
        return feed.suggest(brain.memory if brain else Memory())
    return None


VAGUE = {"ANY", "BARE_STOP", "STOP", "NAME", "LINE", "LIKED", "NOT_A_VIDEO", "COMMAND", "ABOUT_IT"}  # patterns that also fit other sentences, or aren't about sentences


def is_about(text: str) -> bool:
    """Whether one of these features knows this command. Nothing is done yet."""
    command = normalize(strip_wake_word(text) or text)
    if live.is_about(command) or coach.is_about(command) or careful.SICK.match(command) or careful.WELL.match(command) or odd.ODD.match(command) or is_on("blender") and blender.is_about(command):
        return True
    for module in (aloud, backup, clocks, countdown, dictation, downloads, feed, filming, finder, gamenews, lists, notes, notices, picks, quiz, screentime):
        for name, value in vars(module).items():
            patterns = value if isinstance(value, list) else [value]
            if name.isupper() and name not in VAGUE and any(isinstance(p, re.Pattern) and p.pattern.startswith("^") and p.match(command) for p in patterns):
                return True
    return False


def _with_brain(handle, command: str, said: str, brain) -> Reply | None:
    from .brain import NoBrain

    try:
        return handle(command, said, brain)
    except NoBrain as error:
        print(f"The brain didn't work: {error}", flush=True)
        return Reply("My brain didn't answer. Ask me how my brain is.")
