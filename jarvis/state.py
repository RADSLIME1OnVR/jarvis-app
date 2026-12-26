"""What the running Jarvis is doing, for his window. A small file in memory that only this user can read."""

import json
import os

from . import mute
from .mute import RUNNING
from .pc import replace

STATE = RUNNING.with_name("jarvis.state")
_now: dict | None = None  # stays None in every program but the one that listens


def begin() -> None:
    global _now
    _now = {"pid": os.getpid(), "number": 0, "mode": "off", "heard": "", "reply": "", "muted": False, "lesson": False, "gaming": False, "watching": False, "ready": False}
    tell()


def tell(**news: object) -> None:
    if _now is None:
        return
    _now.update(news, number=_now["number"] + 1)
    new = STATE.with_suffix(".new")
    try:
        new.unlink(missing_ok=True)
        new.touch(mode=0o600)
        new.write_text(json.dumps(_now))
        replace(new, STATE)
    except OSError:
        pass  # the window is a luxury


def read() -> dict | None:
    """The latest news, or None if Jarvis isn't running."""
    try:
        news = json.loads(STATE.read_text())
        return news if mute.alive(int(news["pid"])) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def now() -> dict:
    """The latest news in the Jarvis that writes them."""
    return dict(_now or {})
