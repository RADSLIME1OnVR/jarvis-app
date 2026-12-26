"""Learn how the user talks: he reads a few sentences, and Jarvis keeps the way of listening that gets the most words right.

The recordings are only used for this and never saved. What stays is a small file with the way, and with what the speech model
makes of his name.
"""

import difflib
import json
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Iterator

import numpy as np

from .apps import CONFIG, normalize
from .pc import replace

FILE = CONFIG.with_name("own_voice.json")
RATE = 16_000
SENTENCES = (
    "Hey Jarvis, open Steam and Discord.",
    "Hey Jarvis, turn the volume down a little.",
    "Hey Jarvis, set a timer for ten minutes.",
    "Hey Jarvis, how do I beat the last boss?",
    "Hey Jarvis, what's the weather like tomorrow?",
    "Hey Jarvis, take a note that the dragon is weak to fire.",
    "Jarvis, play some music on Spotify.",
    "Jarvis, search for the best sword in Minecraft.",
    "Jarvis, what time is it in Tokyo?",
    "Jarvis, remind me to drink some water.",
    "Jarvis, find my video called castle tour.",
    "Jarvis, tell me a joke about robots.",
)
AS_IS = "as is"
BETTER_BY = 2  # words; with so few sentences, one word less may be luck
NOT_THIS = 0.75  # this much of a sentence wrong in every way, and something else was said
MOST_NAMES = 6
WAIT_FOR_VOICE, PAUSE, LONGEST = 12.0, 1.2, 15.0  # seconds


def _faster(sound: np.ndarray, times: float) -> np.ndarray:
    return np.interp(np.arange(0, len(sound) - 1, times), np.arange(len(sound)), sound)


def _brighter(sound: np.ndarray) -> np.ndarray:
    """More of the high sounds, which a cold or a microphone at the side swallows."""
    parts, pitch = np.fft.rfft(sound), np.fft.rfftfreq(len(sound), 1 / RATE)
    return np.fft.irfft(parts * (pitch > 70) * 10 ** (0.3 * np.clip(np.log2(np.maximum(pitch, 1) / 1000), 0, 2)), len(sound))


def _louder(sound: np.ndarray) -> np.ndarray:
    loudest = np.sort(sound**2)[-max(1, len(sound) // 3) :]
    return sound * min(20.0, 3500 / max(1.0, float(np.sqrt(loudest.mean()))))


WAYS: dict[str, Callable[[np.ndarray], np.ndarray]] = {
    AS_IS: lambda sound: sound,
    "slower": lambda sound: _faster(sound, 0.93),
    "a bit faster": lambda sound: _faster(sound, 1.06),
    "faster": lambda sound: _faster(sound, 1.12),
    "much faster": lambda sound: _faster(sound, 1.18),
    "brighter": _brighter,
    "brighter and faster": lambda sound: _faster(_brighter(sound), 1.1),
    "louder": _louder,
}


def changed(sound: np.ndarray, way: str) -> np.ndarray:
    """The recording as this way of listening wants it."""
    if way == AS_IS or way not in WAYS or len(sound) < 2:
        return sound
    return np.clip(WAYS[way](sound.astype(np.float64)), -32768, 32767).astype(np.int16)


# ---- what he learned

_known: tuple[int, dict] = (0, {})


def known() -> dict:
    """What the last check found out, or {}. Reads the file again only when it changed."""
    global _known
    try:
        when = FILE.stat().st_mtime_ns
        if when != _known[0]:
            found = json.loads(FILE.read_text(encoding="utf-8"))
            names = [n for n in found.get("names", []) if isinstance(n, str) and n]
            _known = when, {**found, "way": str(found.get("way", AS_IS)), "names": names}
    except (OSError, ValueError, AttributeError, TypeError):
        _known = 0, {}
    return _known[1]


def way() -> str:
    return known().get("way", AS_IS)


def his_name(text: str) -> re.Match | None:
    """His name at the start, if it was written down the way it was in the check."""
    names = known().get("names")
    if not names:
        return None
    spelled = "|".join(r"\W+".join(map(re.escape, n.split())) for n in sorted(names, key=len, reverse=True))
    return re.match(rf"(?P<before>\W*(?:(?:hey|hi|okay|ok|yo|so|um|uh)\W+)*)(?P<name>{spelled})\b", text, re.IGNORECASE)


def save(found: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    new = FILE.with_suffix(".new")
    new.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    replace(new, FILE)


def forget() -> None:
    FILE.unlink(missing_ok=True)


# ---- the check


def _words(text: str) -> list[str]:
    return ["ten" if w == "10" else w for w in normalize(text).split()]


def wrong_words(meant: str, heard: str) -> int:
    """How many words would have to be changed, added or taken away."""
    a, b = _words(meant), _words(heard)
    row = list(range(len(b) + 1))
    for i, word in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, other in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (word != other))
    return row[-1]


def name_in(meant: str, heard: str) -> str:
    """What was written down for his name, if the rest of the sentence is right enough to tell. "" if it was his name."""
    rest, said = _words(meant.partition(",")[2]), _words(heard)
    same = [b for b in difflib.SequenceMatcher(None, rest, said, autojunk=False).get_matching_blocks() if b.size]
    if not same or same[0].a or sum(b.size for b in same) < len(rest) * 0.6:
        return ""
    name = said[: same[0].b]
    while name and name[0] in ("hey", "hi", "okay", "ok"):
        name = name[1:]
    if not 1 <= len(name) <= 4 or "jarvis" in name or len("".join(name)) < 4:
        return ""
    return " ".join(name)


def best_way(heard: list[tuple[str, dict[str, str]]]) -> dict:
    """The way that got the most words right, from each sentence and what every way made of it."""
    names: dict[str, list[str]] = {way: [] for way in WAYS}
    wrong, right = dict.fromkeys(WAYS, 0), dict.fromkeys(WAYS, 0)
    for meant, texts in heard:
        for way, text in texts.items():
            if name := name_in(meant, text):  # from now on he knows that this is his name, so it isn't wrong
                names[way].append(name)
                text = normalize(text).replace(name, "jarvis", 1)
            words = wrong_words(meant, text)
            wrong[way] += words
            right[way] += not words
    best = min(wrong, key=lambda way: (wrong[way], way != AS_IS))
    if wrong[AS_IS] - wrong[best] < BETTER_BY:
        best = AS_IS
    return {"way": best, "names": list(dict.fromkeys(names[best]))[:MOST_NAMES], "right": right[best], "before": right[AS_IS], "of": len(heard), "wrong": wrong[best], "wrong_before": wrong[AS_IS]}


def one_sentence(frames: Iterator[np.ndarray], talks: Callable[[np.ndarray], bool], seconds: float) -> np.ndarray | None:
    """The next thing somebody says, or None if nobody does. Each frame is this many seconds long."""
    heard: list[np.ndarray] = []
    talked = quiet = waited = 0.0
    for frame in frames:
        heard.append(frame)
        if talks(frame):
            talked, quiet = talked + seconds, 0.0
        else:
            quiet += seconds
            if talked < 0.3:
                talked, waited = 0.0, waited + seconds
                heard = heard[-round(0.6 / seconds) :]
                if waited > WAIT_FOR_VOICE:
                    return None
        if talked and (quiet > PAUSE or len(heard) * seconds > LONGEST):
            return np.concatenate(heard)
    return None


def result(found: dict) -> str:
    if found["of"] < len(SENTENCES) // 2:
        return "Those were too few sentences to learn from. Try it again?"
    text = f"I got {found['right']} of {found['of']} sentences completely right"
    if found["way"] != AS_IS:
        text += f", with a new way of listening that fits your voice better. The old way got {found['before']}, with {found['wrong_before']} words wrong instead of {found['wrong']}"
    elif found["wrong"]:
        text += ". The usual way of listening is still the best one for your voice"
    text += "."
    if found["names"]:
        text += f" I also know now that \"{found['names'][0]}\" at the start is my name."
    return text


def check() -> None:
    """`jarvis my-voice`. The window reads these lines: a word, a tab, and what belongs to it."""
    from openwakeword.vad import VAD

    from . import mute, state
    from .listen import FRAME_SECONDS, MODELS, SPEECH_THRESHOLD, Ears, Microphone, Transcriber

    def tell(kind: str, *words: object) -> None:
        print(kind, *words, sep="\t", flush=True)

    def until_closed() -> None:
        sys.stdin.read()  # the window closes this to stop the check
        stopped.set()
        if microphone:
            microphone.end()

    mute.LESSON.write_text(str(os.getpid()))
    if (now := state.read()) and not now.get("muted"):
        mute.press_mute()  # he sits this out until the file is gone, or he'd do what the sentences say
    stopped, microphone = threading.Event(), None
    try:
        tell("wait", "Getting ready...")
        Ears()  # gets the small models if this is the first time
        vad = VAD(model_path=str(MODELS / "silero_vad.onnx"))
        transcriber = Transcriber([])
        transcriber.way = AS_IS
        if not sys.stdin.isatty():
            threading.Thread(target=until_closed, daemon=True).start()
        microphone = Microphone()
        frames, heard = iter(microphone), []
        for number, sentence in enumerate(SENTENCES, 1):
            for attempt in range(2):
                tell("say", number, len(SENTENCES), sentence, "again" if attempt else "")
                vad.reset_states()
                microphone.forget()
                sound = one_sentence(frames, lambda f: vad.predict(f, frame_size=640) >= SPEECH_THRESHOLD, FRAME_SECONDS)
                if stopped.is_set():
                    return
                if sound is None:
                    tell("problem", "I hear nothing. Check that the right microphone is picked in your sound settings, then try again.")
                    return
                tell("got", number, len(SENTENCES))
                texts = {way: transcriber.text(changed(sound, way)) for way in WAYS}
                if min(wrong_words(sentence, t) for t in texts.values()) <= NOT_THIS * len(_words(sentence)):
                    heard.append((sentence, texts))
                    break
        found = best_way(heard)
        if found["of"] >= len(SENTENCES) // 2:
            save(found | {"when": time.strftime("%Y-%m-%d")})
        tell("done", result(found))
    except RuntimeError as error:  # no microphone
        if not stopped.is_set():
            tell("problem", error)
    finally:
        mute.LESSON.unlink(missing_ok=True)
