import socket
import struct
import threading

import pytest

from jarvis.commands import handle, text_to_type
from jarvis.typing import INTERFACE, CannotType, _string, keysym, type_text


@pytest.mark.parametrize(
    "said, expected",
    [
        ("Hey Jarvis, type hello everyone.", ("hello everyone", False)),
        ("Hey Jarvis. Type, How are you?", ("How are you?", False)),
        ("Hey Jarvis, type good game and press enter.", ("good game", True)),
        ("Hey Jarvis, can you write open the door!", ("open the door!", False)),
        ("Jarvis, say GG in chat and send it.", ("GG", True)),
        ("Jarvis, say good game in the chat.", ("good game", False)),
        ("Jarvis, type on my way and send it.", ("on my way", True)),
        ("Jarvis, say something nice", None),
        ("Hey Jarvis, press enter.", ("", True)),
        ("Hey Jarvis, type I\u2019m Jarvis.", ("I'm Jarvis", False)),
        ("Hey Jarvis, open Typewriter.", None),
        ("Hey Jarvis, what type of music is this?", None),
    ],
)
def test_understands_typing(said, expected):
    assert text_to_type(said) == expected


def test_says_why_it_cannot_type():
    def refuse(text, enter):
        raise CannotType("Typing needs KDE Plasma 6.8 or newer.")

    reply = handle("type hello", [], {}, lambda a, new: False, refuse, refuse)
    assert reply.important and "6.8" in reply.text


def fake_kwin(path, version, keys):
    """Answer like KWin and note each key symbol that is pressed."""
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(1)

    def message(target, event, body):
        return struct.pack("=II", target, (8 + len(body)) << 16 | event) + body

    def serve():
        client, _ = server.accept()
        with client, client.makefile("rb") as stream:
            while header := stream.read(8):
                target, rest = struct.unpack("=II", header)
                body, request = stream.read((rest >> 16) - 8), rest & 0xFFFF
                if (target, request) == (1, 1):
                    client.sendall(message(2, 0, struct.pack("=I", 7) + _string(INTERFACE) + struct.pack("=I", version)))
                elif (target, request) == (1, 0):
                    client.sendall(message(struct.unpack("=I", body)[0], 0, struct.pack("=I", 0)))
                elif (target, request) == (4, 12):
                    symbol, state = struct.unpack("=II", body)
                    if state:
                        keys.append(symbol)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return thread


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-test")
    return tmp_path / "wayland-test"


def test_sends_every_character_then_enter(desktop):
    keys = []
    thread = fake_kwin(desktop, 6, keys)
    type_text("Hi é €\n", enter=True)
    thread.join(2)
    assert keys == [0xFFE1, ord("H"), ord("i"), 0x20, 0xE9, 0x20, 0x010020AC, 0xFF0D]


def test_older_plasma_gives_a_clear_message(desktop):
    fake_kwin(desktop, 4, [])
    with pytest.raises(CannotType, match="6.8"):
        type_text("hi")


def test_no_desktop_gives_a_clear_message(desktop):
    with pytest.raises(CannotType, match="couldn't reach"):
        type_text("hi")


def test_keysym_uses_unicode_range_beyond_latin1():
    assert keysym("ж") == 0x01000436
