"""Talk to OBS on this PC, through the WebSocket server it brings along. Only what recording needs."""

import base64
import hashlib
import json
import os
import secrets
import shutil
import socket
import struct
import subprocess
import time
from pathlib import Path

from .pc import CONFIG_HOME, WINDOWS, replace
from .process import open_detached

FLATPAK = "com.obsproject.Studio"
HOMES = [CONFIG_HOME / "obs-studio", Path.home() / f".var/app/{FLATPAK}/config/obs-studio"]
SERVER = Path("plugin_config/obs-websocket/config.json")
PROGRAM = Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "obs-studio/bin/64bit/obs64.exe"
BIGGEST = 4 * 1024 * 1024


class NoObs(Exception):
    """OBS can't be reached, or said no."""


def _program() -> list[str] | None:
    """How to start OBS, or None if it isn't installed."""
    if WINDOWS:
        return [str(PROGRAM)] if PROGRAM.exists() else None
    if path := shutil.which("obs"):
        return [path]
    if shutil.which("flatpak") and any((top / "app" / FLATPAK).exists() for top in (Path("/var/lib/flatpak"), Path.home() / ".local/share/flatpak")):
        return ["flatpak", "run", FLATPAK]
    return None


def installed() -> bool:
    return _program() is not None


def _home() -> Path:
    program = _program() or [""]
    return HOMES[1] if program[0] == "flatpak" else HOMES[0]


def was_set_up() -> bool:
    """Whether OBS was opened before. The first time, it asks the user a few things."""
    return any((_home() / name).exists() for name in ("user.ini", "global.ini"))


def settings() -> dict:
    try:
        found = json.loads((_home() / SERVER).read_text(encoding="utf-8-sig"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def is_open() -> bool:
    if WINDOWS:
        import psutil

        for number in psutil.pids():
            try:
                if psutil.Process(number).name().lower() == "obs64.exe":
                    return True
            except (psutil.Error, OSError):
                continue
        return False
    for process in Path("/proc").iterdir():
        try:
            if process.name.isdigit() and (process / "comm").read_text().strip() == "obs":
                return True
        except OSError:
            continue
    return False


def turn_on_server() -> None:
    """Let programs with the password control OBS. Only while OBS is closed, because it writes its settings when it closes."""
    now = settings()
    now |= {"server_enabled": True, "auth_required": True, "alerts_enabled": now.get("alerts_enabled", False), "first_load": False, "server_port": now.get("server_port", 4455)}
    now["server_password"] = now.get("server_password") or secrets.token_urlsafe(16)
    file = _home() / SERVER
    file.parent.mkdir(parents=True, exist_ok=True)
    new = file.with_suffix(".new")
    new.write_text(json.dumps(now, indent=4), encoding="utf-8")
    replace(new, file)


def open_it() -> None:
    program = [*(_program() or []), "--minimize-to-tray"]
    if WINDOWS:  # it only finds its own files from its folder
        subprocess.Popen(program, cwd=PROGRAM.parent)
    else:
        open_detached(program)


class Obs:
    """A connection to the running OBS."""

    def __init__(self, timeout: float = 5) -> None:
        about = settings()
        if not about.get("server_enabled"):
            raise NoObs("the WebSocket server is off")
        try:
            self.socket = socket.create_connection(("127.0.0.1", int(about.get("server_port", 4455))), timeout)
        except (OSError, ValueError) as error:
            raise NoObs(str(error)) from error
        self.left = b""
        try:
            self._greet(str(about.get("server_password", "")))
        except (OSError, ValueError, KeyError, struct.error) as error:
            self.socket.close()
            raise NoObs(str(error)) from error
        except NoObs:
            self.socket.close()
            raise

    def __enter__(self) -> "Obs":
        return self

    def __exit__(self, *_) -> None:
        self.socket.close()

    def _greet(self, password: str) -> None:
        key = base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall(f"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: obswebsocket.json\r\n\r\n".encode())
        head = b""
        while b"\r\n\r\n" not in head:
            if len(head) > 20_000 or not (more := self.socket.recv(4096)):
                raise NoObs("no answer")
            head += more
        head, self.left = head.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise NoObs("this isn't OBS")
        hello = self._read()["d"]
        identify = {"rpcVersion": 1, "eventSubscriptions": 0}
        if proof := hello.get("authentication"):
            secret = base64.b64encode(hashlib.sha256((password + proof["salt"]).encode()).digest()).decode()
            identify["authentication"] = base64.b64encode(hashlib.sha256((secret + proof["challenge"]).encode()).digest()).decode()
        self._write({"op": 1, "d": identify})
        if self._read().get("op") != 2:
            raise NoObs("OBS didn't accept the password")

    def _exactly(self, size: int) -> bytes:
        while len(self.left) < size:
            if not (more := self.socket.recv(65536)):
                raise NoObs("OBS hung up")
            self.left += more
        part, self.left = self.left[:size], self.left[size:]
        return part

    def _read(self) -> dict:
        words = b""
        while True:
            first, size = self._exactly(2)
            size &= 127
            if size == 126:
                size = struct.unpack(">H", self._exactly(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._exactly(8))[0]
            if size + len(words) > BIGGEST:
                raise NoObs("that answer is too big")
            data = self._exactly(size)
            kind = first & 15
            if kind == 8:
                raise NoObs("OBS didn't accept the password" if data[:2] == b"\x0f\xa9" else "OBS hung up")
            if kind == 9:
                self._send(10, data)
            if kind in (0, 1, 2):
                words += data
                if first & 128:
                    return json.loads(words)

    def _send(self, kind: int, data: bytes) -> None:
        mask = os.urandom(4)
        size = bytes([128 | len(data)]) if len(data) < 126 else bytes([128 | 126]) + struct.pack(">H", len(data))
        self.socket.sendall(bytes([128 | kind]) + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _write(self, message: dict) -> None:
        self._send(1, json.dumps(message).encode())

    def ask(self, what: str) -> dict:
        """Do one request, and return what OBS says."""
        number = secrets.token_hex(4)
        try:
            self._write({"op": 6, "d": {"requestType": what, "requestId": number}})
            while True:
                answer = self._read()
                if answer.get("op") == 7 and answer["d"].get("requestId") == number:
                    break
        except (OSError, ValueError, KeyError, struct.error) as error:
            raise NoObs(str(error)) from error
        status = answer["d"].get("requestStatus", {})
        if not status.get("result"):
            raise NoObs(status.get("comment") or f"OBS said no ({status.get('code')})")
        return answer["d"].get("responseData") or {}


def reach(seconds: float) -> Obs:
    """The connection, once OBS has started."""
    end = time.monotonic() + seconds
    while True:
        try:
            return Obs()
        except NoObs:
            if time.monotonic() > end:
                raise
            time.sleep(0.5)
