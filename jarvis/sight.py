"""Take a picture of the screen when the user asks. It stays on this PC and is deleted right away."""

import base64
import subprocess
import sys
import tempfile
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path

from .captures import picture
from .process import QUIET


JPEG = b"\xff\xd8"
# Hides his own panel for a moment, so he doesn't look at himself.
out_of_the_way: Callable[[], AbstractContextManager] = nullcontext


class CannotSee(RuntimeError):
    pass


# In a program of its own, so its libraries don't stay in memory.
SHRINK = """
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
for file, widest in zip(sys.argv[1::2], sys.argv[2::2]):
    image = QImage(file)
    if image.width() > int(widest):
        image.scaledToWidth(int(widest), Qt.TransformationMode.SmoothTransformation).save(file)
"""


def shrink(*files: tuple[Path, int]) -> None:
    """Make pictures smaller if they are wider than this. If that doesn't work, they stay as they are."""
    try:
        subprocess.run([sys.executable, "-c", SHRINK, *(str(word) for pair in files for word in pair)], capture_output=True, timeout=20, check=True, **QUIET)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"I couldn't make the picture smaller: {error}", flush=True)


def smaller(pictures: list[tuple[bytes, int]]) -> list[str]:
    """Pictures from memory as base64 text, each at most this wide."""
    with tempfile.TemporaryDirectory(prefix="jarvis-") as folder:
        files = []
        for i, (data, widest) in enumerate(pictures):
            file = Path(folder) / f"{i}.{'jpg' if data.startswith(JPEG) else 'png'}"
            file.write_bytes(data)
            files.append((file, widest))
        shrink(*files)
        return [base64.b64encode(file.read_bytes()).decode() for file, _ in files]


def screenshot(widest: int = 1920) -> str:
    """The whole screen as base64 text, the way Ollama wants pictures."""
    with tempfile.TemporaryDirectory(prefix="jarvis-") as folder:
        file = Path(folder) / "screen.png"
        try:
            with out_of_the_way():
                picture(file)
            shrink((file, widest))
            return base64.b64encode(file.read_bytes()).decode()
        except FileNotFoundError as error:
            raise CannotSee("I need the Spectacle screenshot app to see your screen.") from error
        except (OSError, subprocess.SubprocessError) as error:
            raise CannotSee("I couldn't take a picture of your screen.") from error
