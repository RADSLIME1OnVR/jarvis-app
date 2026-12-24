"""Say when a download is done: files from the browser in Downloads, and games from Steam."""

import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .commands import Reply
from .folders import special
from .history import note_error
from .steam import _manifests, _values

ASKED = re.compile(r"^(?:please |can you |could you )*(?:(?:tell|let|notify|warn|remind) me(?: know)?|say something|ping me) (?:when|if|once) (?:my |the |this |that |all )?(?:(?:steam|game|file) )?(?:downloads?|(?:it|this|that|the game) (?:is |s |has )?(?:done |finished )?download(?:s|ed|ing)?)(?: (?:is|are|s|has|have))?(?: (?:done|finished|finishes|finish|complete|completed|ready|over))?(?: downloading)?$")
HOW_FAR = re.compile(r"^(?:how (?:far|long)(?: is| are| till| until)?|what(?: is| s|s) the progress (?:of|on)) (?:my |the )?(?:steam |game )?downloads?(?: (?:left|done|along))?$|^is (?:my |the )?(?:steam |game )?download (?:done|finished|ready)(?: yet)?$")
MONITOR = re.compile(r"^(?:please |can you |could you )*(?:(?:watch|monitor|track|keep an eye on|check on) (?:my |the |this )?downloads?|(?:tell|let) me(?: know)? when (?:it|that) (?:is |s )?(?:done|finished)(?: downloading)?)$")
PARTS = (".part", ".crdownload", ".partial", ".opdownload", ".download")
EVERY = 5.0
LONGEST = 12 * 3600
PATIENCE = 600  # seconds he waits for one that hasn't started yet
_watching = threading.Event()


def files() -> dict[str, str]:
    """The browser downloads that aren't done, by path, with the name they will have."""
    folder = special("downloads")
    found = {}
    try:
        for file in folder.iterdir() if folder else ():
            if file.suffix.lower() in PARTS:
                name = re.sub(r"\.[A-Za-z0-9_-]{8}$", "", file.stem) if file.suffix == ".part" else file.stem  # Firefox adds letters: movie.Xy12-abC.mp4.part
                found[str(file)] = "a file" if name.lower().startswith("unconfirmed") else re.sub(r"\.[A-Za-z0-9_-]{8}(?=\.\w+$)", "", name)
    except OSError:
        pass
    return found


def games(home: Path | None = None) -> dict[str, tuple[str, int]]:
    """The Steam games that are downloading, by number, with their name and how many percent are done."""
    found = {}
    for _, text in _manifests(home):
        name, number = _values(text, "name"), _values(text, "appid")
        want, have = _values(text, "BytesToDownload"), _values(text, "BytesDownloaded")
        if name and number and want and have and int(have[0]) < int(want[0]):
            found[number[0]] = (name[0], int(have[0]) * 100 // int(want[0]))
    return found


def _going() -> dict[str, str]:
    return files() | {f"steam {n}": name for n, (name, _) in games().items()}


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def finished(before: dict[str, str], now: dict[str, str]) -> list[str]:
    """What was downloading before and isn't any more. A download that was cancelled in the browser looks the same."""
    return [name for key, name in before.items() if key not in now]


def _watch_soon(tell: Callable[[str], None], every: float = 2.0) -> None:
    """Wait for a download that is about to start."""

    def loop() -> None:
        try:
            end = time.monotonic() + PATIENCE
            while not _going() and time.monotonic() < end:
                time.sleep(every)
        finally:
            _watching.clear()
        if _going():
            _watch(tell)

    _watching.set()
    threading.Thread(target=loop, daemon=True).start()


def _watch(tell: Callable[[str], None], every: float = EVERY) -> None:
    def loop() -> None:
        try:
            before, end = _going(), time.monotonic() + LONGEST
            while before and time.monotonic() < end:
                time.sleep(every)
                now = _going()
                if done := finished(before, now):
                    left = f" {len(now)} still going." if now else ""
                    tell(f"{_and(done)} {'is' if len(done) == 1 else 'are'} done downloading.{left}")
                before = now
        except Exception as error:
            note_error("watching a download", error)
        finally:
            _watching.clear()

    _watching.set()
    threading.Thread(target=loop, daemon=True).start()


tell: Callable[[str], None] | None = None  # how a running Jarvis says something by himself


def handle(command: str, said: str) -> Reply | None:
    if HOW_FAR.match(command):
        steam = [f"{name} is at {percent} percent" for name, percent in games().values()]
        browser = [f"{name} is still going" for name in files().values()]
        return Reply(f"{_and(steam + browser)}." if steam or browser else "I don't see a download going on.", chat=True)
    # "Start a download, then tell me when it's done" is about one the user starts.
    command = re.sub(r"^.*\bdownload\w*\b.*?\b(?:and|then|and then) (?:say )?(?=(?:tell|let|notify|warn|remind) me)", "", command)
    if not ASKED.match(command) and not MONITOR.match(command):
        return None
    if tell is None:
        return Reply("I can only do that while I'm running, so ask me out loud.")
    going = _going()
    if not going:
        if not _watching.is_set():
            _watch_soon(tell)
        return Reply("I don't see a download yet. Start one in the next ten minutes, and I'll tell you when it's done.")
    if not _watching.is_set():
        _watch(tell)
    return Reply(f"OK, I'll tell you when {_and(list(going.values()))} {'is' if len(going) == 1 else 'are'} done.")
