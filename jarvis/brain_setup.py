"""`jarvis brain`: check this PC, pick a model that fits, and ask before downloading it."""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from .brain import SAVED, Brain, NoBrain, call, saved_model
from .pc import WINDOWS
from .process import QUIET
from .usage import brain_on_card

# Graphics memory needed in MB, model, download size. Small on purpose, to leave room for games:
# the 4B model takes about 4 GB while loaded. The 2B one made clear mistakes in testing.
MODELS = [
    (5_500, "qwen3.5:4b", "3.4 GB"),
    (0, "qwen3.5:2b", "2.7 GB"),
]
# Clearly smarter, and it takes about 8 GB while loaded. During games he uses the small one, which can run without the card.
BIG, BIG_SIZE, NEEDED_FOR_BIG = "qwen3.5:9b", "6.6 GB", 11_000
# Without a card that can hold it, the brain needs the PC's own memory and a few processor cores.
LEAST_MEMORY = 6_500  # a PC with 8 GB shows a bit less
LEAST_CORES = 4
SMALLEST_CARD = 3_500  # in MB; the memory of graphics built into a processor is the PC's own
TOO_WEAK = "This PC is too small for a brain. Jarvis still opens apps, types and controls things."


def graphics_memory() -> int:
    """Memory of the NVIDIA card in MB, or 0 if there isn't one."""
    try:
        found = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=15, **QUIET,
        ).stdout.split()
        return max(int(n) for n in found)
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0


def other_card_memory() -> int:
    """The same for cards from AMD and others, which Ollama can use too."""
    if WINDOWS:
        from .windows.brain import card_memory

        return card_memory()
    sizes = [0]
    for file in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total"):
        try:
            sizes.append(int(file.read_text()) // 1024**2)
        except (OSError, ValueError):
            pass
    return max(sizes)


def pc_memory() -> int:
    if WINDOWS:
        import psutil

        return psutil.virtual_memory().total // 1024**2
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 1024**2


def pick_model(memory: int) -> tuple[str, str]:
    return next((model, size) for needed, model, size in MODELS if memory >= needed)


def fits_this_pc(card: int, memory: int, cores: int) -> tuple[str, str] | None:
    """The brain for a PC with this much graphics memory, memory and cores. None if it would only slow the PC down."""
    if card < SMALLEST_CARD and (memory < LEAST_MEMORY or cores < LEAST_CORES):
        return None
    return pick_model(card)


def smarter(card: int) -> bool:
    """Whether this card has room for a better brain than the one in use."""
    return card >= NEEDED_FOR_BIG and saved_model() in {model for _, model, _ in MODELS}


def yes(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def running() -> bool:
    try:
        call("/api/version", timeout=3)
        return True
    except NoBrain:
        return False


def turn_off() -> str:
    SAVED.unlink(missing_ok=True)
    return "The brain is off. Jarvis still opens apps and types. Run jarvis brain to turn it back on."


def try_out(model: str) -> bool | None:
    """Ask the brain something. Returns whether it ran on the graphics card, or None if there is no way to tell."""
    started = time.monotonic()
    reply = Brain(model).ask("What is two plus two?", [], {}, lambda app, new: False, lambda text, enter: None, lambda place, query, play: None)
    print(f"Jarvis: {reply.text} ({time.monotonic() - started:.1f} seconds)")
    return brain_on_card()


def move_to_card(model: str) -> None:
    """Ollama only uses an NVIDIA card with its CUDA part, which is a package of its own."""
    print("The brain runs on your processor instead of your graphics card, which is slow and loud.")
    if WINDOWS:
        print("Ollama for Windows brings what it needs for NVIDIA cards, so the driver is probably too old. Update it in the NVIDIA app, restart your PC and try again.")
        return
    if subprocess.run(["pacman", "-Q", "ollama-cuda"], capture_output=True).returncode == 0:
        print("Ollama's part for NVIDIA cards is already installed, so I'll only restart Ollama.")
    else:
        print("It needs ollama-cuda, Ollama's part for NVIDIA cards. pacman shows the size and asks you first. The rest of your system stays as it is.")
        install = ["sudo", "pacman", "-S", "--needed", "ollama-cuda"]
        if subprocess.run(install).returncode:
            print("That wasn't installed. If you saw 404 errors, your list of packages is too old, and then it only works together with a system update.")
            if not yes("Update your whole system and install it?") or subprocess.run([*install[:2], "-Syu", *install[3:]]).returncode:
                print("OK, the brain stays on your processor.")
                return
    subprocess.run(["sudo", "systemctl", "restart", "ollama"])
    if not wait_for_ollama():
        print("Ollama didn't start again. This shows why: systemctl status ollama")
    elif try_out(model):
        print("Fixed: the brain is on your graphics card now.")
    else:
        print("It still isn't on your graphics card. If the graphics driver was just updated, restart your PC and try again.")
        print("Otherwise this shows why: journalctl -u ollama -n 50")


def wait_for_ollama() -> bool:
    for _ in range(20):
        if running():
            return True
        time.sleep(0.5)
    return False


def save(model: str, card: bool, **more: object) -> None:
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    SAVED.write_text(json.dumps({"model": model, "card": card} | more))


def pull(model: str) -> bool:
    """Download it. An interrupted download goes on where it stopped."""
    return subprocess.run([shutil.which("ollama") or "ollama", "pull", model]).returncode == 0


def set_up() -> str:
    memory = graphics_memory()
    other = 0 if memory else other_card_memory()
    print(f"Graphics card memory: {memory / 1024:.0f} GB" if memory else f"Graphics card memory: {other / 1024:.0f} GB, not from NVIDIA" if other >= SMALLEST_CARD else "I found no graphics card for the brain, so this will be slower.")
    if not (choice := fits_this_pc(memory or other, pc_memory(), os.cpu_count() or 1)):
        return TOO_WEAK

    if WINDOWS:
        from .windows.brain import get_ollama

        if problem := get_ollama(running, wait_for_ollama, yes):
            return problem
    elif not shutil.which("ollama"):
        package = "ollama-cuda" if memory else "ollama-rocm" if other >= SMALLEST_CARD else "ollama"
        print(f"Ollama isn't installed. pacman will show the size of {package} and ask you first.")
        subprocess.run(["sudo", "pacman", "-S", "--needed", package], check=False)
        if not shutil.which("ollama"):
            return "Ollama wasn't installed. If you saw 404 errors, run: sudo pacman -Syu   Then try jarvis brain again."
    if not WINDOWS and not running():
        if not yes("Ollama needs to run in the background, now and after each restart. Turn it on?"):
            return "OK, nothing was changed."
        subprocess.run(["sudo", "systemctl", "enable", "--now", "ollama"], check=True)
        if not wait_for_ollama():
            return "Ollama didn't start. This shows why: systemctl status ollama"

    model, size = choice
    have = {m["name"] for m in call("/api/tags").get("models", [])}
    big = max(memory, other) >= NEEDED_FOR_BIG
    if big and BIG not in have:
        print(f"Your card has room for a smarter brain, {BIG}. It's a free download of about {BIG_SIZE}. In games he goes on with {model}, so they keep their graphics card.")
        big = yes("Download the smarter one?") and pull(BIG)
    if model not in have:
        if not yes(f"The best fit for this PC is {model}, a free download of about {size}. Download it?"):
            return "OK, nothing was downloaded."
        if not pull(model):
            return "The download stopped. Run jarvis brain again, and it goes on where it was."
    small, model = model, BIG if big else model

    print("Trying it out. The first answer takes longer while the model loads.")
    if memory and try_out(model) is False:
        move_to_card(model)
    elif not memory:
        try_out(model)
    save(model, max(memory, other) >= SMALLEST_CARD, **({"small": small} if big else {}))
    return "The brain is on. Restart Jarvis to use it."
