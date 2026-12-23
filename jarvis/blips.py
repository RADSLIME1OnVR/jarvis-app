"""The little sounds a game character makes while its text appears.

These are made here. The user can use their own instead, by putting short sound files in a folder.
"""

import shutil
import subprocess
from pathlib import Path

import numpy as np

from .apps import CONFIG
from .pc import WINDOWS

RATE = 22_050
EACH_LETTER = 0.03  # seconds; the panel shows letters at the same pace
EVERY = 3  # letters for each sound
EVERY_OWN = 4  # recordings of real talking sounds are a little slower
ALONE = 0.3  # seconds; a longer recording holds several sounds
APART = 0.085  # seconds between two sounds in a recording, at least
LONGEST = 120  # letters; nobody wants to hear beeping for half a minute
OWN = CONFIG.with_name("blips")
SOUNDS = (".wav", ".ogg", ".mp3", ".flac", ".opus")


def _made() -> list[np.ndarray]:
    """A cheerful, nasal "wah" at a few pitches, like a TV set trying to talk."""
    sounds = []
    for pitch in (196, 220, 247, 294, 330):
        time = np.arange(int(RATE * 0.085)) / RATE
        glide = pitch * (1 + 0.22 * np.exp(-time * 45))
        turn = 2 * np.pi * np.cumsum(glide) / RATE
        opening = 700 + 900 * np.sin(np.pi * time / time[-1])  # the mouth opens and closes
        voice = sum(np.sin(n * turn) * np.exp(-(((n * pitch - opening) / 420) ** 2)) + 0.25 * np.sin(n * turn) / n for n in range(1, 13))
        fade = np.minimum(1, time / 0.004) * np.minimum(1, (time[-1] - time) / 0.03)
        sounds.append(voice / np.abs(voice).max() * fade)
    return sounds


def _own() -> list[np.ndarray]:
    """The user's sounds. ffmpeg reads any kind of file."""
    sounds = []
    for file in sorted(OWN.glob("*")) if OWN.is_dir() else []:
        if file.suffix.lower() not in SOUNDS:
            continue
        try:
            if WINDOWS:
                from .windows.sound import read_sound

                raw = read_sound(file, RATE)
            else:
                raw = subprocess.run(
                    ["ffmpeg", "-loglevel", "error", "-i", str(file), "-t", "10", "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                    capture_output=True, check=True, timeout=10,
                ).stdout  # fmt: skip
        except (OSError, RuntimeError, subprocess.SubprocessError):
            print(f"I couldn't read the sound {file.name}.", flush=True)
            continue
        sound = np.frombuffer(raw, dtype=np.int16) / 32768
        if len(sound) and np.abs(sound).max() > 0:
            sounds += _split(sound / np.abs(sound).max())
    return sounds


def _split(sound: np.ndarray) -> list[np.ndarray]:
    """A recording of someone talking in blips, cut into its separate sounds at the quietest points between them."""
    if len(sound) < RATE * ALONE:
        return [sound]
    step = RATE // 200
    loud = np.sqrt((sound[: len(sound) // step * step].reshape(-1, step) ** 2).mean(axis=1))
    loud = np.convolve(loud, np.ones(5) / 5, "same")
    reach = round(APART * 200 / 2)
    tops = [i for i in range(len(loud)) if loud[i] > loud.max() * 0.15 and loud[i] == loud[max(0, i - reach) : i + reach + 1].max()]
    tops = [t for t, before in zip(tops, [-reach, *tops]) if t - before >= reach]
    lows = [a + int(loud[a:b].argmin()) for a, b in zip(tops, tops[1:])]
    pieces = []
    for start, end in zip([0, *lows], [*lows, len(loud)]):
        heard = np.flatnonzero(loud[start:end] > loud.max() * 0.05)  # without the silence around it
        if len(heard):
            piece = sound[(start + heard[0]) * step : (start + heard[-1] + 1) * step].copy()
            piece = piece[: int(RATE * ALONE)]
            soft = min(len(piece) // 4, RATE // 250)  # no clicks where it was cut
            piece[:soft] *= np.linspace(0, 1, soft)
            piece[-soft:] *= np.linspace(1, 0, soft)
            pieces.append(piece)
    return pieces


def install(source: Path) -> str:
    """Use this recording from now on, in place of the sounds that are there."""
    source = source.expanduser()
    if not source.is_file() or source.suffix.lower() not in SOUNDS:
        raise RuntimeError(f"{source} isn't a sound file. I can use {', '.join(s[1:] for s in SOUNDS)}.")
    if not WINDOWS and not shutil.which("ffmpeg"):
        raise RuntimeError("I need ffmpeg to read sound files. Run: sudo pacman -S ffmpeg")
    data = source.read_bytes()
    remove()
    OWN.mkdir(parents=True, exist_ok=True)
    (OWN / source.name).write_bytes(data)
    if not (sounds := _own()):
        remove()
        raise RuntimeError(f"I couldn't find any sound in {source.name}.")
    return f"I'll talk with that now. I found {len(sounds)} separate sound{'s' * (len(sounds) != 1)} in it."


def remove() -> str:
    """Go back to the sounds made here."""
    for file in OWN.glob("*") if OWN.is_dir() else []:
        if file.suffix.lower() in SOUNDS:
            file.unlink()
    return "I'm back to my own sounds."


_kept: tuple[object, list[np.ndarray], bool] | None = None


def _sounds() -> tuple[list[np.ndarray], bool]:
    """The sounds, and whether they are the user's own. Read again only when something in the folder changed."""
    global _kept
    state = tuple((f.name, f.stat().st_mtime_ns) for f in sorted(OWN.glob("*"))) if OWN.is_dir() else ()
    if _kept is None or _kept[0] != state:
        own = _own()
        _kept = state, own or _made(), bool(own)
    return _kept[1:]


def blips(text: str, volume: float) -> tuple[bytes, int]:
    """The sounds for this text as 16-bit mono audio, and their sample rate."""
    text = text[:LONGEST]
    (sounds, own), luck = _sounds(), np.random.default_rng()
    every = EVERY_OWN if own else EVERY
    track = np.zeros(int(RATE * EACH_LETTER * (len(text) + 1)) + max(map(len, sounds)))
    last = int(luck.integers(len(sounds)))
    for place in range(0, len(text), every):
        if not text[place : place + every].strip(" .,!?*"):
            continue  # a short silence between sentences
        if own:  # in the order they were recorded, which sounds the most like the original
            last = (last + 1) % len(sounds)
        else:
            last = int(luck.choice([i for i in range(len(sounds)) if i != last]))
        start = int(RATE * EACH_LETTER * place)
        track[start : start + len(sounds[last])] += sounds[last]
    return (np.clip(track, -1, 1) * volume * 0.6 * 32767).astype(np.int16).tobytes(), RATE
