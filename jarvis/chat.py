"""What was said between the user and Jarvis since he started, and what the user types to him in his window.

Both are small files that only this user can read. They are gone when he closes.
"""

import json
import threading
import time
from collections import deque
from collections.abc import Callable

from .mute import RUNNING
from .pc import replace

LINES = RUNNING.with_name("jarvis.chat")
TYPED = RUNNING.with_name("jarvis.typed")
MOST = 80
LONGEST = 4000  # letters in one message
_lines: deque[dict] | None = None  # stays None in every program but the one that listens
quiet_for: int | None = None  # the thread that is answering something typed, which nobody has to hear
_lock = threading.Lock()  # timers and downloads speak up from their own threads


def _write(file, text: str) -> None:
    new = file.with_suffix(file.suffix + "-new")
    new.unlink(missing_ok=True)
    new.touch(mode=0o600)
    new.write_text(text, encoding="utf-8")
    replace(new, file)


def begin() -> None:
    global _lines
    _lines = deque(maxlen=MOST)
    TYPED.unlink(missing_ok=True)  # from before he was on
    LINES.unlink(missing_ok=True)


def end() -> None:
    LINES.unlink(missing_ok=True)
    TYPED.unlink(missing_ok=True)


def quiet() -> bool:
    return quiet_for is not None and quiet_for == threading.get_ident()


def add(who: str, words: str) -> None:
    """who is "you" or "him"."""
    if _lines is None or not words.strip():
        return
    with _lock:
        _lines.append({"who": who, "words": words.strip(), "at": time.strftime("%H:%M")})
        try:
            _write(LINES, json.dumps(list(_lines)))
        except OSError:
            pass  # it is only for looking at


def read() -> list[dict]:
    try:
        found = json.loads(LINES.read_text(encoding="utf-8"))
        return found if isinstance(found, list) else []
    except (OSError, ValueError):
        return []


def send(words: str) -> bool:
    """Give a typed message to the running Jarvis. False while he still has the one before."""
    if TYPED.exists():
        return False
    _write(TYPED, words[:LONGEST])
    return True


def take() -> str:
    """The message that was typed, or ""."""
    if not TYPED.exists():
        return ""
    try:
        words = TYPED.read_text(encoding="utf-8")
        TYPED.unlink()
    except (OSError, ValueError):
        return ""
    return " ".join(words.split())


def watch(arrived: Callable[[str], None], every: float = 0.2) -> None:
    def look() -> None:
        while True:
            if words := take():
                arrived(words)
            time.sleep(every)

    threading.Thread(target=look, daemon=True).start()
