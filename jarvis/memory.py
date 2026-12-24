"""What Jarvis knows about the user. All of it stays on this PC.

Important memories last. The memory of a chat holds what only matters now, and is gone half an hour after the last words.

Facts come from the user's own words only: things they ask him to remember, and things they mention while
chatting. Web pages, the screen and Jarvis's own answers never get in here, except for the interests from their
YouTube page (feed.py), and only after they heard them and said yes.
"""

import json
import os
import re
import threading
import time
from pathlib import Path

from .apps import CONFIG, normalize
from .pc import replace
from .commands import QUESTION, WAKE, Reply, strip_wake_word

FILE = CONFIG.with_name("memory.json")
CHAT_FILE = CONFIG.with_name("chat.json")
CHAT_LASTS = 1800  # seconds after the last words
MOST_IN_CHAT = 25
MOST = 80  # facts; every one makes the brain read a little more
LONGEST = 200  # letters in a fact

REMEMBER = re.compile(
    r"^(?:please |(?:can|could) you )?(?:remember|don'?t forget|keep in mind)(?: that| this)?[\s,:]+(?P<fact>.+)$", re.IGNORECASE | re.DOTALL
)
RECALL = re.compile(
    r"^(?:what do you (?:remember|know)(?: about me)?|what have you learned(?: about me)?|what(?: is|s| s) in your memory|(?:show|tell) me what you "
    r"(?:remember|know)(?: about me)?|(?:show|open)(?: me)? your (?:memory|context)|(?:what(?: is|s| s) )?your context|how(?: is|s| s) your memory)$"
)
FORGET_ALL = re.compile(r"^(?:forget|delete|erase|clear|wipe) (?:everything(?: (?:about me|you know|you remember))?|(?:all )?your (?:whole )?memory|all of it)$")
FORGET_LAST = re.compile(r"^(?:forget (?:that|it|the last (?:one|thing))|don ?t remember that)$")
FORGET = re.compile(r"^forget (?:that |about |what i said about )?(?P<about>.+)$")
BRING_BACK = re.compile(r"^(?:remember everything again|bring (?:back your memory|your memory back)|restore your memory)$")

ABOUT_ME = re.compile(r"\b(?:i|i'm|i've|my|me|mine|we|our)\b", re.IGNORECASE)
KEY = re.compile(r"^my (?P<key>.+?) (?:is|are|was) ", re.IGNORECASE)
# Never picked up from a chat. The user can still ask for it by name.
PRIVATE = re.compile(
    r"\b(?:passwords?|passcode|pin|address|phone number|credit card|bank|social security|e-?mail|doctor|sick|depress\w*|medicine|therap\w*)\b|\d{5,}",
    re.IGNORECASE,
)
SMALL_WORDS = set("i im ive my me mine we our a an the is are was be am to of in on at and or that this it its do does have has had with for so really very like".split())


RECALL_CHAT = re.compile(
    r"^(?:what do you (?:remember|know) (?:about|from) (?:this|our|the) (?:chat|conversation)|what(?: is|s| s) in your (?:temporary|chat|short term) memory|what (?:have|did) (?:we|i) (?:been )?(?:talk(?:ed|ing)? about|sa(?:y|id))(?: today| so far| just now)?)$"
)
FORGET_CHAT = re.compile(r"^(?:forget|delete|erase|clear|wipe) (?:(?:about )?(?:this|our) (?:chat|conversation)|(?:the |your )?(?:temporary|chat|short term) memory)$")


class Memory:
    most = 0  # as many as MOST says

    def __init__(self, file: Path = FILE) -> None:
        self.file = file
        self.lock = threading.RLock()  # learning happens in the background
        self.facts: list[dict] = []
        self.read_at = 0
        self._refresh()

    def _refresh(self) -> None:
        """Read the file again if something else changed it, such as `jarvis context forget` in a terminal."""
        try:
            if (changed := self.file.stat().st_mtime_ns) == self.read_at:
                return
            self.read_at = changed
            self.facts = [f for f in json.loads(self.file.read_text()) if isinstance(f.get("fact"), str) and f["fact"]]
        except (OSError, ValueError, AttributeError, TypeError):
            self.facts = []

    def all(self) -> list[dict]:
        with self.lock:
            self._refresh()
            return list(self.facts)

    def remove(self, number: int) -> str:
        """Remove one fact by its place in the list, counted from 1. Returns it, or nothing if there is none."""
        with self.lock:
            self._refresh()
            if not 1 <= number <= len(self.facts):
                return ""
            gone = self.facts.pop(number - 1)
            self._save()
        return gone["fact"]

    @property
    def old_file(self) -> Path:
        return self.file.with_suffix(".old.json")

    def _save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        new = self.file.with_suffix(".new")
        new.touch(mode=0o600)  # only this user may read it
        new.write_text(json.dumps(self.facts, indent=1, ensure_ascii=False))
        replace(new, self.file)  # so a crash can't leave half a memory
        self.read_at = self.file.stat().st_mtime_ns

    def add(self, fact: str, told: bool) -> bool:
        """Keep a fact. False if it was known already."""
        fact = " ".join(fact.split()).strip(" .!,\"'")[:LONGEST]
        if not fact:
            return False
        with self.lock:
            self._refresh()
            if any(normalize(f["fact"]) == normalize(fact) for f in self.facts):
                return False
            if about := KEY.match(fact):  # "my favorite game is ..." replaces the old favorite
                same = lambda f: (k := KEY.match(f["fact"])) and normalize(k["key"]) == normalize(about["key"])  # noqa: E731
                self.facts = [f for f in self.facts if not same(f)]
            self.facts.append({"fact": fact, "told": told, "day": time.strftime("%Y-%m-%d")})
            while len(self.facts) > (self.most or MOST):  # what was only mentioned goes before what he was told to remember
                self.facts.remove(next((f for f in self.facts if not f.get("told")), self.facts[0]))
            self._save()
        return True

    def forget(self, about: str) -> list[str]:
        """Remove the facts that contain all of these words."""
        words = _words(about)
        with self.lock:
            self._refresh()
            gone = [f for f in self.facts if words and words <= _words(f["fact"])]
            if gone:
                self.facts = [f for f in self.facts if f not in gone]
                self._save()
        return [f["fact"] for f in gone]

    def forget_all(self) -> None:
        with self.lock:
            self._refresh()
            if self.facts:
                self._save()
                replace(self.file, self.old_file)
            self.facts = []

    def bring_back(self) -> bool:
        old = Memory(self.old_file).facts
        with self.lock:
            for fact in old:
                self.add(fact["fact"], bool(fact.get("told")))
        return bool(old)

    def for_brain(self) -> str:
        facts = "\n".join(f"- {f['fact']}" for f in self.all())
        if not facts:
            return ""
        return (
            f"\nImportant things the user told you about themselves, in their own words:\n{facts}\n"
            "Use one only if the user asks about it or can't be answered well without it. Never mention them in other answers."
        )

    def learn(self, facts: list[str], said: list[str], outdated: list[str] | None = None) -> list[str]:
        """Keep the facts the brain found, if the user really said them. Returns the new ones.

        outdated are known facts that one of them replaces.
        """
        heard = _words(" ".join(said))
        new = []
        for fact in facts[:5]:
            fact = fact.strip(" .!")
            words = _words(fact)
            # Small models like to add things. Nearly every word has to be the user's own.
            made_up = not words or len(words & heard) / len(words) < 0.8
            if not made_up and ABOUT_ME.search(fact) and not PRIVATE.search(fact) and self.add(fact, told=False):
                new.append(fact)
                self._replace(fact, outdated or [])
        return new

    def _replace(self, fact: str, outdated: list[str]) -> None:
        """Drop the known facts that this one corrects. They have to be about the same thing, or a small model could empty the memory."""
        old = {normalize(o) for o in outdated} - {normalize(fact)}
        with self.lock:
            kept = [f for f in self.facts if normalize(f["fact"]) not in old or not _words(f["fact"]) & _words(fact)]
            if len(kept) < len(self.facts):
                self.facts = kept
                self._save()


class ChatMemory(Memory):
    """What only matters in the chat of right now."""

    most = MOST_IN_CHAT

    def __init__(self, file: Path = CHAT_FILE) -> None:
        super().__init__(file)

    def _refresh(self) -> None:
        try:
            if time.time() - self.file.stat().st_mtime > CHAT_LASTS:
                self.file.unlink()
        except OSError:
            pass
        super()._refresh()

    def keep_going(self) -> None:
        """The chat isn't over yet."""
        with self.lock:
            self._refresh()
            if self.facts:
                os.utime(self.file)
                self.read_at = self.file.stat().st_mtime_ns

    def end(self) -> None:
        with self.lock:
            self.file.unlink(missing_ok=True)
            self.facts = []

    def for_brain(self) -> str:
        facts = "\n".join(f"- {f['fact']}" for f in self.all())
        return f"\nWhat the user mentioned earlier in this chat, which may be over soon:\n{facts}" if facts else ""


def _words(text: str) -> set[str]:
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in normalize(text).split()} - SMALL_WORDS


def worth_learning_from(text: str) -> list[str]:
    """The sentences that say something about the user. Questions and requests don't."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return [
        s for s in sentences
        if ABOUT_ME.search(s) and not s.rstrip().endswith("?") and not QUESTION.match(normalize(s)) and not PRIVATE.search(s)
        and not re.match(r"(?:can|could|would|will|please|show|give|find|open|play|make)\b", normalize(s))
    ]  # fmt: skip


def to_user(fact: str) -> str:
    """ "My favorite game is Terraria" as Jarvis would say it: "your favorite game is Terraria"."""
    swaps = {"i am": "you are", "i'm": "you're", "i was": "you were", "i've": "you've", "i'll": "you'll", "i'd": "you'd", "i": "you", "my": "your",
             "me": "you", "mine": "yours", "myself": "yourself", "am": "are", "you are": "I am", "you're": "I'm", "your": "my"}  # fmt: skip
    pattern = "|".join(sorted(map(re.escape, swaps), key=len, reverse=True))

    def swap(m: re.Match) -> str:
        if m[0].lower() != "you":
            return swaps[m[0].lower()]
        return "I" if re.search(r"(?:^|\b(?:when|if|that|because|how|and)) ?$", fact[: m.start()], re.IGNORECASE) else "me"

    return re.sub(rf"\b(?:{pattern}|you)\b", swap, fact, flags=re.IGNORECASE)


def is_memory_question(text: str) -> bool:
    """These are complete as they are, so there is no need to wait for more words."""
    command = strip_wake_word(text)
    return any(pattern.match(command) for pattern in (RECALL, RECALL_CHAT, FORGET_CHAT, FORGET_ALL, BRING_BACK))


def handle_memory(text: str, memory: Memory, chat: ChatMemory | None = None) -> Reply | None:
    """Do a request about memory, or return None if this isn't one."""
    spoken = WAKE.sub("", text.strip(), count=1)
    command = strip_wake_word(text)
    chat = chat or ChatMemory()
    if RECALL_CHAT.match(command):
        if not (known := chat.all()):
            return Reply("Nothing special from this chat yet.", chat=True)
        facts = [to_user(f["fact"]) for f in known[-6:]]
        return Reply(f"In this chat you said: {'. '.join(f[0].upper() + f[1:] for f in facts)}.", chat=True)
    if FORGET_CHAT.match(command):
        chat.end()
        return Reply("I forgot what you said in this chat. I still have my important memories.")
    if RECALL.match(command):
        if not (known := memory.all()):
            return Reply('Nothing about you yet. Tell me something like: remember that my favorite game is Terraria.', chat=True)
        facts = [to_user(f["fact"]) for f in known]
        shown = ". ".join(f[0].upper() + f[1:] for f in facts[-6:])
        more = f" And {len(facts) - 6} more things. To see them all, run jarvis context." if len(facts) > 6 else ""
        return Reply(f"{shown}.{more}", chat=True)
    if BRING_BACK.match(command):
        return Reply("I remember everything again." if memory.bring_back() else "There is nothing to bring back.")
    if FORGET_ALL.match(command):
        chat.end()
        if not memory.all():
            return Reply("I didn't know anything yet.")
        memory.forget_all()
        return Reply("I forgot everything about you. If that was a mistake, say: remember everything again.")
    if FORGET_LAST.match(command):
        gone = memory.remove(len(memory.all()))
        return Reply(f"I forgot that {to_user(gone)}." if gone else "I had nothing to forget.")
    if (found := FORGET.match(command)) and (gone := [*memory.forget(found["about"]), *chat.forget(found["about"])]):
        return Reply(f"I forgot that {' and that '.join(to_user(g) for g in gone)}.")
    if re.match(r"forget (?:about|that (?:i|my)|what i|my|i)\b", command):
        return Reply("I don't remember anything about that.")
    if found := REMEMBER.match(spoken):
        fact = found["fact"].strip()
        if fact.endswith("?") or re.match(r"(?:when|what|who|how|the time)\b", fact, re.IGNORECASE):
            return None  # "remember when we ...?" is a question
        if re.match(r"to\b", fact, re.IGNORECASE):
            fact = f"I need {fact}"
        known = not memory.add(fact, told=True)
        return Reply(f"{'I already know' if known else 'I will remember'} that {to_user(fact.rstrip('.!'))}.")
    return None
