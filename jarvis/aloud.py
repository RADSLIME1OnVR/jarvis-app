"""Read out the text the user selected or copied."""

import re
import subprocess

from .clipboard import clipboard
from .commands import Reply
from .pc import WINDOWS

_WHAT = r"(?:this|that|it|(?:the |my )?(?:selection|selected text|highlighted text|text i (?:selected|highlighted|copied))|what i(?: just| have)? (?:selected|highlighted|copied))"
READ = re.compile(rf"^(?:please |can you |could you )*read (?:me |out )?(?:{_WHAT}(?: (?:to me|for me|aloud|out loud|out))|(?!this|that|it){_WHAT}|{_WHAT} (?:text )?(?:to me|aloud))(?: please)?$")
MOST = 3000  # letters, about three minutes


def selected() -> str:
    """What is selected in any window. On Windows and without wl-clipboard only what was copied is known."""
    if WINDOWS:
        return ""
    try:
        done = subprocess.run(["wl-paste", "--primary", "--no-newline"], capture_output=True, timeout=2, stdin=subprocess.DEVNULL)
        return done.stdout.decode(errors="replace").strip() if done.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def readable(text: str) -> str:
    """Without addresses and signs that sound silly."""
    text = re.sub(r"https?://(?:www\.)?([^/\s]+)\S*", r"a link to \1", text)
    text = re.sub(r"[*_#`|<>~=]{1,}", " ", text)
    text = re.sub(r"(?m)^\s*[-•]\s+", "", text)
    text = re.sub(r"(?<![.!?:,;])\s*\n+", ". ", text.strip())
    return re.sub(r"\s+(?=[.,!?])", "", " ".join(text.split()))


def handle(command: str, said: str) -> Reply | None:
    if not READ.match(command):
        return None
    copied = "copied" in command
    text = readable(("" if copied else selected()) or clipboard())
    if not text:
        return Reply("There is nothing to read. Select or copy the text first.", chat=True)
    if len(text) > MOST:
        text = f"{text[:MOST].rsplit('. ', 1)[0]}. That's as far as I read at once."
    return Reply(text, private=True, aloud=True)
