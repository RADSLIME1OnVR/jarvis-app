"""How busy the PC is right now, so the brain can hold back. It only looks when the brain is about to load."""

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .pc import WINDOWS
from .process import QUIET

BUSY = 70  # percent of the processor
CARD_BUSY = 80  # percent of the graphics card
LOOK_FOR = 0.25  # seconds


@dataclass(frozen=True)
class Load:
    processor: bool = False
    card: bool = False


def _ticks() -> tuple[int, int]:
    """Processor time so far: all of it, and the part when it did nothing."""
    numbers = [int(n) for n in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
    return sum(numbers), numbers[3] + numbers[4]


def processor() -> float:
    if WINDOWS:
        import psutil

        return psutil.cpu_percent(LOOK_FOR)
    before, idle = _ticks()
    time.sleep(LOOK_FOR)
    after, idle_after = _ticks()
    return 100 * (1 - (idle_after - idle) / max(1, after - before))


def card() -> float:
    """How busy the NVIDIA card is, or 0 if nobody can tell."""
    try:
        answer = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=5, **QUIET,
        ).stdout.split()  # fmt: skip
        return max(float(n) for n in answer)
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0


def free_memory() -> int:
    """How many megabytes of the NVIDIA card's memory are free, or 0 if nobody can tell."""
    try:
        answer = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=5, **QUIET,
        ).stdout.split()  # fmt: skip
        return max(int(n) for n in answer)
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0


def now() -> Load:
    try:
        first, busy, second = card(), processor(), 0.0
        if first >= CARD_BUSY:  # opening a window also takes a moment of it
            second = card()
        return Load(busy >= BUSY, min(first, second) >= CARD_BUSY)
    except (OSError, ValueError, IndexError):
        return Load()
