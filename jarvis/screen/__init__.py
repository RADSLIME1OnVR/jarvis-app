"""An animated panel that shows when Jarvis listens, what he heard and what he answers.

It is drawn by Qt, which KDE itself runs on, as a separate program. When the panel is off, nothing of it runs.
"""

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from ..commands import normalize, strip_wake_word
from ..pc import RUNTIME, WINDOWS, replace
from ..process import QUIET
from . import poses

QML = Path(__file__).with_name("Screen.qml")
NEWS = RUNTIME / "jarvis.screen"
SPOT = re.compile(r"\d{1,3}% \d{1,3}%")  # or one the user picked: how far from the left and from the top
SMALLEST, BIGGEST = 0.5, 1.5
PLACES = ("bottom", "bottom left", "bottom right", "top", "top left", "top right")
THEMES = ("tenna", "jarvis", "ultron")
CALLED = {"iron man": "jarvis", "ironman": "jarvis"}  # other names for them
INSTALL = "sudo pacman -S --needed qt6-declarative layer-shell-qt"
HIDES = 0.6  # seconds until the panel has read that it should go, and has faded out
CLOSED = 7  # what the panel ends with when the user clicked its X
STAYS = 30  # seconds an answer stays while he waits for a reply

NAME = r"(?:(?:the |your |my )?(?:iron man |jarvis |animated )?(?:screen|display|hud|h u d|interface|panel))"
ON = re.compile(rf"^(?:(?:turn|switch) on {NAME}|(?:turn|switch) {NAME} on|(?:show|open|enable)(?: me)? (?:your|the (?:iron man|jarvis)|the|my) (?:iron man |jarvis )?(?:hud|h u d|display|interface|panel)|show (?:me )?your screen|iron man mode)$")
ULTRON = r"(?:u|a|o)ltr[aeo][nm]?"
THEME = re.compile(rf"^(?:(?:change|switch|set|turn|make)(?: (?:your|the|my))?(?: (?:screen|ui|u i|theme|look|hud|display|interface))?(?: (?:theme|look))?(?: (?:to|into|look like))?|use|go back to)(?: the| mr| mister)? (?P<name>(?:an)?t[ae]nn?(?:a|ah|er|or|is|as|o|y)?s?|ten a|tv(?: host)?|iron man|ironman|jarvis|{ULTRON})(?: (?:theme|look|screen|ui|u i))?$")
# "Change into Tenna" means all of him: his look, his voice and how he talks.
BECOME = re.compile(
    r"^(?:please )?(?:(?:chang(?:e|ed|ing)|switch(?:ed|ing)?|turn(?:ed|ing)?|transform(?:ed)?|morph|go)(?: yourself)?(?: back)? (?:in ?to|to)|become|be|act like|bring back|i want(?: to talk to)?)"
    rf"(?: the| mr| mister)? (?P<name>(?:an)?t[ae]nn?(?:a|ah|er|or|as)|iron man|ironman|jarvis|{ULTRON})(?: again| please| now| mode)*$"
)
OFF = re.compile(rf"^(?:(?:turn|switch) off {NAME}|(?:turn|switch) {NAME} off|(?:hide|close|disable) (?:your|the (?:iron man|jarvis)|the|my) (?:iron man |jarvis )?(?:hud|h u d|display|interface|panel)|(?:hide|close) your screen)$")


def requested(text: str) -> bool | None:
    """Whether the user wants the panel on or off, or None if this is about something else."""
    command = strip_wake_word(text)
    return True if ON.match(command) else False if OFF.match(command) else None


BAR = r"(?:yourself|you|(?:(?:the|your|my) )?(?:chat ?bar|chat ?box|pop ?up|bar|panel|hud|h u d|(?:jarvis|tenna|ultron) (?:screen|panel|bar)))"
SIZED = re.compile(rf"^(?:please |can you |could you )*(?:(?:make|get|turn) {BAR} |(?:be|get) )(?P<much>(?:a (?:lot|bit|little)(?: bit)?|much|way|slightly) )?(?P<way>smaller|bigger|larger|tiny|huge|normal(?: size)?|(?:the |your )?(?:normal|usual) size)(?: again| please)*$")
MOVED = re.compile(rf"^(?:please |can you |could you )*(?:(?:move|put|show|place) {BAR}(?: up)?|(?:show up|pop up|appear)) (?:to|at|in|on|into)(?: the)? (?P<end>top|bottom)(?: (?P<side>left|right|middle|center|centre))?(?: corner| side)?(?: of (?:the|my) screen)?(?: again| please)*$")


def arranged(text: str, size: object = 1.0) -> tuple[str, str] | None:
    """The setting and its new value for "make yourself smaller" and "move the chat bar to the top left"."""
    command = strip_wake_word(text)
    if found := MOVED.match(command):
        side = found["side"] if found["side"] in ("left", "right") else ""
        return "place", f"{found['end']} {side}".strip()
    if not (found := SIZED.match(command)):
        return None
    way, now = found["way"], float(size) if isinstance(size, (int, float)) else 1.0
    step = 0.3 if re.search("lot|much|way", found["much"] or "") else 0.1 if found["much"] else 0.2
    new = {"tiny": SMALLEST, "huge": BIGGEST, "smaller": now - step}.get(way, now + step if way in ("bigger", "larger") else 1.0)
    return "size", f"{min(BIGGEST, max(SMALLEST, new)):.2f}"


def requested_theme(text: str) -> str | None:
    """The theme the user wants. A theme is a look, a voice and a character."""
    # In a conversation he may leave out the first "Jarvis", and then the name of the theme isn't the wake word.
    for command in (strip_wake_word(text), normalize(text)):
        found = BECOME.match(command)
        # "Use Tenna" could be about anything, so then the sentence has to mention the screen or a theme.
        if not found and re.search(r"\b(?:theme|look|screen|ui|u i|hud|display|interface)\b", command):
            found = THEME.match(command)
        if found:
            if re.fullmatch(ULTRON, found["name"]):
                return "ultron"
            return "jarvis" if found["name"] in ("iron man", "ironman", "jarvis") else "tenna"
    return None


def theme_in(settings: dict) -> str:
    """The theme that the [screen] settings ask for."""
    name = " ".join(str(settings.get("theme", "")).lower().split())
    name = CALLED.get(name, name)
    return name if name in THEMES else THEMES[0]


def _qml() -> str | None:
    """Qt's program for showing these files. Arch keeps it out of the usual place."""
    if WINDOWS:
        return sys.executable
    places = (shutil.which("qml6"), "/usr/lib/qt6/bin/qml", "/usr/lib64/qt6/bin/qml")
    return next((p for p in places if p and os.access(p, os.X_OK)), None)


def theme_on(settings: dict) -> str:
    """Who he is right now, on the screen or not. He starts as Jarvis, until the user picks a theme or turns the screen on."""
    return theme_in(settings) if "theme" in settings or settings.get("animated") is True else "jarvis"


def _season() -> dict[str, str]:
    """What the panel needs to know about the time of the year."""
    from .. import seasons

    name = seasons.now()
    return {"season": name, "sign": seasons.SEASONS[name].sign if name else ""}


class Screen:
    def __init__(self, problem: Callable[[str], None] = print) -> None:
        self.problem = problem
        self.closed: Callable[[], None] = lambda: None  # what a click on the X does
        self.program: subprocess.Popen | None = None
        self.news = {"number": 0, "mode": "off", "heard": "", "reply": ""}
        self.told = 0.0
        self.writing = False
        self.theme = THEMES[0]
        self.poses: dict = {}
        self.size = 1.0
        self.place = ""  # set while the user wants the panel
        self.restarts = 0
        self.lock = threading.Lock()  # popups come from background threads too

    def on(self) -> bool:
        return self.program is not None and self.program.poll() is None

    def start(self, place: str = "bottom", theme: str = "", size: object = 1.0) -> str:
        """Show the panel from now on. Returns what went wrong, if anything."""
        place = place if place in PLACES or SPOT.fullmatch(place) else "bottom"
        size = min(BIGGEST, max(SMALLEST, float(size))) if isinstance(size, (int, float)) else 1.0
        theme = theme if theme in THEMES else THEMES[0]
        pictures = poses.poses() if theme == "tenna" else {}
        if self.on() and (place, theme, pictures, size) == (self.place, self.theme, self.poses, self.size):
            return ""
        self.stop()
        if not (qml := _qml()):
            return f"My screen needs Qt. Run this in a terminal: {INSTALL}"
        self._write(mode="off", heard="", reply="")
        self.place, self.theme, self.poses, self.size, self.restarts = place, theme, pictures, size, 0
        self._launch(qml)
        try:
            self.program.wait(1)  # a missing part makes it stop right away
        except subprocess.TimeoutExpired:
            return ""
        self.place = ""
        return f"My screen didn't start. Run this in a terminal: {INSTALL}"

    def _launch(self, qml: str) -> None:
        words = [f"{self.size:.2f}", NEWS.as_uri(), self.place, self.theme, json.dumps(self.poses)]
        if WINDOWS:  # the bundled Qt, as there is no other
            command = [qml, "-X", "utf8", str(Path(__file__).parents[1] / "windows" / "panel.py"), str(os.getpid()), *words]
        else:
            # setpriv ends the panel together with Jarvis, also when he crashes.
            tie = ["setpriv", "--pdeathsig", "TERM"] if shutil.which("setpriv") else []
            command = [*tie, qml, str(QML), "--", *words]
        started: queue.Queue[subprocess.Popen | OSError] = queue.Queue()
        # Not from here: setpriv ends the panel as soon as the thread that started it is over.
        threading.Thread(target=self._run, args=(command, started), daemon=True).start()
        if isinstance(program := started.get(), OSError):
            raise program
        self.program = program

    def _run(self, command: list[str], started: queue.Queue) -> None:
        """Start the panel, and pass on its complaints, which also keeps its output from filling up."""
        try:
            program = subprocess.Popen(
                command,
                env=os.environ | {"QML_XHR_ALLOW_FILE_READ": "1"} | ({} if WINDOWS else {"QT_QPA_PLATFORM": "wayland"}),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **QUIET,
            )  # fmt: skip
        except OSError as error:
            return started.put(error)
        started.put(program)
        for line in program.stderr:
            if text := line.decode(errors="replace").strip():
                self.problem(f"Screen: {text}")
        if program.wait() == CLOSED and program is self.program:
            self.place = ""  # so it isn't started again
            self.closed()

    def stop(self) -> None:
        if self.on():
            self.program.terminate()
            self.program.wait()
        self.program, self.place = None, ""
        NEWS.unlink(missing_ok=True)

    def _write(self, **news: str) -> None:
        with self.lock:
            self.news |= news | _season() | {"number": self.news["number"] + 1}
            self.told = time.monotonic()
            new = NEWS.with_suffix(".new")
            new.unlink(missing_ok=True)
            new.touch(mode=0o600)  # what the user says is nobody else's business
            new.write_text(json.dumps(self.news))
            replace(new, NEWS)

    def watching(self, wanted: bool) -> None:
        """Show the sign that he is watching the user's screen, also while he says nothing."""
        if self.on() and self.news.get("watching", False) != wanted:
            self._write(watching=wanted)

    def listening(self) -> None:
        if self.place and not self.on() and self.restarts < 3 and (qml := _qml()):  # KDE restarted, for example
            self.restarts += 1
            self._launch(qml)
        if self.on():
            # In a conversation the last answer stays, so it can still be read.
            recent = self.news["mode"] == "done" and time.monotonic() - self.told < STAYS
            self._write(mode="listening", heard="", reply=self.news["reply"] if recent else "")

    def heard(self, words: str) -> None:
        if self.on():
            self.writing = False
            self._write(mode="thinking", heard=words, reply="")

    @contextmanager
    def aside(self) -> Iterator[None]:
        """No panel for a moment, for a picture of what is behind it."""
        if not self.on() or self.news["mode"] == "off":
            yield
            return
        before = {k: self.news[k] for k in ("mode", "heard", "reply")}
        self._write(mode="off")
        time.sleep(HIDES)
        try:
            yield
        finally:
            if self.on():
                self._write(**before)

    def part(self, words: str) -> None:
        """Show an answer that is still being written."""
        if self.on():
            self._write(mode="done", reply=words, heard=self.news["heard"])
            self.writing = True

    def answer(self, words: str) -> bool:
        """Show the answer. False if the panel is off, so it needs a normal popup."""
        if not self.on():
            return False
        self._write(mode="done", reply=words, heard=self.news["heard"] if self.news["mode"] == "thinking" or self.writing else "")
        self.writing = False
        return True
