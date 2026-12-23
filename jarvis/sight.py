"""Take a picture of the screen when the user asks. It stays on this PC and is deleted right away."""

import base64
import subprocess
import tempfile
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path

from .captures import picture


# Hides his own panel for a moment, so he doesn't look at himself.
out_of_the_way: Callable[[], AbstractContextManager] = nullcontext


class CannotSee(RuntimeError):
    pass


def screenshot() -> str:
    """The whole screen as base64 text, the way Ollama wants pictures."""
    with tempfile.TemporaryDirectory(prefix="jarvis-") as folder:
        file = Path(folder) / "screen.png"
        try:
            with out_of_the_way():
                picture(file)
            return base64.b64encode(file.read_bytes()).decode()
        except FileNotFoundError as error:
            raise CannotSee("I need the Spectacle screenshot app to see your screen.") from error
        except (OSError, subprocess.SubprocessError) as error:
            raise CannotSee("I couldn't take a picture of your screen.") from error
