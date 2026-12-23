"""Type text into the window you are using."""

import time

from ..typing import CONTROL, ENTER, KEY_DELAY, KEY_HOLD, KEY_VERSION, SHIFT, WARM_UP, CannotType, keysym
from . import api

# Most of Linux's key numbers are the same as the ones a PC keyboard sends. These are the others.
SCANS = {102: 0x47, 107: 0x4F, 104: 0x49, 109: 0x51, 110: 0x52, 111: 0x53, 103: 0x48, 108: 0x50, 105: 0x4B, 106: 0x4D, 99: 0x37, 125: 0x5B}
SCANS_PLAIN = {183 + n: 0x64 + n for n in range(11)} | {194: 0x76}  # F13 to F24
SPECIAL = {ENTER: api.VK["enter"], CONTROL: api.VK["ctrl"], SHIFT: api.VK["shift"]}
PAUSE = 119


class Keyboard:
    """Works like the one for Linux."""

    def __init__(self, needed: int = KEY_VERSION) -> None:
        self.shortcut = False  # while Ctrl is down, letters have to be real keys

    def __enter__(self) -> "Keyboard":
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def hold(self, symbol: int, down: bool) -> None:
        up = 0 if down else api.UP
        if symbol in SPECIAL:
            self.shortcut = down if symbol == CONTROL else self.shortcut
            worked = api.send_key(SPECIAL[symbol], flags=up)
        else:
            char = chr(symbol & 0xFFFFFF)
            if self.shortcut:
                worked = api.send_key(ord(char.upper()), flags=up)
            else:
                units = char.encode("utf-16-le")  # an emoji is two of them
                worked = all(api.send_key(scan=int.from_bytes(units[i : i + 2], "little"), flags=api.UNICODE | up) for i in range(0, len(units), 2))
        if not worked:
            raise CannotType("Windows didn't let me type there. I can't type into programs that run as administrator.")

    def hold_key(self, code: int, down: bool) -> None:
        up = 0 if down else api.UP
        if code == PAUSE:
            worked = api.send_key(0x13, flags=up)
        elif code in SCANS:
            worked = api.send_key(scan=SCANS[code], flags=api.SCANCODE | api.EXTENDED | up)
        else:
            worked = api.send_key(scan=SCANS_PLAIN.get(code, code), flags=api.SCANCODE | up)
        if not worked:
            raise CannotType("Windows didn't let me press that key.")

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
        time.sleep(WARM_UP / 2)

    def finish(self) -> None:
        """Windows has already taken every key."""
