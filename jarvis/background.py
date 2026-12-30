"""Keeps Jarvis going in the background, without the window: he starts with the PC and comes back after a crash.

On Linux, systemd does that. Everywhere else, a tiny program (`jarvis keep`) that does nothing but start him again.
"""

import faulthandler
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import history, mute
from .app import places
from .pc import CONFIG_HOME, DATA_HOME, RUNTIME, WINDOWS
from .process import QUIET

UNIT = "jarvis.service"
FILE = CONFIG_HOME / "systemd" / "user" / UNIT
OUTPUT = history.LOG.with_name("output.log")  # what the terminal would show
MARK = "JARVIS_BACKGROUND"  # set for the Jarvis that somebody looks after
STUCK = 1200.0  # seconds without a sign of life; the slowest answer takes less
TRIES, WITHIN = 5, 300  # so many crashes in so many seconds, and something is really broken
AGAIN_AFTER = 3  # seconds
HUNG = 3  # what he ends with when he stopped himself

KEEPER = RUNTIME / "jarvis.keeper"  # the number of `jarvis keep`
KNOWN = DATA_HOME / "jarvis" / "background"  # exists once he was set up to start with the PC, so a no to that stays a no
CLOSED = RUNTIME / "jarvis.closed"  # touched when the user closes all of him, his window too
MINE = bool(os.environ.pop(MARK, ""))  # not for the programs he opens

_beat = time.monotonic()


def _systemctl(*words: str) -> bool:
    try:
        return subprocess.run(["systemctl", "--user", *words], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def has_systemd() -> bool:
    return not WINDOWS and bool(shutil.which("systemctl")) and _systemctl("show-environment")


def _session() -> bool:
    """Whether this desktop tells systemd when the user logged in. Without that he would never start."""
    return has_systemd() and _systemctl("is-active", "graphical-session.target")


def _quoted(word: str) -> str:
    return '"' + word.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def unit() -> str:
    """What systemd has to know. Only he himself is stopped, never the apps he opened, which count as his children."""
    return f"""[Unit]
Description=Jarvis, your voice assistant
After=graphical-session.target
PartOf=graphical-session.target
StartLimitIntervalSec={WITHIN}
StartLimitBurst={TRIES}

[Service]
ExecStart={" ".join(map(_quoted, places.command("listen")))}
Environment={MARK}=1
WorkingDirectory=%h
StandardOutput=truncate:{str(OUTPUT).replace("%", "%%")}
StandardError=inherit
Restart=on-failure
RestartSec={AGAIN_AFTER}
KillMode=process
OOMPolicy=continue
TimeoutStopSec=10

[Install]
WantedBy=graphical-session.target
"""


def _write() -> None:
    """The newest version of the file, which also changes when the app moves."""
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.touch(mode=0o600)
    if not FILE.exists() or FILE.read_text() != unit():
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(unit())
        _systemctl("daemon-reload")


def start() -> subprocess.Popen | None:
    """Turn him on. Returns the program that looks after him, if systemd doesn't. The first time, he also starts with the PC from then on."""
    if not KNOWN.exists():
        start_with_pc(True)
    if has_systemd():
        _write()
        _systemctl("reset-failed", UNIT)
        if _systemctl("start", UNIT):
            return None
    return _start(places.command("keep"))


def _start(command: list[str]) -> subprocess.Popen:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w") as output:
        if not WINDOWS:
            OUTPUT.chmod(0o600)
        return subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output, stderr=output, start_new_session=True, env=places.environment(), cwd=Path.home(), **QUIET)


def coming() -> bool:
    """Whether systemd is starting him, or about to start him again."""
    if WINDOWS or not FILE.exists():
        return False
    try:
        words = subprocess.run(["systemctl", "--user", "show", "-p", "ActiveState", "--value", UNIT], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return words.strip() in ("active", "activating", "reloading")


def stop() -> bool:
    """Turn him off, also while he is still starting up."""
    if mute.stop_running():
        return True
    try:
        keeper = int(KEEPER.read_text())
        if mute.alive(keeper):
            if WINDOWS:
                import psutil

                for child in psutil.Process(keeper).children(recursive=True):
                    child.terminate()
            os.kill(keeper, signal.SIGTERM)
            return True
    except (OSError, ValueError):
        pass
    return not WINDOWS and coming() and _systemctl("stop", "--no-block", UNIT)


def close_all() -> None:
    """Turn him off, and have his window close too, if it is open."""
    CLOSED.touch()
    stop()


def closed_since(when: float) -> bool:
    try:
        return CLOSED.stat().st_mtime > when
    except OSError:
        return False


def starts_with_pc() -> bool:
    if not WINDOWS and FILE.exists() and _systemctl("is-enabled", UNIT):
        return True
    return places.starts_with_pc()


def start_with_pc(wanted: bool) -> None:
    KNOWN.parent.mkdir(parents=True, exist_ok=True)
    KNOWN.touch()
    if _session():
        _write()
        _systemctl("enable" if wanted else "disable", UNIT)
        places.start_with_pc(False)  # or he would be started twice
    else:
        places.start_with_pc(wanted)


def adopt() -> bool:
    """Take over from the way he used to start with the PC. True if systemd runs him from now on."""
    if WINDOWS or MINE or not places.starts_with_pc() or not _session():
        return False
    start_with_pc(True)
    return start() is None


def keep() -> None:
    """Run him, and run him again when he crashes. Ends when he is turned off."""
    crashes: list[float] = []
    now_running: list[subprocess.Popen] = []

    def leave(*_) -> None:
        for program in now_running:
            program.terminate()
        sys.exit(0)

    signal.signal(signal.SIGTERM, leave)
    KEEPER.write_text(str(os.getpid()))
    while True:
        now_running[:] = [subprocess.Popen(places.command("listen"), env=places.environment() | {MARK: "1"}, cwd=Path.home(), stdin=subprocess.DEVNULL, **QUIET)]
        if now_running[0].wait() == 0:
            return
        now = time.monotonic()
        crashes = [c for c in crashes if now - c < WITHIN] + [now]
        if len(crashes) >= TRIES:
            sys.exit("Jarvis stopped several times in a row, so I left him off.")
        time.sleep(AGAIN_AFTER)


# ---- inside the one that listens


def beat() -> None:
    """A sign of life."""
    global _beat
    _beat = time.monotonic()


def watch_myself(resting) -> None:
    """End him if he hangs, so that he is started again. While resting() he has nothing to do, which looks the same."""
    if not MINE:
        return

    def look() -> None:
        while True:
            time.sleep(15)
            if resting():
                beat()
            elif time.monotonic() - _beat > STUCK:
                print("I got stuck, so I'm starting again.", flush=True)
                faulthandler.dump_traceback()
                os._exit(HUNG)

    beat()
    threading.Thread(target=look, daemon=True).start()
