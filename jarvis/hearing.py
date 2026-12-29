"""Help the speech model with words it can't know: his name, the commands, and the names on this PC."""

import difflib
import re
from collections.abc import Callable, Iterable

from .apps import App, load_config
from .commands import QUESTION, WAKE, strip_wake_word, text_to_type

# How much likelier a word becomes, on the model's own scale. Measured with noisy recordings: more than this and it hears
# commands in ordinary sentences.
START, REST, COMMAND, YES_OR_NO = 1.0, 3.0, 3.0, 3.0
OPENINGS = (
    "open", "close", "play", "pause", "pause the music", "skip this song", "clip that", "gaming mode", "normal mode", "change into Tenna", "change into Jarvis", "change into Ultron",
    "deafen me on Discord", "undeafen me", "mute me", "unmute me", "set the volume to", "minimize", "maximize", "take a screenshot", "type", "search", "search for",
    "analyze this", "turn on your screen", "turn off your screen", "remember that", "go to", "what", "how", "when I say", "save this playlist as", "switch to", "switch to my headset",
    "switch to my speakers", "lock the PC", "shut down the PC", "turn the brightness", "turn on Bluetooth", "open the first result", "open the second result", "open the third result", "put it in full screen", "summarize this", "summarize the document", "run diagnostics", "set a timer for", "set an alarm for", "remind me to", "cancel the timer", "organize my desktop", "organize my downloads", "put the files back", "what do my notes say about", "show my last clip", "how was my last session", "open the game folder", "save my workspace as", "restore my workspace", "what's on my clipboard", "paste that", "copy that",
    "start dictation", "stop dictation", "start a stopwatch", "stop the stopwatch", "watch my screen", "stop watching", "comment on my game", "what just happened", "take a note", "take a note that", "what did I write down", "find my file called", "find the video called", "tell me when my download is done",
    "quiz me on my", "test me on my", "what time is it in", "how many days until", "remind me", "add milk to my shopping list", "what's on my shopping list", "flip a coin", "roll a dice", "roll two dice", "pick a number", "what should I play",
    "learn what I like from my YouTube", "read this to me", "what's new in", "who just messaged me", "read my messages", "read my last message", "what did I miss", "start recording", "stop recording", "mark that", "that was funny", "give me title ideas for",
    "I'm stuck", "I need a hint", "give me a hint", "another hint", "I give up", "tell me a joke", "search for the best", "how do I beat", "lock the computer", "close everything", "turn the volume up", "turn the volume down", "make a backup",
    "rig this character", "make a rig for my character", "make a rig in Blender", "make him walk", "make him run", "make him wave", "make him jump", "add a cube in Blender", "make a mannequin", "remove the rig", "undo in Blender", "export it as FBX", "rest pose", "open Blender",
    "I'm sick", "I'm better", "happy Christmas, bro", "merry Christmas, bro", "thanks, bro", "what's up, bro", "no, I said", "did you mean", "how much battery", "empty the trash", "log out", "focus for", "screen time",
)  # fmt: skip
# Whole commands that mean the same however they are misheard. Only those that are easy to undo.
FIXED = (
    "clip that", "gaming mode", "normal mode", "change into tenna", "change into jarvis", "change into ultron", "deafen me", "undeafen me", "deafen me on discord", "undeafen me on discord",
    "mute me", "unmute me", "mute me on discord", "unmute me on discord", "pause the music", "skip this song", "next song", "take a screenshot", "turn on your screen",
    "turn off your screen", "what channel am i in",
    "watch my screen", "stop watching", "comment on my game", "just watch", "recap",
    "start dictation", "stop dictation", "start a stopwatch", "start the stopwatch", "stop the stopwatch", "who just messaged me", "read my last message", "what did i miss", "flip a coin", "read this to me", "tell me when my download is done",
    "quiz me on my notes", "test me on my notes", "stop reading my messages", "take a note", "watch my screen", "read my notes",
    "learn what i like from my youtube", "start recording", "stop recording", "what should i play", "what should i watch", "tell me a joke", "open discord and mute me",
)  # fmt: skip
CLOSE_ENOUGH = 0.78

FILLER = re.compile(r"(?<![\w'-])(?:u+m+|u+h+|e+r+m*|h+m+)(?![\w'-])[,.]*\s*", re.IGNORECASE)
TWICE = re.compile(r"\b(some|the|a|an|to|i|my|and|is|in|of|on|it|me|for|with|you|can|what|that)(?:,? \1\b)+", re.IGNORECASE)
CALLED_TWICE = re.compile(r"\bJarvis\b(?:\W+Jarvis\b)+", re.IGNORECASE)


def without_fillers(text: str) -> str:
    """ "Jarvis, um, open the the browser" without what nobody means to say."""
    plain = CALLED_TWICE.sub("Jarvis", TWICE.sub(r"\1", FILLER.sub("", text))).strip()
    return plain if re.search(r"\w", plain) else text


SPELLINGS = (("ph", "f"), ("ck", "k"), ("qu", "kw"), ("tion", "shn"), ("ght", "t"), ("kn", "n"), ("wh", "w"), ("z", "s"), ("c", "k"), ("x", "ks"))


def sound(words: str) -> str:
    """Roughly how it sounds: "daff punk" and "Daft Punk" are nearly the same."""
    words = words.lower().replace(" ", "")
    for written, spoken in SPELLINGS:
        words = words.replace(written, spoken)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouy]+", "a", words))


def alike(one: str, other: str) -> tuple[float, float]:
    """How much two phrases have in common, as they are written and as they sound."""
    written = difflib.SequenceMatcher(None, one.replace(" ", ""), other.replace(" ", ""), autojunk=False).ratio()
    return written, difflib.SequenceMatcher(None, sound(one), sound(other), autojunk=False).ratio()


class Hints:
    """Makes the words in a list likelier while the speech model writes. It still has to hear something like them."""

    def __init__(self, model) -> None:
        self.words: dict[int, str] = {i: s.lower() for i, s in model._vocab.items() if not s.startswith("<")}
        self.pieces: dict[str, list[int]] = {}
        for number, piece in self.words.items():
            self.pieces.setdefault(piece, []).append(number)
        self.anywhere: dict[str, set[str]] = {}
        self.openings = self._table(f"{hey}Jarvis{comma} {words}" for hey in ("", "Hey ") for comma in (",", "") for words in OPENINGS)
        self.answers = self._table(("Yes.", "Yes, please.", "No.", "No, thanks.", "Jarvis, yes.", "Jarvis, no."))
        self.asked = False  # whether he just asked a yes or no question
        self.on = True  # off while checking whether somebody said his name at all
        self.known: dict[tuple[int, ...], dict[int, float]] = {}
        self.names: frozenset[str] = frozenset()
        write = model._decode

        def write_with_hints(before, state, sound):
            scores, *rest = write(before, state, sound)
            if self.on and (likelier := self._likelier(tuple(before))):
                scores = scores.copy()
                for number, bonus in likelier.items():
                    scores[number] += bonus
            return scores, *rest

        model._decode = write_with_hints

    @staticmethod
    def _table(phrases: Iterable[str]) -> dict[str, set[str]]:
        """What can follow each beginning of the phrases."""
        table: dict[str, set[str]] = {}
        for phrase in phrases:
            phrase = f" {phrase.lower()}"
            for i in range(len(phrase)):
                table.setdefault(phrase[:i], set()).add(phrase[i:])
        return table

    def use(self, names: Iterable[str]) -> None:
        names = frozenset(names)
        if names != self.names:
            self.names, self.anywhere, self.known = names, self._table(names), {}

    def expect_answer(self, asked: bool) -> None:
        if asked != self.asked:
            self.asked, self.known = asked, {}

    def _likelier(self, before: tuple[int, ...]) -> dict[int, float]:
        if before in self.known:
            return self.known[before]
        if len(self.known) > 5000:
            self.known.clear()
        text, found = "".join(self.words.get(i, "") for i in before), {}

        def add(rests: Iterable[str], bonus: float) -> None:
            for rest in rests:
                for end in range(1, len(rest) + 1):
                    for number in self.pieces.get(rest[:end], ()):
                        found[number] = max(found.get(number, 0.0), bonus)

        for start in [i for i, letter in enumerate(text) if letter == " "] + [len(text)]:
            add(self.anywhere.get(text[start:], ()), REST if start < len(text) else START)
        if self.asked:
            add(self.answers.get(text, ()), YES_OR_NO)
        else:
            add(self.openings.get(text, ()), COMMAND)
        self.known[before] = found
        return found


def names_here(apps: list[App]) -> list[str]:
    """Names of apps and games, and what the user called things."""
    config = load_config()
    names = [*(a.name for a in apps), "Tenna", "Ultron", "Discord"]
    for section in ("aliases", "playlists", "routines"):
        names += map(str, config.get(section, {}))
    names += [str(say).partition(":")[2] for say in config.get("game_commands", {})]
    # Long names are never said in full, and short ones look like any other word.
    return [n for n in (re.sub(r"[^\w' -]", "", n).strip() for n in names) if 4 <= len(n) <= 32]


BASE = {
    "typing": "type", "typed": "type", "closing": "close", "closed": "close", "paused": "pause", "pausing": "pause", "skipped": "skip", "played": "play",
    "opened": "open", "opens": "open", "opening": "open", "searched": "search", "launched": "launch", "started": "start", "starts": "start", "stops": "stop", "plays": "play", "closes": "close", "takes": "take", "reads": "read", "finds": "find", "adds": "add", "locked": "lock", "added": "add", "created": "create",
    "minimized": "minimize", "minimised": "minimize", "maximized": "maximize", "maximised": "maximize", "analyzed": "analyze", "analysed": "analyze",
    "muted": "mute", "unmuted": "unmute", "deafened": "deafen", "changed": "change", "changing": "change", "switched": "switch", "clipped": "clip",
    "turned": "turn", "resumed": "resume", "remembered": "remember", "stopped": "stop", "showed": "show", "moved": "move", "saved": "save",
}  # fmt: skip
VERB = re.compile(rf"^((?:hey,? )?jarvis,? )({'|'.join(BASE)})\b", re.IGNORECASE)


def fix_verb(text: str) -> str:
    """ "Jarvis opened Discord" was a command."""

    def base(found: re.Match) -> str:
        verb = BASE[found[2].lower()]
        return found[1] + (verb.capitalize() if found[2][0].isupper() else verb)

    return VERB.sub(base, text)


FIRST = re.compile(r"^(?P<hey>\W*(?:(?:hey|hi|h|a|okay|ok|yo|so|um|uh)\b\W+)*)(?P<name>(?:j|g|dj|ch|y|dr?|tr?|sh|z)[a-z]{3,7})\b(?!'|\W+(?:is|was|has|had|and|said|says|will|did|does|told|got|came|went)\b)", re.IGNORECASE)  # fmt: skip


def like_jarvis(text: str, alike: float) -> str | None:
    """The text with his name in it, if it starts with something like "Jorvis" or "Jorgis"."""
    found = FIRST.match(text)
    if found and difflib.SequenceMatcher(None, found["name"].lower(), "jarvis").ratio() >= alike:
        return f"{found['hey']}Jarvis{text[found.end():]}"
    return None


def with_his_name(text: str, clear: Callable[[str], bool]) -> str:
    """For when he was called for sure, but his name was written down as other words: "Hey draw the sword, open Steam".

    clear tells whether something is a command beyond doubt. Without one, the text stays.
    """
    if WAKE.match(text):
        return text
    starts = [m.start() for m in re.finditer(r"[\w']+", text)][1:6]
    for start in starts:
        if clear(f"Jarvis, {text[start:]}") or clear(f"Jarvis, {SENTENCES.split(text[start:])[0]}"):
            return f"Jarvis, {text[start:]}"
    return text


SENTENCES = re.compile(r"(?<=[.!?])\s+")


def without_the_rest(text: str, clear: Callable[[str], bool], understood: Callable[[str], bool]) -> str:
    """Only the command, if somebody or a video went on talking after it: "Jarvis, open Steam. Did he really say that?"."""
    parts = SENTENCES.split(text.strip())
    if len(parts) > 1 and not strip_wake_word(parts[0]):  # "Jarvis. Open Steam."
        parts[:2] = [f"{parts[0]} {parts[1]}"]
    if len(parts) < 2 or not clear(parts[0]) or any(understood(f"Jarvis, {part}") for part in parts[1:]):
        return text
    return parts[0]


def repair(text: str, understood: Callable[[str], bool]) -> str:
    """The command that this must have been, such as "deafen me" for "deaf and mead". Anything that makes sense stays."""
    command = strip_wake_word(text)
    if not command or len(command) > 40 or QUESTION.match(command) or text_to_type(text) or understood(text):
        return text
    said = command.replace(" ", "")
    alike = {fixed: difflib.SequenceMatcher(None, said, fixed.replace(" ", ""), autojunk=False).ratio() for fixed in FIXED}
    best = max(alike, key=alike.get)
    if alike[best] < CLOSE_ENOUGH:
        return text
    name = WAKE.match(text)
    return f"{name[0] if name else 'Jarvis, '}{best}"
