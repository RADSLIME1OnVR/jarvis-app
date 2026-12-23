"""The one button that gets everything: his speech models, Ollama and a brain that fits this PC.

The window runs this as a program of its own and reads the lines it prints: how far a step is, a tab, and what it does."""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

from ..brain import URL, NoBrain, call, processor_threads
from ..brain_setup import MODELS, SMALLEST_CARD, TOO_WEAK, fits_this_pc, graphics_memory, other_card_memory, pc_memory, running, save
from ..pc import DATA_HOME
from . import brain

DONE = DATA_HOME / "jarvis" / "set-up"  # there once he is set up, or when the user doesn't want to
SPEECH_SIZE = 690_000_000
SPEECH_SPACE = 1_500_000_000
SLOW = 12  # words or parts of words in a second; a graphics card is several times as fast
SPACE = 6_000_000_000  # for the speech models, a brain and some room to spare
OLLAMA_SPACE = 6_000_000_000
STAY_AWAKE = 0x80000001

Tell = Callable[[str, float], None]


def size(count: float) -> str:
    return f"{count / 1e9:.1f} GB" if count >= 1e9 else f"{count / 1e6:.0f} MB"


def get_speech(tell: Tell) -> None:
    """Load everything he listens and speaks with once, which downloads what is missing."""
    os.environ["HF_HUB_DISABLE_XET"] = "1"  # the plain download goes on where it stopped, and its file shows how far it is
    os.environ["TQDM_DISABLE"] = "1"  # the libraries' own progress would end up between our lines
    from huggingface_hub.constants import HF_HUB_CACHE

    from ..listen import MODELS, Ears, Transcriber
    from ..voice import VOICES, Voice

    problems: list[Exception] = []

    def load() -> None:
        try:
            Ears()
            Voice(0.5)
            Transcriber([])
        except Exception as error:
            problems.append(error)

    def there() -> int:
        return sum(_size_of(f) for folder in {MODELS, VOICES, Path(HF_HUB_CACHE)} for f in folder.rglob("*"))

    before = there()
    work = threading.Thread(target=load, daemon=True)
    work.start()
    while work.is_alive():
        got = there() - before
        tell(f"Getting his speech models ({size(got)} of about {size(SPEECH_SIZE)})" if got else "Getting his speech models", min(got / SPEECH_SIZE, 0.99))
        work.join(0.5)
    if problems:
        raise RuntimeError(f"His speech models didn't work. {problems[0]}")


def _size_of(file: Path) -> int:
    try:
        return file.stat().st_size if file.is_file() and not file.is_symlink() else 0
    except OSError:  # it was renamed in the meantime
        return 0


def get_model(model: str, tell: Tell) -> bool:
    """Returns whether it had to be downloaded."""
    if model in {m["name"] for m in call("/api/tags").get("models", [])}:
        return False
    request = urllib.request.Request(f"{URL}/api/pull", json.dumps({"model": model}).encode(), {"Content-Type": "application/json"})
    parts: dict[str, tuple[int, int]] = {}
    with urllib.request.urlopen(request, timeout=120) as answer:
        for line in answer:
            news = json.loads(line)
            if problem := news.get("error"):
                raise RuntimeError(f"Ollama couldn't download the brain: {problem}")
            if "total" in news:
                parts[news["digest"]] = news.get("completed", 0), news["total"]
                got, total = map(sum, zip(*parts.values(), strict=True))
                tell(f"Getting his brain ({size(got)} of {size(total)})", min(got / total, 0.99))
            elif news.get("status") == "success":
                return True
    raise RuntimeError("The download of the brain stopped early.")


def set_up(tell: Tell) -> None:
    card, memory, cores = graphics_memory() or other_card_memory(), pc_memory(), os.cpu_count() or 1
    choice = fits_this_pc(card, memory, cores)
    found = f"{card / 1024:.0f} GB graphics card" if card >= SMALLEST_CARD else "no big graphics card"
    print(f"pc\tThis PC: {found}, {memory / 1024:.0f} GB of memory, {cores} processor threads. {f'The brain that fits is {choice[0]}.' if choice else TOO_WEAK}", flush=True)
    space = SPEECH_SPACE if not choice else SPACE + (0 if brain.find() else OLLAMA_SPACE)
    if (free := shutil.disk_usage(Path.home()).free) < space:
        raise RuntimeError(f"This PC has {size(free)} of free space, and he needs about {size(space)} to set up.")
    tell("Getting his speech models", 0)
    get_speech(tell)
    if choice:
        get_brain(choice[0], card >= SMALLEST_CARD, tell)
    DONE.parent.mkdir(parents=True, exist_ok=True)
    DONE.touch()


def get_brain(model: str, card: bool, tell: Tell) -> None:
    tell("Getting Ollama, which runs his brain", 0)
    if not brain.find():
        brain.install(lambda got, total: tell(f"Getting Ollama, which runs his brain ({size(got)} of {size(total)})", got / total), lambda: tell("Installing Ollama", 0.99))
    if not running():
        brain.start()
        wait_for_ollama()
    tell("Getting his brain", 0)
    downloaded = get_model(model, tell)
    tell("Almost done: trying out his brain", 0.99)
    smallest = MODELS[-1][1]
    speeds = {model: round(speed(model), 1)}
    if speeds[model] < SLOW and model != smallest:  # an old card that Ollama can't use, or one with too little memory left
        card = False
        tell("That brain is too slow on this PC. Getting a smaller one", 0)
        get_model(smallest, tell)
        speeds[smallest] = round(speed(smallest), 1)
        if downloaded:
            call("/api/delete", {"model": model}, method="DELETE")
        model = smallest
    save(model, card, speeds=speeds)  # the speeds are there to find out why a PC is slow


def speed(model: str) -> float:
    """Words, or parts of words, that it writes in a second."""
    answer = call("/api/generate", {"model": model, "prompt": "Count from one to twenty.", "stream": False, "think": False, "options": {"num_predict": 30, "num_thread": processor_threads()}}, timeout=600)
    return answer.get("eval_count", 0) / max(answer.get("eval_duration", 0) / 1e9, 0.001)


def wait_for_ollama(seconds: float = 60) -> None:
    ends = time.monotonic() + seconds
    while not running():
        if time.monotonic() > ends:
            raise RuntimeError("Ollama didn't start. Restart the PC, then try again.")
        time.sleep(0.5)


def run() -> None:
    import ctypes

    ctypes.windll.kernel32.SetThreadExecutionState(STAY_AWAKE)  # until this program ends
    last = ("", -1.0)

    def tell(text: str, part: float) -> None:
        nonlocal last
        if (news := (text, round(part, 3))) != last:
            last = news
            print(f"{part:.3f}\t{text}", flush=True)

    try:
        set_up(tell)
    except subprocess.SubprocessError as error:
        sys.exit(f"A part of the setup failed: {error}")
    except (NoBrain, RuntimeError, OSError, ValueError) as error:
        sys.exit(str(error))
