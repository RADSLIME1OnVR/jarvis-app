"""Type text into the window you are using, on KDE Plasma 6.8 or newer.

KWin offers its own "fake input" interface to programs on your PC, so this needs no extra tools
and no admin rights. This is a very small Wayland client that speaks only that interface.
"""

import os
import socket
import struct
import time

from .pc import WINDOWS

INTERFACE = "org_kde_kwin_fake_input"
NEEDED_VERSION = 6  # the first version that can type any character, on any keyboard layout
KEY_VERSION = 4  # the first version that can press a key by its place on the keyboard
ENTER = 0xFF0D
CONTROL = 0xFFE3
KEY_HOLD = 0.004  # some apps miss a key that is let go at once
KEY_DELAY = 0.01  # and some drop letters that arrive faster
WARM_UP = 0.2  # a window needs a moment to notice the new keyboard, and drops what comes before that
SHIFT = 0xFFE1

# Object numbers this client picks, and the request numbers from the protocol definition.
# Wayland insists that new numbers are used in order.
DISPLAY, REGISTRY, FIRST_CALLBACK, FAKE_INPUT, NEXT_CALLBACK = 1, 2, 3, 4, 5
SYNC, GET_REGISTRY, BIND, AUTHENTICATE, KEY, KEYSYM = 0, 1, 0, 0, 10, 12


class CannotType(RuntimeError):
    pass


def _string(text: str) -> bytes:
    data = text.encode() + b"\0"
    return struct.pack("=I", len(data)) + data + b"\0" * (-len(data) % 4)


def keysym(char: str) -> int:
    code = ord(char)
    return code if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF else 0x01000000 | code


class Keyboard:
    def __init__(self, needed: int = NEEDED_VERSION) -> None:
        display = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
        path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), display)
        self.next_callback = FIRST_CALLBACK
        self.globals: dict[str, tuple[int, int]] = {}
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.settimeout(5)
        try:
            self.socket.connect(path)
            self._send(DISPLAY, GET_REGISTRY, struct.pack("=I", REGISTRY))
            self._wait()
            self.next_callback = NEXT_CALLBACK
            number, version = self.globals.get(INTERFACE, (0, 0))
            if version < needed:
                raise CannotType("Typing needs KDE Plasma 6.8 or newer.")
            bind = struct.pack("=I", number) + _string(INTERFACE) + struct.pack("=II", needed, FAKE_INPUT)
            self._send(REGISTRY, BIND, bind)
            self._send(FAKE_INPUT, AUTHENTICATE, _string("Jarvis") + _string("Type what you say"))
            self._wait()
        except OSError as error:
            self.socket.close()
            raise CannotType("I couldn't reach the desktop to type.") from error
        except CannotType:
            self.socket.close()
            raise

    def __enter__(self) -> "Keyboard":
        return self

    def __exit__(self, *_: object) -> None:
        self.socket.close()

    def hold(self, symbol: int, down: bool) -> None:
        self._send(FAKE_INPUT, KEYSYM, struct.pack("=II", symbol, down))

    def hold_key(self, code: int, down: bool) -> None:
        self._send(FAKE_INPUT, KEY, struct.pack("=II", code, down))

    def press(self, symbol: int) -> None:
        self.hold(symbol, True)
        time.sleep(KEY_HOLD)
        self.hold(symbol, False)
        time.sleep(KEY_DELAY)

    def write(self, text: str) -> None:
        for char in text:
            if char.isprintable():
                self.press(keysym(char))

    def warm_up(self) -> None:
        """Press Shift, which types nothing, so the window is ready for the first letter."""
        self.press(SHIFT)
        self.finish()
        time.sleep(WARM_UP)

    def finish(self) -> None:
        """Wait until KWin has handled every key; closing earlier could lose some."""
        try:
            self._wait()
        except OSError as error:
            raise CannotType("The desktop stopped answering while I was typing.") from error

    def _send(self, target: int, request: int, body: bytes) -> None:
        self.socket.sendall(struct.pack("=II", target, (8 + len(body)) << 16 | request) + body)

    def _read(self, size: int) -> bytes:
        data = b""
        while len(data) < size:
            if not (part := self.socket.recv(size - len(data))):
                raise ConnectionError("KWin closed the connection")
            data += part
        return data

    def _wait(self) -> None:
        callback, self.next_callback = self.next_callback, self.next_callback + 1
        self._send(DISPLAY, SYNC, struct.pack("=I", callback))
        while True:
            sender, header = struct.unpack("=II", self._read(8))
            body, event = self._read((header >> 16) - 8), header & 0xFFFF
            if sender == callback:
                return
            if sender == DISPLAY and event == 0:
                raise CannotType("The desktop refused to let me type.")
            if sender == REGISTRY and event == 0:
                number, length = struct.unpack_from("=II", body)
                name = body[8 : 8 + length - 1].decode()
                self.globals[name] = (number, struct.unpack("=I", body[-4:])[0])


if WINDOWS:
    from .windows.keyboard import Keyboard  # noqa: F811

# Key numbers from Linux's input-event-codes.h.
KEYS = {
    **{f"f{n}": 58 + n for n in range(1, 11)}, "f11": 87, "f12": 88, **{f"f{n}": 170 + n for n in range(13, 25)},
    **{letter: 16 + i for i, letter in enumerate("qwertyuiop")},
    **{letter: 30 + i for i, letter in enumerate("asdfghjkl")},
    **{letter: 44 + i for i, letter in enumerate("zxcvbnm")},
    **{digit: 2 + i for i, digit in enumerate("1234567890")},
    "home": 102, "end": 107, "pageup": 104, "pagedown": 109, "insert": 110, "escape": 1, "up": 103, "down": 108, "left": 105, "right": 106, "delete": 111, "pause": 119, "print": 99,
    "scrolllock": 70, "backspace": 14, "tab": 15, "space": 57, "-": 12, "=": 13, "[": 26, "]": 27, "\\": 43, "`": 41,
}  # fmt: skip
MODIFIERS = {"ctrl": 29, "control": 29, "shift": 42, "alt": 56, "super": 125, "meta": 125, "win": 125}


def parse_shortcut(shortcut: str) -> list[int]:
    """The key numbers of a shortcut such as "F8" or "Ctrl+Shift+F9", in the order to press them."""
    *held, key = shortcut.lower().replace(" ", "").split("+")
    if key not in KEYS or any(name not in MODIFIERS for name in held):
        raise CannotType(f'I don\'t know the key "{shortcut}". Use something like F8 or Alt+F10.')
    return [*(MODIFIERS[name] for name in held), KEYS[key]]


def press_shortcut(shortcut: str) -> None:
    """Press a shortcut the way a real keyboard does, so programs in the background notice it too."""
    codes = parse_shortcut(shortcut)
    with Keyboard(KEY_VERSION) as keyboard:
        for code in codes:
            keyboard.hold_key(code, True)
        keyboard.finish()
        time.sleep(0.05)
        for code in reversed(codes):
            keyboard.hold_key(code, False)
        keyboard.finish()


def type_text(text: str, enter: bool = False) -> None:
    with Keyboard() as keyboard:
        keyboard.warm_up()
        keyboard.write(text)
        if enter:
            keyboard.press(ENTER)
        keyboard.finish()


def press_with_control(key: str) -> None:
    """Ctrl and a letter, for the window in use."""
    with Keyboard() as keyboard:
        keyboard.warm_up()
        keyboard.hold(CONTROL, True)
        keyboard.press(keysym(key))
        keyboard.hold(CONTROL, False)
        keyboard.finish()


def find_text(text: str, key: str = "f") -> None:
    """Use the active app's own search: Ctrl and a key, the words, Enter."""
    with Keyboard() as keyboard:
        keyboard.warm_up()
        keyboard.hold(CONTROL, True)
        keyboard.press(keysym(key))
        keyboard.hold(CONTROL, False)
        keyboard.finish()
        time.sleep(0.4)  # let the search box open
        keyboard.write(text)
        keyboard.finish()
        time.sleep(0.4)  # let the results appear
        keyboard.press(ENTER)
        keyboard.finish()
