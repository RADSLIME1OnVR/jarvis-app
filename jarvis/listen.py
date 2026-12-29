"""Hear "Hey Jarvis" and write down the sentence that follows. Everything runs on this PC."""

import difflib
import itertools
import os
import queue
import re
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np

from . import own_voice
from .commands import request_before
from .hearing import Hints, fix_verb, like_jarvis
from .pc import CACHE, WINDOWS

RATE = 16_000
FRAME = 1280  # 80 ms, the step size openWakeWord expects
FRAME_SECONDS = FRAME / RATE

WAKE_MODEL = "hey_jarvis_v0.1"
# The wake model was trained on "Hey Jarvis". A lone "Jarvis" often scores low, and so do some other
# words, so a low score only counts if the words that were said really include "Jarvis".
WAKE_THRESHOLD = 0.03  # each mode sets its own
QUIET = 30  # loudness below which nobody is talking
LOUDEST_HUM = 300  # a steady sound up to this loud is a fan, not a person
ABOVE_HUM = 1.6  # speech is at least this much louder than the hum
WAKE_CONTEXT = 2.5  # how much sound the wake word model looks back on
QUIET_AFTER = 2.0  # stop checking for the wake word after this much quiet
SURE_THRESHOLD = 0.7
CONFIRM_AFTER = 1.2
NAME_WITHIN = 2.0  # seconds from the start of a reply in which his name still counts as the beginning
NAME = re.compile(r"\b(?:j|ch|g|dj)[aeu]r?[vb][aei]s\b", re.IGNORECASE)  # also "Jervis", "Charvis", "Javis"
# With "Only his real name", nothing else wakes him: these are the only spellings that aren't also another name or word.
ONLY_JARVIS = r"jarv[aeiu]s|jerv[aei]s|charvis|javis"
# What the transcriber sometimes makes of "Jarvis". These are other names too, so only at the start, only when the wake word
# model heard something like "Jarvis" as well, and not in "Travis is coming over".
SOUNDS_LIKE = re.compile(
    r"^(\W*(?:(?:hey|hi|okay|ok|yo|so|um|uh)\W+)*)(?:[dt]?r[ae]r?[vb][aeiu]s|t[ae]r?[vb][aeiu]s|d[aeu]r?[vb][aei]s|jorgis|jarvus|(?:(?<=hey.)|(?<=hey..))dr[aeiy]+v[aeiou]+r?st?|tr[ae]v[aeiu]sty)\b(?!'|\W+(?:is|was|has|had|and|said|says|will|did|does|told|got|came|went)\b)",
    re.IGNORECASE,
)
SOUNDS_LIKE_THRESHOLD = 0.1


@dataclass(frozen=True)
class Name:
    """What he is also called in one of the themes.

    The wake word models for these were made for this project from computer voices. They also like things such as "ten of them", so
    what was said always has to include the name, or what the transcriber makes of it.
    """

    called: str
    spelled: str  # a pattern
    only: str  # the same without other words, for "Only his real name"

    @property
    def model(self) -> Path:
        return Path(__file__).with_name(f"{self.called.lower()}.onnx")

    @cached_property
    def anywhere(self) -> re.Pattern:
        return re.compile(rf"\b(?:{self.spelled})\b", re.IGNORECASE)

    @cached_property
    def first(self) -> re.Pattern:
        return re.compile(rf"^\W*(?:(?:hey|hi|okay|ok|yo|so|um|uh)\W+)*(?:{self.spelled})\b", re.IGNORECASE)


NAMES = {"tenna": Name("Tenna", r"t[ae]nn?(?:a|ah|er|or)|henna", r"tenn?ah?|tenor|henna"), "ultron": Name("Ultron", r"(?:[uaoe]l)tr(?:[aeo][nm]|ine?)|ultra n|hai?l ?tron", r"[uaoe]ltr[aeo][nm]|hai?ltron")}
# His name as the last word. The transcriber knows the words before it by then, so more spellings can be trusted.
LAST_NAME = {
    "jarvis": r"(?:j|ch|g|dj)[aeu]r?[vb][aei]s|[dt]?r[ae]r?[vb][aeiu]s|t[ae]r?[vb][aeiu]s|d[aeu]r?[vb][aei]s|jorgis|jarvus|jorvis",
    "tenna": r"t[ae]n{1,2}(?:a|ah|er|or)|henna|antenna|ten a",
    "ultron": r"\w{0,3}[uaoe]l ?t(?:er|r)[aeo]?r?[aeo][nm]|ultra ?r?on",
}
SPEECH_THRESHOLD = 0.5
PRE_ROLL = 1.0  # keep audio from just before detection, so the first word isn't cut off
TALKING_ON = 0.3  # the same in the middle of a sentence, where a hoarse voice often sounds like no voice
CHECK_SILENCE = 0.4  # first pause: act now if the command is already complete
END_SILENCE = 1.0
WAITS = {"quick": (CHECK_SILENCE, END_SILENCE), "normal": (0.56, 1.6), "patient": (0.8, 2.4)}  # these two, by how long the user wants him to wait
UNFINISHED = re.compile(r"\b(?:and|or|but|then|the|a|an|to|for|with|of|in|on|at|my|is|that|because|so|if|like|called|um+|uh+|er+m*)\W*$|[^.?!]$|\b(?:how|where|when|why|what) (?:do|can|did|should|would) (?:i|you|we) (?:get|find|make|build|beat|kill|craft|use|do|put|go|fix|play)\W*$", re.IGNORECASE)
THINKING = 1.2  # extra seconds after a word that no sentence ends with
LOUD_PART = 0.2  # sound this loud, next to the loudest moment of the sentence, is probably still the user
DOUBT = 3.0  # but for no more seconds than this without a clear voice, or music would keep him waiting forever
START_TIMEOUT = 4.0  # how long to wait for a command after the wake word
MAX_COMMAND = 30.0  # long enough to dictate a message
PC_CONTEXT = 2.5  # seconds of the PC's own sound to look for his name in
PC_AFTER = 0.24  # and how long after the microphone heard it, so the whole name is in there
BEFORE_NAME = 12.0  # seconds of sound to keep in memory, for "open Discord, Jarvis"
SAME_BREATH = 0.8  # a longer pause than this, and what came before belongs to something else
SENTENCE_OVER = 0.64  # this much quiet after a sentence, and he looks whether it ended with his name
SHORT_WORD = 4.0  # seconds; "stop the stopwatch" and "no, I said ..." are hardly ever longer
LONGEST_REQUEST = 9.0  # seconds of talking; anything longer is a conversation
MIN_SPEECH = 0.4  # shorter than this is only the tail of "Jarvis"

THREADS = max(1, min(4, (os.cpu_count() or 2) // 2))
AFTER_QUESTION = 10.0  # the same, if he asked something
FOLLOW_UP = 6.0  # after an answer, how long to wait for a reply that needs no wake word
STARTED_TALKING = 0.24  # shorter sounds are clicks and coughs

RETRIES = 10  # how often to look for a lost microphone before giving up
RETRY_AFTER = 2.0
SILENT_FOR = 6.0  # seconds without any sound data, not even quiet; after the PC slept, the recorder sometimes never goes on

MODELS = CACHE / "models"


class Microphone:
    """Frames from the default microphone, through PipeWire or PulseAudio."""

    def __init__(self, patient: bool = False) -> None:
        """A patient one never gives up on a lost microphone. In the background, nobody is there to start him again."""
        self.patient, self.got = patient, time.monotonic()
        self.waiting: queue.SimpleQueue[np.ndarray | None] = queue.SimpleQueue()
        self.on = threading.Event()
        self.on.set()
        threading.Thread(target=self._record, daemon=True).start()

    def _record(self) -> None:
        command = ["parec", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=80"]
        failures = 0
        while self.on.wait():
            started = time.monotonic()
            if WINDOWS:
                from .windows.sound import record

                record(RATE, FRAME, self.on.is_set, self.waiting.put)
            else:
                self._record_here(command)
            if self.on.is_set():
                # A headset was unplugged, or the sound system restarted. It usually comes back.
                failures = 1 if time.monotonic() - started > 10 else failures + 1
                if failures > RETRIES and not self.patient:
                    break
                if failures <= RETRIES:
                    print("I lost the microphone. Trying again...", flush=True)
                time.sleep(RETRY_AFTER if failures <= RETRIES else 5 * RETRY_AFTER)
                continue
            # Silence lets a sentence that was cut off by muting come to an end.
            for _ in range(round((AFTER_QUESTION + 1) / FRAME_SECONDS)):
                self.waiting.put(np.zeros(FRAME, dtype=np.int16))
        self.waiting.put(None)

    def _record_here(self, command: list[str]) -> None:
        with subprocess.Popen(command, stdout=subprocess.PIPE) as recorder:
            self.got = time.monotonic()
            threading.Thread(target=self._end_if_silent, args=(recorder,), daemon=True).start()
            while self.on.is_set() and len(data := recorder.stdout.read(FRAME * 2)) == FRAME * 2:
                self.got = time.monotonic()
                self.waiting.put(np.frombuffer(data, dtype=np.int16))
            recorder.terminate()  # when muted, nothing is recorded at all

    def _end_if_silent(self, recorder: subprocess.Popen) -> None:
        """A recorder that gives nothing at all is stuck. Ending it starts a new one."""
        while recorder.poll() is None:
            time.sleep(1)
            if time.monotonic() - self.got > SILENT_FOR:
                recorder.kill()
                return

    @property
    def muted(self) -> bool:
        return not self.on.is_set()

    def toggle_mute(self) -> None:
        if self.muted:
            self.on.set()
        else:
            self.on.clear()

    def __iter__(self) -> Iterator[np.ndarray]:
        while (frame := self._next()) is not None:
            yield frame
        raise RuntimeError(
            "The microphone stopped. Check that one is plugged in and selected in System Settings > Sound."
        )

    def _next(self) -> np.ndarray | None:
        while WINDOWS:  # Ctrl+C and a request to stop can't get through while Windows waits
            try:
                return self.waiting.get(timeout=0.5)
            except queue.Empty:
                pass
        return self.waiting.get()

    def end(self) -> None:
        """No more frames, because nobody needs them now."""
        self.waiting.put(None)
        self.on.clear()

    def nudge(self) -> None:
        """A moment of silence, so whoever waits for sound looks up. When muted, nothing else comes."""
        self.waiting.put(np.zeros(FRAME, dtype=np.int16))

    def forget(self) -> None:
        """Drop what was recorded so far, so Jarvis doesn't listen to its own voice."""
        while not self.waiting.empty():
            if self.waiting.get() is None:
                self.waiting.put(None)
                return


class Ears:
    check: Callable[[np.ndarray], str] | None = None  # writes down what was said without expecting his name
    aside: Callable[[np.ndarray], str] | None = None  # writes down what the PC itself played
    every_sentence = True  # whether to look for his name at the end of each sentence, which takes a little of the processor
    spoke = pause = trailing = 0.0  # seconds of talking in this sentence, and of quiet after it
    name_last = True  # whether the request may come before his name
    waits = WAITS["normal"]
    hum = doubt = 0.0  # how loud the room is, and for how long the user may have talked without a clear voice
    for_another = False  # whether the last reply began with somebody else's name
    strict = True  # whether only his real name wakes him, however much another word sounds like it
    ways: Callable[[np.ndarray], Iterator[str]] | None = None  # writes a sound down in several ways, for finding his name
    unnamed: Callable[[str, float], str] | None = None  # turns a sentence without his name into a command
    expects_word: Callable[[], bool] = staticmethod(lambda: False)  # whether something waits for such a word, like a stopwatch for "stop"
    patience = 0.0  # seconds to wait for the next words, if it isn't the usual time
    asked = False  # whether his last answer was a question, which takes a moment to think about

    def __init__(self) -> None:
        from openwakeword.model import Model
        from openwakeword.utils import download_models
        from openwakeword.vad import VAD

        MODELS.mkdir(parents=True, exist_ok=True)
        download_models([WAKE_MODEL], target_directory=str(MODELS))
        self.wake = Model(
            wakeword_models=[str(MODELS / f"{WAKE_MODEL}.onnx"), *(str(n.model) for n in NAMES.values())],
            inference_framework="onnx",
            melspec_model_path=str(MODELS / "melspectrogram.onnx"),
            embedding_model_path=str(MODELS / "embedding_model.onnx"),
        )
        self.wake_threshold = WAKE_THRESHOLD
        self.theme = ""  # some themes have a name that wakes him too
        self.woken = False  # whether the last command began with being called, and wasn't only a reply
        self.called = ""  # that name, if the last command began with it
        self.heard: list[np.ndarray] = []
        self.keep_listening = False  # set this after an answer to let the user simply reply
        self.typed: deque[str] = deque()  # messages from the chat page, which need no wake word
        self.was_typed = False  # whether the last command was one of those
        self.saying: Callable[[], str] = str  # what Jarvis himself is saying right now, "" if nothing
        self.vad = VAD(model_path=str(MODELS / "silero_vad.onnx"))
        self.pc_sound: Callable[[float], list[np.ndarray]] = lambda seconds: []  # what the PC itself played in the last seconds

    def _talks(self, frame: np.ndarray, talking: bool, loudest: float) -> bool:
        """Whether somebody talks in this moment. A hoarse voice in the middle of a sentence also counts by how loud it is."""
        if self.vad.predict(frame, frame_size=640) >= (TALKING_ON if talking else SPEECH_THRESHOLD):
            self.doubt = 0.0
            return True
        if self.doubt >= DOUBT or np.abs(frame.astype(np.int32)).mean() <= max(QUIET, LOUD_PART * loudest, 2.5 * self.hum):
            return False
        self.doubt += FRAME_SECONDS
        return True

    def _said_by_pc(self, sounds: list[np.ndarray], transcribe: Callable[[np.ndarray], str]) -> bool:
        """Whether his name came out of the speakers, for example from a friend in a call."""
        if any(self._named(text) or SOUNDS_LIKE.match(text) for text in map(self.aside or transcribe, sounds)):
            print("Someone in a call or video said my name, so I ignored it.", flush=True)
            return True
        return False

    def _score(self, frame: np.ndarray) -> float:
        """How much this sounds like his name. The name of a theme is never sure before it is written down."""
        scores = self.wake.predict(frame)
        others = {theme: scores.pop(theme, 0.0) for theme in NAMES}
        return max(*scores.values(), min(others.get(self.theme, 0.0), SURE_THRESHOLD - 0.01))

    def _named(self, text: str) -> bool:
        name = NAMES.get(self.theme)
        return bool(NAME.search(text) or name and name.anywhere.search(text))

    def _really_named(self, sound: np.ndarray, score: float, transcribe: Callable[[np.ndarray], str]) -> bool:
        """Whether his name is really in there, and not "drawers" or "Travis"."""
        name = NAMES.get(self.theme)
        only = re.compile(rf"\b(?:{ONLY_JARVIS}{'|' + name.only if name else ''})\b", re.IGNORECASE)
        texts = self.ways(sound) if self.ways else iter([(self.check or transcribe)(sound)])
        # A hoarse voice is often clear in only one of the ways. A sound that is hardly like his name isn't worth the work.
        return any(only.search(text) for text in itertools.islice(texts, None if score >= SOUNDS_LIKE_THRESHOLD else 1))

    def _written(self, heard: list[np.ndarray], named: float, woken: bool, transcribe: Callable[[np.ndarray], str]) -> str:
        """The words of the command. A reply such as "Hey Darwin, stop it" is meant for Darwin, though it sounds like his name."""
        sound = np.concatenate(heard)
        text = transcribe(sound)
        self.for_another = False
        if self.strict and not woken and named >= SOUNDS_LIKE_THRESHOLD and not self._really_named(sound, named, transcribe):
            self.for_another = bool(re.match(r"\W*hey\b", text, re.IGNORECASE))
            named = 0.0
        return self.as_jarvis(text, named >= SURE_THRESHOLD)

    def as_jarvis(self, text: str, woken: bool = True) -> str:
        """The command as if it began with "Jarvis", which is the only name the rest of the program knows."""
        self.called, name, self.woken = "", NAMES.get(self.theme), woken
        if woken and not NAME.search(text):
            text = SOUNDS_LIKE.sub(r"\1Jarvis", text)
            if found := own_voice.his_name(text):
                text = f"{found['before']}Jarvis{text[found.end():]}"
            if not NAME.search(text) and not (name and name.first.match(text)):
                text = like_jarvis(text, 0.5) or text  # he was called for sure by now
        text = fix_verb(NAME.sub("Jarvis", text, count=1))  # the rest of the program doesn't know every spelling
        found = (name.anywhere if woken else name.first).search(text) if name else None
        if not found or ((jarvis := NAME.search(text)) and jarvis.start() < found.start()):
            return text
        self.called = name.called
        return fix_verb(text[: name.anywhere.search(text).start()] + "Jarvis" + text[found.end() :])

    def _sentence(self, frame: np.ndarray, transcribe: Callable[[np.ndarray], str]) -> str:
        """The request, if a sentence just ended with his name. The wake word model often misses it there.

        What was said is only looked at here. Nothing is printed, saved or answered unless it was a request to him.
        """
        unnamed = self.unnamed if self.expects_word() else None
        if not unnamed and (not self.name_last or not (self.every_sentence or self.spoke)):
            return ""
        if self.vad.predict(frame, frame_size=640) >= SPEECH_THRESHOLD:
            self.spoke, self.pause = self.spoke + FRAME_SECONDS, 0.0
            return ""
        self.pause += FRAME_SECONDS
        if not self.spoke or self.pause < SENTENCE_OVER:
            return ""
        spoke, self.spoke = self.spoke, 0.0
        if not STARTED_TALKING <= spoke <= LONGEST_REQUEST:
            return ""
        if unnamed and spoke <= SHORT_WORD:
            said = list(self.before)[-round((spoke + self.pause + 0.4) / FRAME_SECONDS) :]
            if text := unnamed(transcribe(np.concatenate(said)), spoke + self.pause):
                return text
        if not self.name_last or not self.every_sentence:
            return ""
        text = self._said_first(list(self.before), transcribe)
        if text and self._said_by_pc(self.pc_sound(spoke + 2), transcribe):
            return ""
        return text

    def _said_first(self, sound: list[np.ndarray], transcribe: Callable[[np.ndarray], str]) -> str:
        """Turn "open Discord, Jarvis" around, or "" if nobody said that."""
        self.vad.reset_states()
        start = pause = 0
        talked = False
        for i, frame in enumerate(sound):
            if self.vad.predict(frame, frame_size=640) >= SPEECH_THRESHOLD:
                if pause * FRAME_SECONDS >= SAME_BREATH or not talked:
                    start = i  # a new beginning
                pause, talked = 0, True
            else:
                pause += 1
        if not talked:
            return ""
        text = transcribe(np.concatenate(sound[max(0, start - 6) :]))
        name = NAMES.get(self.theme)
        if self.strict:
            spelled = "|".join([ONLY_JARVIS, *([name.only] if name else [])])
        else:
            spelled = "|".join(LAST_NAME[n] for n in ("jarvis", *([self.theme] if name else [])))
        last = re.search(rf"\b(?P<name>{spelled})(?P<after>\W*(?:please|thanks|thank you)?\W*)$", text, re.IGNORECASE)
        if not last or not (request := request_before(text[: last.start()], last["after"])):
            return ""
        # He expects to hear his name, so he looks again without expecting it.
        if self.strict and self.ways and not self._really_named(np.concatenate(sound[max(0, start - 6) :]), 1.0, transcribe):
            return ""
        self.called = "" if re.fullmatch(LAST_NAME["jarvis"], last["name"], re.IGNORECASE) or not name else name.called
        return fix_verb(f"Jarvis, {request}")

    def commands(
        self,
        frames: Iterator[np.ndarray],
        on_wake: Callable[[], None],
        transcribe: Callable[[np.ndarray], str],
        is_complete: Callable[[str], bool],
    ) -> Iterator[str]:
        """Yield the words of each command that follows the wake word."""
        recent: deque[np.ndarray] = deque(maxlen=round(PRE_ROLL / FRAME_SECONDS))
        self.before: deque[np.ndarray] = deque(maxlen=round(BEFORE_NAME / FRAME_SECONDS))
        skipped: deque[np.ndarray] = deque(maxlen=round(WAKE_CONTEXT / FRAME_SECONDS))
        quiet = 0.0
        levels: deque[float] = deque(maxlen=round(10 / FRAME_SECONDS))
        reply_later = False  # Jarvis is still talking, and the user may answer when he is done
        for frame in frames:
            if self.typed:
                self.called, self.was_typed = "", True
                self.keep_listening = False
                yield self.typed.popleft()
                self.was_typed = False
                reply_later = self.keep_listening  # dictation can start from the chat page
                recent.clear()
                self.before.clear()
                self.wake.reset()
                continue
            recent.append(frame)
            self.before.append(frame)
            if self.saying():
                self.before.clear()  # his own words are no request
                self.spoke = 0.0
            if reply_later and not self.saying():
                reply_later = False
                text = self._reply(frames, on_wake, transcribe, is_complete)
            else:
                levels.append(np.abs(frame.astype(np.int32)).mean())
                hum = np.partition(levels, len(levels) // 10)[len(levels) // 10]  # the quieter moments
                self.hum = hum
                nobody = levels[-1] < max(QUIET, min(hum, LOUDEST_HUM) * ABOVE_HUM)
                quiet = quiet + FRAME_SECONDS if nobody else 0.0
                if quiet > QUIET_AFTER:
                    skipped.append(frame)
                    continue  # costs almost nothing
                if text := self._sentence(frame, transcribe):
                    on_wake()
                    while text is not None:
                        self.keep_listening = False
                        yield text
                        reply_later = self.keep_listening and bool(self.saying())
                        text = self._reply(frames, on_wake, transcribe, is_complete) if self.keep_listening and not reply_later else None
                    recent.clear()
                    self.before.clear()
                    self.wake.reset()
                    continue
                while skipped:  # the wake word model misses "Jarvis" without the moments before it
                    self.wake.predict(skipped.popleft())
                score = self._score(frame)
                if score < self.wake_threshold or self._named(self.saying()):  # he mustn't answer to himself
                    continue
                text = self._command(frames, list(recent), score, on_wake, transcribe, is_complete)
                if text is None:  # keep listening as if nothing happened; "Jarvis" may be starting just now
                    recent.extend(self.heard)
                    self.before.extend(self.heard[-self.new_frames :] if self.new_frames else [])
                    self.spoke, self.pause = max(self.spoke, STARTED_TALKING), self.trailing  # it may still end with his name
                    continue
                reply_later = False
            while text is not None:
                self.keep_listening = False
                yield text
                reply_later = self.keep_listening and bool(self.saying())
                text = self._reply(frames, on_wake, transcribe, is_complete) if self.keep_listening and not reply_later else None
            recent.clear()
            self.before.clear()
            self.wake.reset()

    def _reply(
        self,
        frames: Iterator[np.ndarray],
        on_wake: Callable[[], None],
        transcribe: Callable[[np.ndarray], str],
        is_complete: Callable[[str], bool],
    ) -> str | None:
        """What the user says next without the wake word, or None if they stay quiet."""
        self.vad.reset_states()
        recent: deque[np.ndarray] = deque(maxlen=round(PRE_ROLL / FRAME_SECONDS))
        talking = total = 0.0
        on_wake()
        for frame in frames:
            if self.typed:
                break
            recent.append(frame)
            total += FRAME_SECONDS
            talking = talking + FRAME_SECONDS if self.vad.predict(frame, frame_size=640) >= SPEECH_THRESHOLD else 0.0
            if talking >= STARTED_TALKING:
                started = time.monotonic() - PRE_ROLL
                self.for_another = False
                text = self._command(frames, list(recent), 1.0, lambda: None, transcribe, is_complete, talking)
                if text and any(same_words(text, (self.aside or transcribe)(sound)) for sound in self.pc_sound(time.monotonic() - started)):
                    print("That came from a call or video, so I ignored it.", flush=True)
                    return None
                return None if self.for_another else text
            if total >= (self.patience or (AFTER_QUESTION if self.asked else FOLLOW_UP)):
                break
        return None

    def _command(
        self,
        frames: Iterator[np.ndarray],
        heard: list[np.ndarray],
        score: float,
        on_wake: Callable[[], None],
        transcribe: Callable[[np.ndarray], str],
        is_complete: Callable[[str], bool],
        speech: float = 0.0,
    ) -> str | None:
        """The words of the command, or None if nobody said "Jarvis" after all."""
        woken = not speech  # and not simply replying
        earlier = list(self.before) if woken and self.name_last else []
        named = 1.0 if woken else 0.0  # how much a reply sounded like it began with his name, which may be written down as something else
        if not woken:
            self.wake.reset()
            named = max(map(self._score, heard), default=0.0)
        already = len(heard)
        self.vad.reset_states()
        silence = total = self.doubt = 0.0
        check_after, end_after = self.waits
        loudest = max((np.abs(f.astype(np.int32)).mean() for f in heard[-round(PRE_ROLL / FRAME_SECONDS) :]), default=0.0)
        sure = looked = False
        from_pc: list[np.ndarray] | None = None
        text: str | None = None  # what was said up to the current pause
        for frame in frames:
            heard.append(frame)
            if not sure:  # the score often peaks just after the word
                score = max(score, self._score(frame))
            total += FRAME_SECONDS
            if not woken and total < NAME_WITHIN:
                named = max(named, self._score(frame))
            loudest = max(loudest, np.abs(frame.astype(np.int32)).mean())
            if self._talks(frame, silence < END_SILENCE, loudest):
                speech += FRAME_SECONDS
                silence = 0.0
                text = None
            else:
                silence += FRAME_SECONDS
            if not sure and from_pc is None and total >= PC_AFTER:
                # Not later: a friend without headphones sends the user's own voice back a moment after he spoke.
                from_pc = self.pc_sound(PC_CONTEXT) if woken else []
            if not sure and total >= 0.4 and (score >= SURE_THRESHOLD or total >= CONFIRM_AFTER):
                if woken and self.strict:
                    last_look = total >= CONFIRM_AFTER
                    if looked and not last_look:
                        continue
                    looked = True
                    if not self._really_named(np.concatenate(heard), score if last_look else 0.0, transcribe):
                        if not last_look:
                            continue  # maybe the end of the word is still missing
                        self.trailing = silence
                        self.heard, self.new_frames = heard, len(heard) - already
                        return None
                elif score < SURE_THRESHOLD:
                    first = (self.check or transcribe)(np.concatenate(heard))
                    if not self._named(first) and not (score >= SOUNDS_LIKE_THRESHOLD and (SOUNDS_LIKE.match(first) or own_voice.his_name(first) or like_jarvis(first, 0.6))):
                        self.trailing = silence
                        self.heard, self.new_frames = heard, len(heard) - already
                        return None
                if from_pc and self._said_by_pc(from_pc, transcribe):
                    self.trailing = silence
                    self.heard, self.new_frames = heard, len(heard) - already
                    return None
                sure = True
                on_wake()
            # Even after very little speech, because "Jarvis, clip" is a whole command.
            if sure and silence >= check_after and text is None:
                text = self._written(heard, named, woken, transcribe)
                if is_complete(text):
                    return text
            said_more = bool(text and re.search(r"\w", re.split(NAME, text)[-1]))
            if earlier and text is not None and not said_more and silence >= SAME_BREATH:
                if first := self._said_first(earlier + heard[already:], transcribe):
                    return first
                earlier = []
            patience = end_after + (THINKING if text and said_more and UNFINISHED.search(text) else 0.0) if speech >= MIN_SPEECH or said_more else START_TIMEOUT
            if silence >= patience or total >= MAX_COMMAND:
                break
        return self._written(heard, named, woken, transcribe) if text is None else text


SPEECH = "nemo-parakeet-tdt-0.6b-v2"
SPEECH_FILES = ("encoder-model.int8.onnx", "decoder_joint-model.int8.onnx", "vocab.txt", "config.json")


def speech_model_here() -> Path | None:
    """Where the speech model is on this PC. Its page online may have a newer copy, but he shouldn't wait for that at every start."""
    from huggingface_hub import constants

    found = [f.parent for f in Path(constants.HF_HUB_CACHE).glob(f"models--*--{SPEECH.removeprefix('nemo-')}-onnx/snapshots/*/{SPEECH_FILES[0]}")]
    return next((folder for folder in found if all((folder / name).exists() for name in SPEECH_FILES)), None)


class Transcriber:
    """Speech to text with NVIDIA's Parakeet model, on the processor to leave the graphics card free."""

    def __init__(self, words: list[str]) -> None:
        import onnx_asr
        import onnxruntime

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = THREADS
        # Threads sleep between sentences, and memory goes back to the system.
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.enable_cpu_mem_arena = False
        how = {"quantization": "int8", "sess_options": options, "providers": ["CPUExecutionProvider"]}
        here = speech_model_here()
        try:
            self.model = onnx_asr.load_model(SPEECH, path=here, **how)
        except Exception as error:
            if here is None:
                raise
            print(f"The speech model on this PC is broken, so I'm getting it again: {error}", flush=True)
            self.model = onnx_asr.load_model(SPEECH, **how)
        self.words = words
        self.hints = None
        try:
            self.hints = Hints(self.model.asr)
        except AttributeError as error:  # a later version of the library may look different inside
            print(f"I listen without hints about the names on this PC: {error}", flush=True)
        self.text(np.zeros(RATE, dtype=np.int16))  # the first run is slow, so get it over with

    last: np.ndarray | None = None
    last_text = ""
    way: str | None = None  # how to listen, if not the way he learned for this voice

    def again(self, way: str = "faster") -> str:
        """The last sentence once more, a bit faster and higher. A deep, slow, hoarse voice is often clearer that way."""
        return "" if self.last is None else self._write(self.last, way)

    def surer(self) -> str:
        """The last sentence, listened to in three ways. The one that agrees most with the others is right more often than the first."""
        if self.last is None:
            return ""
        texts = [self.last_text, self.again(), self.again("brighter and faster")]
        return min(texts, key=lambda text: sum(own_voice.wrong_words(text, other) for other in texts))

    def text(self, audio: np.ndarray) -> str:
        self.last, self.last_text = audio, self.aside(audio)
        return self.last_text

    def aside(self, audio: np.ndarray) -> str:
        """What is said in a recording that isn't the user's sentence."""
        return self._write(audio, own_voice.way() if self.way is None else self.way)

    def _write(self, audio: np.ndarray, way: str) -> str:
        heard = self.model.recognize(own_voice.changed(audio, way).astype(np.float32) / 32768, sample_rate=RATE)
        return fix_words(heard, self.words)

    def without_hints(self, audio: np.ndarray) -> str:
        """For checking whether somebody said his name. With hints he would hear it too easily."""
        if not self.hints:
            return self.aside(audio)
        self.hints.on = False
        try:
            return self.aside(audio)
        finally:
            self.hints.on = True

    def ways(self, audio: np.ndarray) -> Iterator[str]:
        """What is said in a recording, listened to in different ways, without hints."""
        ways = (own_voice.way() if self.way is None else self.way, own_voice.AS_IS, "faster", "brighter and faster")
        for way in dict.fromkeys(ways):
            if self.hints:
                self.hints.on = False
            try:
                text = self._write(audio, way)
            finally:
                if self.hints:
                    self.hints.on = True
            yield text

    def expect_answer(self, asked: bool) -> None:
        """After "Should I ...?", a short yes or no is easily misheard."""
        if self.hints:
            self.hints.expect_answer(asked)

    def expect(self, names: list[str]) -> None:
        if self.hints:
            self.hints.use([*names, *self.words])


def same_words(text: str, other: str) -> bool:
    """Whether most of the text is also in the other one, in the same order."""
    words, others = (re.findall(r"[\w']+", t.lower()) for t in (text, other))
    same = sum(block.size for block in difflib.SequenceMatcher(None, words, others, autojunk=False).get_matching_blocks())
    return bool(words) and same / len(words) >= 0.6


def fix_words(text: str, words: list[str]) -> str:
    """Repair verbs that run together ("OpenSteam") and the user's own unusual names ("Zorchard")."""
    text = re.sub(r"\b(open)(?!ing\b|ed\b|er\b|ers\b|s\b|ly\b|gl\b)(\w+)", r"\1 \2", text, flags=re.IGNORECASE)
    text = fix_verb(text)
    for word in words:
        size = len(word.split())
        parts = text.split()
        for i in range(len(parts) - size + 1):
            said = " ".join(parts[i : i + size])
            bare = said.strip(".,!?")
            if difflib.SequenceMatcher(None, bare.lower(), word.lower()).ratio() >= 0.8:
                parts[i : i + size] = said.replace(bare, word).split()
                text = " ".join(parts)
                break
    return text
