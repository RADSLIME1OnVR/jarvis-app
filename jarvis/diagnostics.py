"""Look at every part of Jarvis and say which ones work: "Jarvis, run diagnostics", or `jarvis check`.

This only looks. It changes nothing, and it doesn't look at the rest of the PC.
"""

import re
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

from .commands import Reply, strip_wake_word
from .pc import WINDOWS

ASKED = re.compile(
    r"^(?:please )?(?:(?:run|do|start|perform) (?:(?:a|some|the|your|full|quick|system|self) )*(?:diagnostics?|self[- ]?(?:check|test)|system check|check ?up)(?: (?:on )?yourself)?"
    r"|check (?:yourself|all your (?:parts|systems))|(?:are you|is everything|are all(?: your)? systems) (?:working|operational)(?: (?:properly|correctly|right))?"
    r"|(?:what is|what's|whats) (?:wrong|the matter) with you)(?: please)?$"
)
OK, WARNING, BROKEN = "ok", "warning", "broken"
PHRASE = "Open the calculator and turn the volume down."
LISTEN_FOR = 1.0
# What each program is for, and its package on Arch and CachyOS.
TOOLS = {
    "parec": ("hearing you", "libpulse"),
    "pacat": ("talking", "libpulse"),
    "notify-send": ("the small pop-up answers", "libnotify"),
    "spectacle": ("looking at your screen and screenshots", "spectacle"),
    "gio": ("opening apps", "glib2"),
    "ffmpeg": ("your own talking sounds", "ffmpeg"),
    "gpu-screen-recorder": ("recording the screen", "gpu-screen-recorder"),
}


@dataclass(frozen=True)
class Check:
    part: str
    state: str
    text: str


def is_about(command: str) -> bool:
    return bool(ASKED.match(command))


def microphone() -> Check:
    """One second of sound, which isn't kept."""
    try:
        heard = _record()
    except (OSError, RuntimeError) as error:
        return Check("Microphone", BROKEN, f"I can't use it. {error}")
    if not len(heard):
        return Check("Microphone", BROKEN, "It gives me no sound at all. Is one connected and chosen in your sound settings?")
    if np.abs(heard).max() == 0:
        return Check("Microphone", BROKEN, "It is completely silent, so it's probably muted.")
    return Check("Microphone", OK, "It works.")


def _record() -> np.ndarray:
    from .listen import FRAME, RATE

    if WINDOWS:
        from .windows.sound import record

        frames: list[np.ndarray] = []
        end = time.monotonic() + LISTEN_FOR + 0.5
        threading.Thread(target=record, args=(RATE, FRAME, lambda: time.monotonic() < end, frames.append), daemon=True).start()
        time.sleep(LISTEN_FOR + 0.7)
        return np.concatenate(frames) if frames else np.zeros(0, np.int16)
    command = ["parec", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=80"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as recorder:
        stop = threading.Timer(LISTEN_FOR + 2, recorder.terminate)
        stop.start()
        sound = recorder.stdout.read(2 * round(RATE * LISTEN_FOR))
        stop.cancel()
        recorder.terminate()
    return np.frombuffer(sound[: len(sound) // 2 * 2], dtype=np.int16)


def voice(settings: dict) -> tuple[Check, np.ndarray | None]:
    """Let him say something without playing it. The sound is used to test his hearing."""
    from .listen import RATE
    from .voice import KINDS, USUAL, Voice

    try:
        name = settings.get("name", USUAL)
        talker = Voice(1.0, 0.0, name if name in KINDS else USUAL)
        spoken = talker if talker.kind.model else Voice(1.0, 0.0, USUAL)  # blips have no words in them
        sound, rate = spoken.sound(PHRASE)
    except Exception as error:  # whatever is wrong with it belongs in the report
        return Check("Voice", BROKEN, f"It doesn't work. {error}"), None
    if not sound:
        return Check("Voice", BROKEN, "It makes no sound."), None
    wave = np.frombuffer(sound, np.int16)
    places = np.arange(0, len(wave) - 1, rate / RATE)
    heard = np.interp(places, np.arange(len(wave)), wave).astype(np.int16)
    if talker.problem:
        return Check("Voice", WARNING, talker.problem), heard
    return Check("Voice", OK, "It works."), heard


def hearing(sound: np.ndarray | None) -> Check:
    """Let him write down what his own voice just said."""
    from .listen import Transcriber

    if sound is None:
        return Check("Speech recognition", WARNING, "I couldn't test it without a voice.")
    try:
        text = Transcriber([]).text(sound)
    except Exception as error:
        return Check("Speech recognition", BROKEN, f"It doesn't work. {error}")
    if re.search(r"calculator|volume", text, re.IGNORECASE):
        return Check("Speech recognition", OK, "It works.")
    return Check("Speech recognition", BROKEN, f'I said "{PHRASE}" to myself and understood "{text}".')


def wake_word() -> Check:
    try:
        from .listen import Ears

        Ears()._score(np.zeros(1280, dtype=np.int16))
    except Exception as error:
        return Check("Wake word", BROKEN, f"I can't listen for my name. {error}")
    return Check("Wake word", OK, "It works.")


def ollama(brain: object) -> list[Check]:
    from .brain import NoBrain, call, check_up, saved_model

    model = saved_model()
    try:
        version = call("/api/version", timeout=4).get("version", "")
        names = [m.get("name", "") for m in call("/api/tags", timeout=4).get("models", [])]
    except NoBrain:
        state = BROKEN if model else WARNING
        return [Check("Ollama", state, "It isn't running or isn't installed. Simple commands work without it." + (" The Brain page can fix it." if model else ""))]
    checks = [Check("Ollama", OK, f"It works (version {version}).")]
    if not model or brain is None:
        return [*checks, Check("Brain", WARNING, "None is set up. The Brain page does that.")]
    if model not in names and f"{model}:latest" not in names:
        return [*checks, Check("Brain", BROKEN, f"The model {model} isn't downloaded. The Brain page gets it again.")]
    answer = check_up(brain)
    if not answer.startswith("My brain is working"):
        return [*checks, Check("Brain", BROKEN, answer)]
    where = answer.removeprefix("My brain is working, ")
    slow = "instead of your graphics card" in answer
    return [*checks, Check("Brain", WARNING if slow else OK, where[:1].upper() + where[1:])]


def graphics_card() -> Check:
    from .brain_setup import graphics_memory, other_card_memory

    if memory := graphics_memory():
        return Check("Graphics card", OK, f"I can use it. It has {memory / 1024:.0f} GB of memory.")
    if memory := other_card_memory():
        return Check("Graphics card", OK, f"I found one with {memory / 1024:.0f} GB of memory.")
    return Check("Graphics card", WARNING, "I found none that can run my brain, so the processor does it.")


def permissions() -> list[Check]:
    """Whether the desktop lets him type and see the windows."""
    from .focus import ask_kwin
    from .typing import CannotType, Keyboard

    checks = []
    try:
        with Keyboard():
            checks.append(Check("Typing", OK, "I'm allowed to type."))
    except (CannotType, OSError) as error:
        checks.append(Check("Typing", BROKEN, str(error)))
    if not WINDOWS:
        seen = ask_kwin('"yes"') == "yes"
        checks.append(Check("Window control", OK if seen else BROKEN, "I can see and move them." if seen else "KDE doesn't let me see them. Is this KDE Plasma?"))
    return checks


def tools() -> Check:
    if WINDOWS:
        return Check("Programs", OK, "Everything I need is built in.")
    if not (missing := [t for t in TOOLS if not shutil.which(t)]):
        return Check("Programs", OK, "All the programs I use are installed.")
    needed = any(t in ("parec", "pacat", "gio") for t in missing)
    what = ", ".join(f"{t} (for {TOOLS[t][0]})" for t in missing)
    packages = " ".join(dict.fromkeys(TOOLS[t][1] for t in missing))
    return Check("Programs", BROKEN if needed else WARNING, f"Missing: {what}. To install: sudo pacman -S {packages}")


def internet() -> Check:
    try:
        socket.create_connection(("github.com", 443), timeout=4).close()
    except OSError:
        return Check("Internet", WARNING, "I can't reach it. Updates, weather and searches need it.")
    return Check("Internet", OK, "It works.")


def config() -> Check:
    from .apps import CONFIG, read_config

    problems = read_config(CONFIG)[1]
    return Check("Settings", WARNING if problems else OK, " ".join(problems) if problems else "They are fine.")


def look(brain: object, settings: dict, understood: bool = False) -> list[Check]:
    """Check everything. If he was just asked out loud, his ears clearly work, so those models aren't loaded a second time."""
    parts: list[Callable[[], object]] = [
        microphone, lambda: ollama(brain), graphics_card, permissions, tools, internet, config,
    ]  # fmt: skip
    if understood:
        said = Check("Speech recognition", OK, "It works, I just understood you.")
        parts[1:1] = [lambda: Check("Wake word", OK, "It works, you just used it."), lambda: said, lambda: voice(settings)[0]]
    else:
        parts[1:1] = [wake_word, lambda: _ears_and_voice(settings)]
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(_safely, parts))
    return [check for group in found for check in (group if isinstance(group, list) else [group])]


def _ears_and_voice(settings: dict) -> list[Check]:
    spoken, sound = voice(settings)
    return [hearing(sound), spoken]


def _safely(part: Callable[[], object]) -> object:
    try:
        return part()
    except Exception as error:  # one strange PC must not stop the other checks
        return Check(getattr(part, "__name__", "").replace("_", " ").strip("<>").capitalize() or "Something", BROKEN, f"The check itself failed. {error}")


def written(checks: list[Check]) -> str:
    marks = {OK: "[ok]", WARNING: "[!!]", BROKEN: "[NO]"}
    wide = max(len(c.part) for c in checks)
    return "\n".join(f"{marks[c.state]} {c.part:<{wide}}  {c.text}" for c in checks)


def lines(checks: list[Check]) -> str:
    """For the window: state, part and text with tabs between them."""
    return "\n".join("\t".join(" ".join(word.split()) for word in (c.state, c.part, c.text)) for c in checks)


def spoken(checks: list[Check]) -> str:
    broken, warnings = [c for c in checks if c.state == BROKEN], [c for c in checks if c.state == WARNING]
    if not broken and not warnings:
        return f"All {len(checks)} checks are fine. Everything works."
    start = "Everything important works." if not broken else f"{len(broken)} of {len(checks)} checks failed."
    return " ".join([start, *(f"{c.part}: {c.text}" for c in [*broken, *warnings])])


def handle_diagnostics(text: str, brain: object) -> Reply | None:
    if not is_about(strip_wake_word(text)):
        return None
    from .themes import load_config

    checks = look(brain, load_config().get("voice", {}), understood=True)
    print(written(checks), flush=True)
    return Reply(spoken(checks), chat=True)
