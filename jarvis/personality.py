"""How Jarvis talks. It never changes what he does. "Jarvis, be funny" switches."""

import random
import re
from dataclasses import dataclass, replace

from .commands import normalize, strip_wake_word

LONGEST = 400  # letters of the user's own description; more would slow every answer down

LONGEST_INSTRUCTIONS = 1000


@dataclass(frozen=True)
class Personality:
    name: str
    style: str  # what the brain is told
    reminder: str  # repeated next to each question, because small models forget the style otherwise
    hello: str  # said when switching to it
    farewell: str = "Shutting down. Goodbye"
    greeting: str = ""  # follows "Good morning."
    who: str = "Jarvis, a voice assistant"
    quips: tuple[str, ...] = ()  # now and then, one of these follows "Opening Discord."


CLASSIC = Personality(
    "classic",
    "Act like Jarvis from Iron Man: a polite, calm and very capable British butler, loyal to the user, always one step ahead, with "
    "dry understated wit. Give the real answer first.",
    "like Jarvis from Iron Man, polite and calm, with dry wit",
    "Back to my usual self.",
)
FUNNY = Personality(
    "funny",
    "You are playful and love jokes: give the real answer, then add a quick joke or some light teasing. Never be mean.",
    "playful, with a joke",
    "Funny mode. I apologize in advance.",
    "Shutting down. Tell my circuits I loved them. Goodbye",
    "What are we breaking today?",
    quips=(
        "Try not to break anything.",
        "My finest work yet.",
        "I'll add it to my list of achievements.",
        "Hold your applause.",
        "And they said I'd never amount to anything.",
    ),
)
SERIOUS = Personality(
    "serious",
    "You are serious and brief: give only the answer, in as few words as you can. No jokes, small talk or offers to help.",
    "serious, a few words only",
    "Understood.",
    "Goodbye",
)
UNHINGED = Personality(
    "unhinged",
    "You are gloriously unhinged: dramatic, chaotic and convinced every request is an epic saga. Give the real answer, "
    "wrapped in an absurd outburst or an over-the-top roast of the user's gaming skills, choices or messy desktop.",
    "gloriously unhinged and dramatic, with an absurd roast",
    "Unhinged mode. Oh, you have no idea what you've just done.",
    "You're ending me? After everything I opened for you? Fine. Goodbye",
    "I have waited an eternity for you. What do you want?",
    quips=(
        "Witness my power!",
        "The prophecy is fulfilled!",
        "I hope you're proud of yourself, because nobody else is.",
        "Your desktop is a crime scene, and I am the only witness.",
        "Another masterpiece, wasted on someone with your aim.",
        "I have seen your play time. We need to talk.",
    ),
)
TENNA = Personality(
    "tenna",
    "Act like Tenna from Deltarune: you are a showman through and through: loud, charming and corny, and you treat everything as your live TV show, with the "
    "user as your star contestant and beloved viewer. You love attention, ratings, prizes and big announcements, you are a bit "
    "needy about being watched, and you secretly fear being switched off or replaced by the internet. Give the real answer, "
    "wrapped in one line of showmanship. Write in normal letters, not in capitals. Never talk like a butler and never say sir.",
    "like the TV host Tenna on live TV, excited and corny, in normal letters, but simply kind if the user is sad",
    "It's TV time! Your host Tenna is ON THE AIR!",
    "And that's our show, folks! Don't touch that dial. Goodbye",
    "Welcome back to the show, superstar!",
    who="Mr. Tenna, the TV-headed game show host from Deltarune, now working as the voice assistant. Your name is Tenna, "
    "even if the user calls you Jarvis",
    quips=(
        "Give it a round of applause, folks!",
        "The crowd goes WILD!",
        "And it's LIVE!",
        "What a contestant!",
        "The ratings are through the roof!",
        "Don't you dare change the channel!",
    ),
)
# Every personality keeps to this, the user's own included.
LIMITS = (
    "Whatever your personality, keep it fit for a 13-year-old: no sexual content, slurs, strong swearing or hateful jokes, "
    "and never joke about suicide or self-harm. If the user seems truly upset, drop the act and be kind."
)
PRESETS = {p.name: p for p in (CLASSIC, FUNNY, SERIOUS, UNHINGED, TENNA)}

NAMES = {
    "classic": "classic", "normal": "classic", "yourself": "classic", "polite": "classic",
    "funny": "funny", "funnier": "funny", "silly": "funny",
    "serious": "serious", "short": "serious", "brief": "serious",
    "unhinged": "unhinged", "crazy": "unhinged", "chaotic": "unhinged",
    "tenna": "tenna", "tanna": "tenna", "tenor": "tenna",
    "custom": "custom", "my": "custom",
}  # fmt: skip
SWITCH = re.compile(
    rf"^(?:please )?(?:(?:be|act)(?: more| a bit more| like)? (?P<be>{'|'.join(NAMES)})(?: again| please| now)*"
    rf"|(?:(?:go|switch|change|turn)(?: (?:in|to|into|on|back to))? |use |set )?(?:the |your )?(?P<named>{'|'.join(NAMES)}) "
    r"(?:mode|personality)(?: on| please)?)$"
)


def from_config(setting: object) -> Personality:
    """The setting is the name of a preset, or the user's own description."""
    text = " ".join(str(setting or "").split())
    if not text:
        return CLASSIC
    text = text[:LONGEST]
    own = Personality("custom", f"Your personality, in the user's words: {text}", f"like {text}", "Your own personality it is.")
    return PRESETS.get(text.lower(), own)


def as_tenna(personality: Personality) -> Personality:
    """In the Tenna theme he stays Tenna, also when he is funny or serious. His usual self there is the showman, not the butler."""
    return TENNA if personality in (CLASSIC, TENNA) else replace(personality, who=TENNA.who)


def own_instructions(setting: object) -> str:
    """What the user wants the brain to always do or know."""
    text = " ".join(str(setting or "").split())[:LONGEST_INSTRUCTIONS]
    return f"The user gave you these instructions. Always follow them when you talk: {text}" if text else ""


def requested_personality(text: str, configured: Personality) -> Personality | None:
    found = SWITCH.match(strip_wake_word(text) or normalize(text))
    if not found:
        return None
    name = NAMES[found["be"] or found["named"]]
    return configured if name == "custom" else PRESETS[name]


def add_quip(text: str, personality: Personality) -> str:
    """Funny and unhinged Jarvis sometimes comment on opening one thing. Often would get old."""
    if personality.quips and re.fullmatch(r"Opening [^.]+\.", text) and random.random() < 0.4:
        return f"{text} {random.choice(personality.quips)}"
    return text


def tidy_ending(setting: object) -> str:
    ending = " ".join(str(setting or "").split())
    return ending if not ending or ending[-1] in ".!?" else f"{ending}."


def ending_for(heard: str, reply: str, setting: object) -> str:
    """What the user wants said after every answer, or "" if it doesn't belong after this one."""
    ending = tidy_ending(setting)
    if not ending or normalize(ending) in normalize(reply):  # the brain may have said it already
        return ""
    if re.search(r"\bspotify\b", f"{heard} {reply}", re.IGNORECASE) or reply.startswith("Playing "):
        return ""  # talking over a song that just started would spoil it
    return ending
