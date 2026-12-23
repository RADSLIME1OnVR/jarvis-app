"""The microphone and the speakers."""

import queue
import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np
import sounddevice as sd

LONGEST = 10  # seconds read from a sound file


def record(rate: int, frame: int, wanted: Callable[[], bool], use: Callable[[np.ndarray], None]) -> None:
    """Pass on frames from the usual microphone while they are wanted. Returns early if the microphone is lost."""
    frames: queue.SimpleQueue[np.ndarray] = queue.SimpleQueue()
    try:
        # Only a fresh start notices a microphone that was plugged in, or chosen in Windows, in the meantime.
        if not _playing:
            sd._terminate()
            sd._initialize()
        with sd.InputStream(samplerate=rate, blocksize=frame, channels=1, dtype="int16", callback=lambda data, *_: frames.put(data[:, 0].copy())):
            while wanted():
                use(frames.get(timeout=2))
    except (sd.PortAudioError, queue.Empty):
        pass


_playing: set["Player"] = set()


class Player:
    """Plays 16-bit mono audio in the background. It has the same handles as a program that was started for it."""

    def __init__(self, audio: bytes, rate: int) -> None:
        self.audio, self.place = np.frombuffer(audio, dtype=np.int16), 0
        self.ended = threading.Event()
        _playing.add(self)
        try:
            self.stream = sd.OutputStream(samplerate=rate, channels=1, dtype="int16", callback=self._more, finished_callback=self._end)
            self.stream.start()
        except sd.PortAudioError as error:
            print(f"I can't reach the speakers: {error}", flush=True)
            self._end()

    def _more(self, out: np.ndarray, count: int, *_: object) -> None:
        piece = self.audio[self.place : self.place + count]
        out[: len(piece), 0], out[len(piece) :] = piece, 0
        self.place += count
        if self.place >= len(self.audio):
            raise sd.CallbackStop

    def _end(self) -> None:
        _playing.discard(self)
        self.ended.set()

    def poll(self) -> int | None:
        return 0 if self.ended.is_set() else None

    def terminate(self) -> None:
        self.place = len(self.audio)

    def wait(self) -> None:
        self.ended.wait(len(self.audio) / 8000 + 5)
        if stream := getattr(self, "stream", None):
            stream.close()


def resample(data: np.ndarray, own: int, rate: int) -> np.ndarray:
    if own > rate:  # high tones that don't fit would come back as hiss
        width = 2 * round(4 * own / rate) + 1
        taps = np.sinc((np.arange(width) - width // 2) * rate / own) * np.hanning(width)
        data = np.convolve(data, taps / taps.sum(), "same")
    spots = np.arange(int(len(data) * rate / own)) * own / rate
    return np.interp(spots, np.arange(len(data)), data)


def read_sound(file: Path, rate: int) -> bytes:
    """A sound file as 16-bit mono audio at this rate."""
    import soundfile

    try:
        with soundfile.SoundFile(file) as sound:
            data, own = sound.read(sound.samplerate * LONGEST, dtype="float32", always_2d=True).mean(axis=1), sound.samplerate
    except soundfile.LibsndfileError as error:
        raise RuntimeError(str(error)) from error
    return (np.clip(resample(data, own, rate), -1, 1) * 32767).astype(np.int16).tobytes()
