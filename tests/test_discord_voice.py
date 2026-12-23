import socket
import threading

import pytest

from jarvis.controls import control


@pytest.fixture
def vesktop(tmp_path, monkeypatch):
    """A pretend Vesktop that takes commands the way version 1.7 does."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    heard = []
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "vesktop.sock"))
    server.listen()

    def answer():
        while True:
            try:
                client, _ = server.accept()
            except OSError:
                return
            heard.append(client.recv(100).decode())
            client.sendall(b"ok\n")
            client.close()

    threading.Thread(target=answer, daemon=True).start()
    yield heard
    server.close()


@pytest.mark.parametrize(
    "said, action",
    [
        ("mute me on Discord", "toggleMute"),
        ("mute my mic", "toggleMute"),
        ("Unmute my microphone in Discord.", "toggleMute"),
        ("mute Discord", "toggleMute"),
        ("un-mute me", "toggleMute"),
        ("deafen me", "toggleDeafen"),
        ("undeafen me on Discord", "toggleDeafen"),
        ("deafen", "toggleDeafen"),
    ],
)
def test_presses_the_right_button(vesktop, said, action):
    assert control(said, [], {})().text.startswith("Pressed")
    assert vesktop == [f"run-shortcut {action}\n"]


def test_says_that_it_only_flips_the_button(vesktop):
    assert control("mute me", [], {})().text == "Pressed mute on Discord. If you were already muted, you're unmuted now."
    assert control("undeafen me", [], {})().text == "Pressed deafen on Discord. If you were already undeafened, you're deafened now."


@pytest.mark.parametrize("said", ["mute the sound", "mute yourself", "mute", "unmute the volume", "mute Spotify", "defend", "why am I deaf"])
def test_other_mutes_stay_away_from_discord(vesktop, monkeypatch, said):
    from jarvis import controls

    monkeypatch.setattr(controls, "mute_sound", lambda mute: None)
    if action := control(said, [], {}):
        action()
    assert vesktop == []


def test_explains_when_vesktop_is_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert "1.7" in control("mute me", [], {})().text
