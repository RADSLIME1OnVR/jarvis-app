"""Jarvis's own voice, made on this PC with Piper."""

import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from pathlib import Path

from . import chat
from .blips import blips
from .history import note_error
from .pc import CACHE, WINDOWS


@dataclass(frozen=True)
class Kind:
    model: str  # its name at Piper
    about: str
    robotic: float = 0.0  # unless the user picked an amount
    pitch: float = 1.0
    speed: float = 1.0
    lively: float = 1.0  # more variation in tone and rhythm
    old_tv: bool = False
    doubled: bool = False  # a second, lower voice right under it


KINDS = {
    "alan": Kind("en_GB-alan-medium", "a British butler, the usual one when I use words", robotic=0.5),
    "northern": Kind("en_GB-northern_english_male-medium", "a man from the north of England"),
    "ryan": Kind("en_US-ryan-medium", "a clear American man"),
    "joe": Kind("en_US-joe-medium", "a relaxed American man"),
    "norman": Kind("en_US-norman-medium", "an older American man"),
    "amy": Kind("en_US-amy-medium", "a friendly American woman"),
    "alba": Kind("en_GB-alba-medium", "a Scottish woman"),
    "jenny": Kind("en_GB-jenny_dioco-medium", "a warm British woman"),
    "host": Kind("en_US-ryan-medium", "an excited game show host on an old TV", pitch=1.12, speed=1.12, lively=1.45, old_tv=True),
    "ultron": Kind("en_US-joe-medium", "a deep robot voice for Ultron", robotic=0.6, pitch=0.74, speed=1.08, lively=0.9, doubled=True),
    "blips": Kind("", "only talking sounds while you read my Tenna screen"),
}
USUAL = "alan"  # the usual one with words
DEFAULT = "blips"  # unless the user picked another
DEFAULT_VOLUME = 0.35  # 1.0 is as loud as the voice goes
VOICES = CACHE / "voices"


def robotic(sound: np.ndarray, rate: int, amount: float) -> np.ndarray:
    """Give a voice a metallic, computer-like ring. sound is between -1 and 1."""
    if amount <= 0 or not len(sound):
        return sound
    tail = np.zeros(rate // 10)
    dry = np.concatenate([sound, tail])
    wet = dry.copy()
    # Very short echoes make the ring; a real room would never be this regular.
    for milliseconds, strength in ((5, 0.55), (10, 0.4), (15, 0.28), (23, 0.18), (37, 0.12)):
        delay = rate * milliseconds // 1000
        wet[delay:] += dry[:-delay] * strength
    # A slow hum through the voice makes it less human.
    hum = 1 - 0.25 * amount * (0.5 + 0.5 * np.sin(2 * np.pi * 55 * np.arange(len(dry)) / rate))
    mixed = (dry * (1 - 0.6 * amount) + wet * 0.6 * amount) * hum
    return mixed * (np.abs(sound).max() / max(np.abs(mixed).max(), 1e-6))


def old_tv(sound: np.ndarray, rate: int) -> np.ndarray:
    """The small, slightly overdriven speaker of an old television."""
    if not len(sound):
        return sound
    size = len(sound)
    tones = np.fft.rfft(sound, size)
    pitch = np.fft.rfftfreq(size, 1 / rate)
    # Little bass, little treble, and a bump where small speakers are loudest.
    tones *= 1 / (1 + (260 / np.maximum(pitch, 1)) ** 4) / (1 + (pitch / 4800) ** 6) * (1 + 0.9 * np.exp(-(((pitch - 1900) / 900) ** 2)))
    small = np.fft.irfft(tones, size)
    loud = np.tanh(small / max(np.abs(small).max(), 1e-6) * 2.2)
    return loud * np.abs(sound).max() / max(np.abs(loud).max(), 1e-6)


def doubled(sound: np.ndarray, rate: int) -> np.ndarray:
    """The same words again at three quarters of the pitch, under the voice, as if a big machine speaks along."""
    size, half = 1024, 512
    if len(sound) < 4 * size:
        return sound
    window = np.hanning(size + 1)[:-1]
    low = np.zeros(len(sound) + 2 * size)
    # Each short piece is played slower in its own place, so the words keep their timing.
    for start in range(0, len(sound) - size, half):
        piece = np.interp(np.arange(size) * 0.75, np.arange(size), sound[start : start + size])
        low[start : start + size] += piece * window
    mixed = sound + 0.6 * low[: len(sound)]
    return mixed * (np.abs(sound).max() / max(np.abs(mixed).max(), 1e-6))


ASK = re.compile(r"^(?:what|which)(?: other)? voices (?:do you have|are there|can you (?:do|use|have))$|^(?:list|tell me|show me)(?: me)? your voices$|^(?:change|switch) your voice$")
CHANGE = re.compile(
    r"^(?:(?:change|switch|set) (?:your |the )?voice (?:to|into) |use (?:the |your )?|(?:talk|speak|sound) (?:like|with|in) (?:an? |the )?|switch to (?:the )?)(?P<name>.+?)(?P<voice> voice)?$"
)
HOSTS = ("host", "show host", "game show host", "tv host", "announcer", "game show")
BLIPS = ("blip", "blips", "tenna", "tv", "talking sounds", "sounds", "deltarune character", "deltarune", "default")


def requested_voice(command: str) -> str | None:
    """The name in KINDS that the user wants, "" for a voice nobody has, or None if this is about something else."""
    if not (found := CHANGE.match(command)):
        return None
    name = re.sub(r"^(?:the|an?|your) ", "", found["name"])
    if name in HOSTS:
        name = "host"
    elif name in BLIPS:
        name = "blips"
    elif re.fullmatch(r"(?:u|a|o)ltr[aeo][nm]?|deep|deep robot|robot", name):
        name = "ultron"
    elif name in ("normal", "usual", "old", "original", "jarvis", "butler", "british"):
        name = USUAL
    if name in KINDS:
        return name
    # "Switch to Kate" is about an app, so only a sentence with "voice" in it can be about a voice he doesn't have.
    return "" if found["voice"] or " voice " in f" {command} " else None


def list_voices() -> str:
    return "I have these voices: " + ", ".join(f"{name}, {kind.about}" for name, kind in KINDS.items()) + ". Say: change your voice to ryan."


class Voice:
    def __init__(self, volume: float, robot: float | None = None, name: str = USUAL) -> None:
        from piper import PiperVoice, SynthesisConfig
        from piper.download_voices import download_voice

        VOICES.mkdir(parents=True, exist_ok=True)
        def ready(kind: Kind) -> bool:
            return not kind.model or (VOICES / f"{kind.model}.onnx.json").exists() and (VOICES / f"{kind.model}.onnx").exists()

        kind = KINDS.get(name, KINDS[USUAL])
        self.problem = ""
        if not ready(kind):
            try:
                download_voice(kind.model, VOICES)
            except Exception as error:
                if not ready(KINDS[USUAL]):
                    raise
                kind = KINDS[USUAL]  # being without internet must not leave him silent, or keep him from starting
                self.problem = f"I couldn't download that voice, so I'm using {USUAL}. {error}"
        self.kind = kind
        self.player: subprocess.Popen | None = None
        self.starting = threading.Lock()  # two sentences must never start at the same moment
        self.saying = ""
        self.volume = volume
        if not kind.model:
            return
        robot = kind.robotic if robot is None else robot
        self.piper = PiperVoice.load(VOICES / f"{kind.model}.onnx")
        self.settings = SynthesisConfig(
            volume=volume,
            # Less variation in tone and rhythm sounds calmer and more like a computer.
            length_scale=kind.pitch / kind.speed,  # it is played faster for the pitch, so it has to be slower first
            noise_scale=(0.667 - 0.4 * robot) * kind.lively,
            noise_w_scale=(0.8 - 0.6 * robot) * kind.lively,
        )
        self.robot = robot

    def sound(self, text: str) -> tuple[bytes, int]:
        """The spoken text as 16-bit mono audio, and its sample rate."""
        if not self.kind.model:
            return blips(text, self.volume)
        chunks = list(self.piper.synthesize(text, self.settings))
        if not chunks:
            return b"", 22_050
        rate = chunks[0].sample_rate
        clean = np.concatenate([c.audio_int16_array for c in chunks]) / 32768
        if self.kind.old_tv:
            clean = old_tv(clean, rate)
        if self.kind.doubled:
            clean = doubled(clean, rate)
        return (robotic(clean, rate, self.robot) * 32767).astype(np.int16).tobytes(), round(rate * self.kind.pitch)

    def speak(self, text: str) -> None:
        self.play(*self.sound(text), text)

    def play(self, audio: bytes, rate: int, text: str, wanted: Callable[[], bool] = lambda: True) -> None:
        """Play it after what is playing now, unless it isn't wanted anymore by then."""
        if not audio:
            return
        with self.starting:
            self.wait()
            if not wanted():
                return
            self.saying = text
            if WINDOWS:
                from .windows.sound import Player

                self.player = Player(audio, rate)
                return
            command = ["pacat", "--playback", "--format=s16le", f"--rate={rate}", "--channels=1"]
            self.player = subprocess.Popen(command, stdin=subprocess.PIPE)
            threading.Thread(target=self._feed, args=(self.player, audio), daemon=True).start()

    @staticmethod
    def _feed(player: subprocess.Popen, audio: bytes) -> None:
        try:
            player.communicate(audio)
        except (OSError, ValueError):
            pass  # it was told to be quiet

    def talking(self) -> bool:
        return self.player is not None and self.player.poll() is None

    def hush(self) -> None:
        """Stop in the middle of a sentence."""
        if self.talking():
            self.player.terminate()

    def wait(self) -> None:
        if self.player is not None:
            self.player.wait()


class Speaker:
    """Decides what is said out loud. Speaking goes on in the background, so Jarvis can be interrupted."""

    def __init__(self, mode: str, volume: float, robot: float | None = None, name: str = USUAL, readable: Callable[[], bool] = lambda: True) -> None:
        """mode is "always", "sometimes" (only when there is something to tell you) or "never".

        readable tells whether the answers can be read on a screen that goes with the blips. If not, that voice uses words.
        """
        self.mode = mode
        self.voice = None if mode == "never" else Voice(volume, robot, name)
        self.volume, self.robot, self.readable = volume, robot, readable
        self.parts: list[str] = []  # sentences of an answer that is still being written
        self.said = ""  # all of that answer so far
        self.busy = False  # whether a sentence of it is being prepared or played
        self.answer = 0  # goes up when he is interrupted
        self.changing = threading.Lock()
        self.words: Voice | None = None  # for the blips voice, loaded the first time it needs words

    def blips_only(self) -> bool:
        """Whether he makes talking sounds in place of words right now."""
        return bool(self.voice and not self.voice.kind.model and self.readable())

    def more(self, text: str) -> None:
        """Say this after the parts before it, without waiting for any of it."""
        if not self.voice or not text or chat.quiet():
            return
        with self.changing:
            self.parts.append(text)
            words = "..." if self.blips_only() else text  # sounds can't be mistaken for the user's words
            self.said = f"{self.said} {words}" if self.busy else words
            if self.busy:
                return
            self.busy = True
        threading.Thread(target=self._say_parts, daemon=True).start()

    def _say_parts(self) -> None:
        while True:
            with self.changing:
                if not self.parts:
                    self.busy = False
                    return
                text, answer = self.parts.pop(0), self.answer
            try:
                voice = self.voice if self.voice.kind.model or self.blips_only() else self._in_words()
                self.voice.play(*voice.sound(text), text if voice.kind.model else "...", lambda: answer == self.answer)
                if not self.parts:
                    self.voice.wait()
            except Exception as error:  # the answer can still be read
                note_error("saying an answer", error)

    def _in_words(self) -> Voice:
        self.words = self.words or Voice(self.volume, self.robot)
        return self.words

    def __call__(self, text: str, important: bool) -> None:
        if self.voice and (important or self.mode == "always") and not chat.quiet():
            if self.voice.kind.model:
                self.voice.speak(text)
            elif self.readable():
                self.blip(text)
            else:
                self.words = self.words or Voice(self.volume, self.robot)
                self.voice.play(*self.words.sound(text), text)

    def aloud(self, text: str) -> None:
        """Say it in words, also in the theme that only makes talking sounds, because the user asked to hear it."""
        if chat.quiet():
            return
        if self.voice and self.voice.kind.model:
            self.voice.speak(text)
        else:
            self.words = self.words or Voice(self.volume, self.robot)
            if not self.voice:
                self.voice = self.words  # so it can be stopped
            self.voice.play(*self.words.sound(text), text)

    def blip(self, text: str) -> None:
        """Talking sounds in place of a voice, for answers that are only shown."""
        if self.voice and not self.voice.talking() and not chat.quiet():
            self.voice.play(*blips(text, self.volume), text="...")  # not words he could mistake for the user's

    def talking(self) -> bool:
        return bool(self.voice and (self.busy or self.voice.talking()))

    def saying(self) -> str:
        """The words being spoken right now."""
        if self.busy:
            return self.said
        return self.voice.saying if self.talking() else ""

    def hush(self) -> None:
        if self.voice:
            with self.changing:
                self.parts.clear()
                self.answer += 1
            self.voice.hush()

    def wait(self) -> None:
        while self.busy:
            time.sleep(0.05)
        if self.voice:
            self.voice.wait()
