"""Screenshots and screen recordings by voice, sorted into a folder for each game."""

import os
import re
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from . import games
from .commands import Reply
from .folders import desktop_folder, show
from .pc import RUNTIME, WINDOWS

SHOT = re.compile(
    r"^(?:(?:take|grab|get|make|snap) )?(?:(?:a|an|another|the) )?(?:screen ?shot|screen ?shots|picture of (?:my|the) (?P<of>screen))"
    r"(?: (?:of )?(?P<what>this|it|that|(?:my|the|this) (?:screen|game|window)))?(?: please)?$"
)
START = re.compile(
    r"^(?:(?:start|begin) (?:a |the |screen )?recording|record|start to record)(?: (?:my|the|this) (?:screen|game|gameplay|match)| (?:this|it|gameplay|me))?"
    r"(?P<mic> with (?:my |the )?(?:mic|microphone|voice))?$"
)
STOP = re.compile(r"^(?:stop|end|finish|quit) (?:(?:the|my|this|screen) )?recording(?: (?:my|the) screen)?$")
OPEN = re.compile(r"^(?:open|show)(?: me)? (?:my |the )?(?P<what>screenshots?|recordings?)(?: folder)?$")
recording_here = False  # so closing Jarvis also finishes a recording he started
RECORDER = "gpu-screen-recorder"
STATE = RUNTIME / "jarvis.recording"  # the recorder's number and its file


def _folder(kind: str, name: str) -> Path:
    place = desktop_folder(kind)
    # Without a folder of that kind, Linux gives the home folder.
    parent = place if place and place != Path.home() else Path.home() / kind.capitalize()
    return parent / name


def _file(kind: str, name: str, ending: str) -> Path:
    game = re.sub(r'[/\0<>:"\\|?*]', " ", games.now() or "").strip(" .")
    folder = _folder(kind, name) / game
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{game or 'Screen'} {time.strftime('%Y-%m-%d %H.%M.%S')}{ending}"


def capture(command: str) -> Callable[[], Reply] | None:
    """The action for a screenshot or recording request, not done yet."""
    if found := SHOT.match(command):
        window = "window" in (found["what"] or "")
        return lambda: take(window)
    if found := START.match(command):
        return lambda: start(bool(found["mic"]))
    if STOP.match(command):
        return stop
    if found := OPEN.match(command):
        shots = found["what"].startswith("screen")
        return lambda: _open(*(("PICTURES", "Screenshots") if shots else ("VIDEOS", "Recordings")))
    return None


def _open(kind: str, name: str) -> Reply:
    folder = _folder(kind, name)
    if not folder.is_dir():
        return Reply(f"There are no {name.lower()} yet.")
    show(folder)
    return Reply(f"Opening your {name.lower()}.", important=False)


def picture(file: Path, window: bool = False) -> None:
    """Save what is on the screen. KDE's own tool does it in the background, without a notification that would be in the next picture."""
    subprocess.run(
        ["spectacle", "--background", "--nonotify", "--activewindow" if window else "--fullscreen", "--output", str(file)],
        capture_output=True, check=True, timeout=15,
    )  # fmt: skip


def take(window: bool) -> Reply:
    try:
        file = _file("PICTURES", "Screenshots", ".png")
        picture(file, window)
    except FileNotFoundError:
        return Reply("I need the Spectacle app for screenshots.")
    except (OSError, subprocess.SubprocessError):
        return Reply("I couldn't take a screenshot.")
    if not file.exists():
        return Reply("I couldn't save the screenshot.")
    return Reply(f"Saved a screenshot in {file.parent.name}.", important=False)


def _recording() -> tuple[int, Path] | None:
    """The recorder that is running now, also if an earlier Jarvis started it."""
    try:
        number, file = STATE.read_text().split("\n", 1)
        if RECORDER.encode() in Path(f"/proc/{int(number)}/cmdline").read_bytes():
            return int(number), Path(file)
    except (OSError, ValueError):
        pass
    return None


def start(microphone: bool) -> Reply:
    global recording_here
    if _recording():
        return Reply("I'm already recording. Say stop recording when you're done.")
    if not shutil.which(RECORDER):
        return Reply(f"I need a recorder for that. Run this once in a terminal: sudo pacman -S {RECORDER}")
    try:
        file = _file("VIDEOS", "Recordings", ".mp4")
        recorder = subprocess.Popen(
            [RECORDER, "-w", "screen", "-f", "60", "-a", "default_output|default_input" if microphone else "default_output", "-o", str(file)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True,
        )  # fmt: skip
    except OSError:
        return Reply("I couldn't start recording.")
    try:
        recorder.wait(1.5)  # it stops right away when something is wrong
    except subprocess.TimeoutExpired:
        recording_here = True
        STATE.write_text(f"{recorder.pid}\n{file}")
        return Reply(f"Recording{' with your microphone' if microphone else ''}. Say stop recording when you're done.")
    print(recorder.stderr.read().decode(errors="replace").strip(), flush=True)
    return Reply("The recorder stopped right away. The terminal shows why.")


def stop() -> Reply:
    global recording_here
    recording_here = False
    if not (running := _recording()):
        return Reply("I'm not recording.")
    number, file = running
    os.kill(number, signal.SIGINT)  # finishes the file properly
    for _ in range(50):
        try:
            os.waitpid(number, os.WNOHANG)  # otherwise it stays listed after it ends
        except OSError:
            pass
        if not _recording():
            break
        time.sleep(0.1)
    STATE.unlink(missing_ok=True)
    if not file.exists() or not file.stat().st_size:
        return Reply("I stopped, but there is no video. The recorder may not have been allowed to see your screen.")
    return Reply(f"Saved the recording in {file.parent.name}.")


if WINDOWS:
    from .windows.captures import picture, start, stop  # noqa: F811
