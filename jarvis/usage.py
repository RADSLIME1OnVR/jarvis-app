"""`jarvis usage`: what Jarvis, his brain and everything else are using right now."""

import os
import subprocess
import time
from pathlib import Path

from .brain import NoBrain, call
from .mute import RUNNING
from .pc import WINDOWS
from .process import QUIET

SECONDS = 10


def cpu_times() -> dict[int, tuple[str, float]]:
    """Name and processor seconds used so far, for each process."""
    found = {}
    for process in Path("/proc").iterdir():
        if process.name.isdigit():
            try:
                before, _, after = (process / "stat").read_text().rpartition(")")
            except OSError:
                continue  # it just closed
            fields = after.split()
            found[int(process.name)] = (before.partition("(")[2], (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"))
    return found


def busiest(before: dict, after: dict, seconds: float, cores: int) -> dict[str, float]:
    """Share of the whole processor by program name, in percent, highest first."""
    used: dict[str, float] = {}
    for pid, (name, total) in after.items():
        # A process that started in between counts from zero.
        used[name] = used.get(name, 0) + total - before.get(pid, (name, 0.0))[1]
    return {n: 100 * s / seconds / cores for n, s in sorted(used.items(), key=lambda item: -item[1])}


def memory_mb(pid: int) -> int:
    try:
        lines = Path(f"/proc/{pid}/status").read_text().splitlines()
        return next(int(line.split()[1]) // 1024 for line in lines if line.startswith("VmRSS"))
    except (OSError, StopIteration):
        return 0


if WINDOWS:
    from .windows.process import cpu_times, memory_mb  # noqa: F811


def graphics_card() -> str:
    try:
        numbers = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,power.draw,temperature.gpu", "--format=csv,noheader"],
            capture_output=True, text=True, check=True, timeout=15, **QUIET,
        ).stdout.splitlines()[0].split(", ")
        return "Graphics card: {} busy, {} used, {}, {} degrees C".format(*numbers)
    except (OSError, subprocess.SubprocessError, IndexError):
        return "Graphics card: I couldn't read it."


def brain_on_card() -> bool | None:
    """Whether the loaded brain is on the graphics card. None if there is no way to tell.

    Ollama's own answer (`ollama ps`) can't be trusted: it reported 73% GPU on a PC without a graphics card.
    The NVIDIA driver knows which programs really use the card.
    """
    try:
        lines = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=15, **QUIET,
        ).stdout.splitlines()
    except FileNotFoundError:
        from .brain_setup import SMALLEST_CARD, other_card_memory

        # A card from AMD or Intel can run the brain too, but its driver has no such list.
        return None if other_card_memory() >= SMALLEST_CARD else False
    except (OSError, subprocess.SubprocessError):
        return None
    programs = cpu_times()
    for line in lines:
        pid, _, memory = line.partition(", ")
        name = programs.get(int(pid) if pid.isdigit() else 0, ("", 0))[0]
        # A little memory only means Ollama looked at the card. The brain itself takes gigabytes.
        if "llama" in name and (not memory.isdigit() or int(memory) >= 1000):
            return True
    return False


WHERE = {
    True: "on your graphics card",
    False: "on your processor instead of your graphics card, which is slow and makes fans loud",
    None: "but I can't tell if it uses your graphics card",
}


def brain() -> str:
    try:
        loaded = call("/api/ps", timeout=3).get("models", [])
    except NoBrain:
        return "Brain: Ollama isn't running."
    if not loaded:
        return "Brain: not loaded, so it uses nothing. Ask Jarvis a question first to see where it runs."
    return f"Brain: loaded, {WHERE[brain_on_card()]}"


def report() -> str:
    print(f"Measuring for {SECONDS} seconds...", flush=True)
    try:
        jarvis = int(RUNNING.read_text())
    except (OSError, ValueError):
        jarvis = 0
    before, started = cpu_times(), time.monotonic()
    time.sleep(SECONDS)
    after, seconds, cores = cpu_times(), time.monotonic() - started, os.cpu_count() or 1
    if jarvis in before and jarvis in after:
        share = 100 * (after[jarvis][1] - before[jarvis][1]) / seconds / cores
        mine = f"Jarvis: {share:.1f}% of the processor, {memory_mb(jarvis)} MB of memory"
    else:
        mine = "Jarvis: not running"
    top = [f"  {share:5.1f}%  {name}" for name, share in list(busiest(before, after, seconds, cores).items())[:6] if share >= 0.1]
    return "\n".join([mine, brain(), graphics_card(), "Busiest programs, as a share of the whole processor:", *top])
