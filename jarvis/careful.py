"""What helps when he hears the user wrong: corrections he learns from, asking "did you mean", and a mode for a sore throat."""

import difflib
import json
import re
import time
from collections.abc import Callable, Iterable

from .apps import CONFIG, load_config, normalize, set_setting
from .commands import OPEN, QUESTION, WAKE, Reply, strip_wake_word
from .hearing import FIXED, alike
from .pc import replace

FILE = CONFIG.with_name("heard.json")
MOST = 200
SICK = re.compile(r"^(?:(?:i m|i am|im|i feel|i ve been|i have been) (?:(?:so|really|still|kinda|a bit|pretty|very|feeling) )*(?:sick|ill|under the weather|hoarse|losing my voice)|i(?: ve)?(?: have)?(?: got| caught)? (?:a |the )?(?:cold|flu|sore throat|stuffy nose|blocked nose)|my (?:voice|throat|nose) (?:is|s|sounds) (?:.{0,20})?(?:gone|hoarse|sore|weird|sick|off|stuffy|blocked|bad)|(?:turn on |use )?(?:sick|careful)(?: voice| listening)?(?: mode)?(?: on)?|listen (?:more )?carefully(?: to me)?)(?: (?:today|right now|now|again|so .+))?$")
WELL = re.compile(r"^(?:(?:i m|i am|im|i feel) (?:(?:feeling|all|much|finally) )*(?:better|healthy|well)(?: (?:now|again))?|(?:i m|i am|im) (?:not (?:sick|ill)(?: anymore| any more)?|no longer sick)|my voice is (?:back|fine|normal)(?: again| now)?|(?:turn off (?:the )?(?:sick|careful)(?: voice| listening)?(?: mode)?|(?:sick|careful)(?: voice| listening)?(?: mode)? off))$")
NO = re.compile(r"^(?:no|nope|wrong|that s wrong|that s not (?:it|right|what i said))?\W*(?:(?:i|i ve) (?:said|meant|mean|was saying|say)|i (?:actually |really )(?:said|meant)|it s supposed to be|it should be|what i said was)\W+(?P<right>.+?)(?:,? (?:not|instead of) (?P<wrong>.+))?$", re.IGNORECASE)
ASK_FROM = 0.62  # in the sick voice mode
USUAL, SOUNDS = 0.7, 0.76  # otherwise: how much it is like a command on average, and how much it has to sound like it
NO_COMMAND = re.compile(r"^(?:i|you|he|she|it|we|they|this|that|there|my|your|yes|no|thanks|thank|add)\b")
SMALL = set("a an the to of in on at it is my me you i and or for with that this do be was are not no yes he she we they as by so if up out off".split())
_last = ""  # what he heard last, without his name
_when = 0.0
SOON = 12.0  # seconds in which "no, I said ..." needs no name


def is_on() -> bool:
    return load_config().get("voice", {}).get("sick_voice") is True


def handle(command: str) -> Reply | None:
    if SICK.match(command):
        set_setting("sick_voice", "true")
        return Reply("Sorry to hear that, get well soon. I'll listen more carefully, wait longer for you, and ask when I'm not sure. Tell me when you're better.", chat=False)
    if WELL.match(command) and (is_on() or "sick" in command or "careful" in command):
        set_setting("sick_voice", "false")
        return Reply("Good to hear! I'm back to normal listening.")
    return None


# ---- corrections


def _load() -> dict[str, dict[str, str]]:
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
        return {kind: {str(a): str(b) for a, b in found.get(kind, {}).items()} for kind in ("commands", "words")}
    except (OSError, ValueError, AttributeError):
        return {"commands": {}, "words": {}}


def learn(wrong: str, right: str, kind: str = "commands") -> None:
    known, wrong = _load(), normalize(wrong)
    if not wrong or wrong == normalize(right) or (kind == "words" and (set(wrong.split()) <= SMALL or len(wrong) < 4)):
        return
    known[kind].pop(wrong, None)
    known[kind][wrong] = right.strip(" .,!?")
    known[kind] = dict(list(known[kind].items())[-MOST:])
    FILE.parent.mkdir(parents=True, exist_ok=True)
    new = FILE.with_suffix(".new")
    new.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
    replace(new, FILE)


def words() -> list[str]:
    """The words the user had to correct, for the speech model to expect."""
    return [w for w in _load()["words"].values() if 4 <= len(w) <= 32]


def fix(text: str) -> str:
    """The text with everything put right that the user corrected before."""
    known = _load()
    name = WAKE.match(text)
    if right := known["commands"].get(strip_wake_word(text)):
        return f"{name[0] if name else 'Jarvis, '}{right}"
    for wrong, right in known["words"].items():
        text = re.sub(rf"\b{re.escape(wrong)}\b", lambda m: right, text, flags=re.IGNORECASE)
    return text


def heard(text: str) -> None:
    global _last, _when
    _last, _when = WAKE.sub("", text.strip(), count=1), time.monotonic()


def may_correct() -> bool:
    return bool(_last) and time.monotonic() - _when < SOON


def just_no(text: str) -> str:
    """ "No, I said open Steam", right after he got it wrong. It has to begin with the no, because people also say "I said" to each other."""
    return f"Jarvis, {text}" if may_correct() and re.match(r"\W*(?:no|nope|wrong)\b", text, re.IGNORECASE) and NO.match(text.strip()) else ""


def _put_in(right: str, whole: str) -> tuple[str, str] | None:
    """The sentence with the part replaced that sounds most like the correction, and that part."""
    parts, size, best = whole.split(), len(right.split()), (0.0, 0, 0)
    for long in (size, size - 1, size + 1):
        for start in range(len(parts) - long + 1 if long > 0 else 0):
            alike = difflib.SequenceMatcher(None, normalize(" ".join(parts[start : start + long])).replace(" ", ""), normalize(right).replace(" ", ""), autojunk=False).ratio()
            best = max(best, (alike + 0.1 * (long == size), start, start + long))
    alike, start, end = best
    if alike < 0.5:
        return None
    end_mark = re.search(r"[.,!?]*$", parts[end - 1])[0]
    return " ".join([*parts[:start], right + end_mark, *parts[end:]]), " ".join(parts[start:end])


def _spot(wrong: str, right: str) -> tuple[str, str]:
    """Only the words that differ: "winked to fire" and "weak to fire" are about "winked" and "weak"."""
    a, b = wrong.strip(" .,!?").split(), right.split()
    while a and b and normalize(a[0]) == normalize(b[0]):
        a, b = a[1:], b[1:]
    while a and b and normalize(a[-1]) == normalize(b[-1]):
        a, b = a[:-1], b[:-1]
    return " ".join(a), " ".join(b)


def correction(text: str, understood: Callable[[str], bool]) -> tuple[str, str] | None:
    """ "No, I said weak to fire" is the last sentence again, but right. Returns it, and what he heard before."""
    said = WAKE.sub("", text.strip(), count=1).strip()
    if not _last or not (found := NO.match(said)):
        return None
    right = found["right"].strip(" .!?")
    if understood(f"Jarvis, {right}") or normalize(right).split()[:1] == normalize(_last).split()[:1]:
        learn(_last, right)
        return right, _last
    wrong = (found["wrong"] or "").strip(" .!?")
    if wrong and (there := re.search(rf"\b{re.escape(wrong)}\b", _last, re.IGNORECASE)):
        learn(wrong, right, "words")
        return f"{_last[: there.start()]}{right}{_last[there.end() :]}", _last
    if not (put := _put_in(right, _last)):
        return None
    whole, part = put
    wrong, better = _spot(part, right)
    learn(wrong, better, "words")
    return whole, _last


# ---- did you mean


def guess(text: str, understood: Callable[[str], bool], names: Iterable[str] = ()) -> str:
    """A command this may have been, for asking. "" if it makes sense, or is like nothing he knows."""
    command = strip_wake_word(text)
    if not command or len(command) > 40 or understood(text):
        return ""
    if names and (found := OPEN.match(command)):
        known = {normalize(n): n for n in names}
        if near := difflib.get_close_matches(normalize(found[1]), known, 1, 0.6):
            return f"open {known[near[0]]}"
    near = {c: alike(command, c) for c in FIXED}
    best = max(near, key=lambda c: sum(near[c]))
    written, sounds = near[best]
    if is_on():
        return best if written >= ASK_FROM else ""
    if QUESTION.match(command) or NO_COMMAND.match(command):
        return ""
    return best if (written + sounds) / 2 >= USUAL and sounds >= SOUNDS else ""


FORM = {"type": "object", "properties": {"sentence": {"type": "string", "maxLength": 300}}, "required": ["sentence"]}


def tidy(words: str, brain, about: str = "") -> str:
    """The sentence as it must have been meant, if the brain finds a word that makes no sense there but sounds like one that does."""
    messages = [
        {"role": "system", "content": "You fix speech recognition mistakes. Sometimes a word was heard wrong. If a word makes no sense in its sentence, replace it with the word that sounds almost the same and does make sense. Example: \"the dragon is week too ice\" becomes \"the dragon is weak to ice\". Change nothing else: no better style, no other names, no added words. If everything makes sense, repeat the sentence exactly."},
        {"role": "user", "content": (f"(The user is playing {about}.)\n" if about else "") + words},
    ]
    try:
        answer = brain._chat(messages, options={"temperature": 0, "num_predict": 150}, format=FORM).get("content") or ""
        better = " ".join(str(json.loads(answer)["sentence"]).split())
    except (ValueError, KeyError, TypeError):
        return words
    except Exception as error:  # a note must never get lost because the brain is off
        print(f"I couldn't check that sentence: {error}", flush=True)
        return words
    old, new = normalize(words).split(), normalize(better).split()
    same = sum(b.size for b in difflib.SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks())
    alike = difflib.SequenceMatcher(None, "".join(old), "".join(new), autojunk=False).ratio()
    return better if better and abs(len(old) - len(new)) <= 1 and alike >= 0.75 and same >= len(old) - max(1, len(old) // 4) else words
