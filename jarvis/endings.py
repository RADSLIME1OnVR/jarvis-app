"""Work the user's ending into what was just said: "Opening Cheese Rolling. The rolling kinda reminds me of how I'm being watched."""

import random
import re

from .personality import ending_for

# What an answer is about, for the common ones.
ABOUT = [
    (re.compile(r"^(?:Typed|Pressed|Sent)\b"), "all this typing"),
    (re.compile(r"\bvolume\b", re.IGNORECASE), "the volume"),
    (re.compile(r"\bbrightness\b", re.IGNORECASE), "the light"),
    (re.compile(r"\b(?:timer|alarm)\b", re.IGNORECASE), "the clock ticking"),
    (re.compile(r"\bremind you\b", re.IGNORECASE), "remembering things"),
    (re.compile(r"\bscreenshot\b", re.IGNORECASE), "taking pictures"),
    (re.compile(r"\b(?:recording|clipped)\b", re.IGNORECASE), "recording things"),
    (re.compile(r"\bmuted?\b", re.IGNORECASE), "the silence"),
    (re.compile(r"\b(?:degrees|rain|sunny|cloudy|snow)\b", re.IGNORECASE), "the weather"),
    (re.compile(r"\bgaming mode\b", re.IGNORECASE), "gaming"),
    (re.compile(r"^(?:Bye|Goodbye|Shutting|Good night)\b", re.IGNORECASE), "leaving"),
]
OPENED = re.compile(r"^(?:Opening|Opened|Closing|Closed|Searching|Starting|Going to|Restoring)\s+(?:your |the |a |number \d+: )?(?P<what>[^.!?:]+)", re.IGNORECASE)
# After these, an ending with somebody in it: "how I'm being watched", "how you never sleep".
CLAUSE = re.compile(r"^(?:i|i'm|i've|i'll|you|you're|we|we're|they|they're|he|he's|she|she's|it|it's|there|there's|the|my|your|our|someone|somebody|everyone|nobody|something)\b", re.IGNORECASE)
WITH_CLAUSE = [
    "{The} {topic} kinda reminds me of how {end}.",
    "Funny, {the} {topic} always makes me think about how {end}.",
    "{Topic}, huh. Kinda like how {end}.",
    "Weird how {the} {topic} gets me thinking that {end}.",
]
ANY = ["Speaking of {topic}, {end}.", "Not to change the subject from {topic}, but {end}.", "Anyway, {end}."]
NAME = re.compile(r"(?<!^)(?<![.!?] )\b[A-Z][a-z]{2,}\b")
NO_NAME = {"jarvis", "tenna", "ultron", "hey", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
THING = re.compile(r"\b(?:a|an|the|of|my) ([a-z]{4,})(?=[?.!]|$)")
_last = ""


def _topic(reply: str, heard: str = "") -> str:
    for pattern, about in ABOUT:
        if pattern.search(reply):
            return about
    if found := OPENED.match(reply):
        what = re.split(r",| and | for | in | on ", found["what"].strip())[0].split()
        # The last word is often the funny one: "the rolling" of Cheese Rolling.
        return what[-1].lower() if len(what) > 1 and len(what[-1]) > 3 and what[-1].isalpha() else " ".join(what)
    # Otherwise what the question was about, if the answer mentions it too: "France", "the whale".
    named = [w for w in NAME.findall(heard) if w.lower() not in NO_NAME] + THING.findall(heard)
    return next((w for w in reversed(named) if re.search(rf"\b{re.escape(w)}\b", reply, re.IGNORECASE)), "")


def casual(ending: str, reply: str, heard: str = "") -> str:
    """The ending as a remark about the reply. Never the same way twice in a row."""
    global _last
    end = ending.rstrip(".!?").strip()
    if not re.match(r"I\b", end) and (len(end) < 2 or not end[1].isupper()):
        end = end[0].lower() + end[1:]
    topic = _topic(reply, heard)
    ways = ANY[-1:] if not topic else [*WITH_CLAUSE, *ANY] if CLAUSE.match(end) else ANY
    way = random.choice([w for w in ways if w != _last] or ways)
    _last = way
    ready = topic.startswith(("the ", "all this ")) or topic[:1].isupper() or topic.endswith("s") or " " in topic or topic in ("gaming", "leaving")
    if ready:  # no "the" in front of "Discord" or "the volume"
        way = way.replace("{The} {topic}", "{Topic}").replace("{the} {topic}", "{topic}")
    return way.format(The="The", the="the", topic=topic, Topic=topic[:1].upper() + topic[1:], end=end)


def after(heard: str, reply: str, settings: dict) -> str:
    """What to say after this answer, or "" if nothing belongs there."""
    if not (ending := ending_for(heard, reply, settings.get("ending"))):
        return ""
    if settings.get("casual_ending") is False:
        return ending
    if reply.rstrip().endswith(("?", "yes or no.")):
        return ""  # he waits for an answer, and a remark would get in the way
    return casual(ending, reply, heard)
