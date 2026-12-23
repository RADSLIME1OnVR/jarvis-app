import json
import stat
from types import SimpleNamespace

import pytest

from jarvis import main, screen


@pytest.fixture
def panel(tmp_path, monkeypatch):
    qml = tmp_path / "qml"
    qml.write_text("#!/bin/sh\nexec sleep 20\n")
    qml.chmod(stat.S_IRWXU)
    monkeypatch.setattr(screen, "NEWS", tmp_path / "news")
    monkeypatch.setattr(screen, "_qml", lambda: str(qml))
    made = screen.Screen()
    yield made
    made.stop()


def news():
    return json.loads(screen.NEWS.read_text())


def test_follows_a_command_and_keeps_it_private(panel):
    assert panel.answer("Hi.") is False
    assert panel.start("top left") == "" and panel.program.args[-3:-1] == ["top left", "tenna"]
    panel.listening()
    assert news()["mode"] == "listening"
    panel.heard("Jarvis, open Discord")
    assert news()["mode"] == "thinking" and news()["heard"] == "Jarvis, open Discord"
    assert panel.answer("Opening Discord.") and news()["reply"] == "Opening Discord."
    panel.listening()
    assert news()["reply"] == "Opening Discord."  # still readable while he waits for a reply
    assert screen.NEWS.stat().st_mode & 0o077 == 0
    panel.stop()
    assert not panel.on() and not screen.NEWS.exists()


def test_comes_back_after_a_crash_but_not_after_it_was_turned_off(panel):
    panel.start()
    panel.program.kill()
    panel.program.wait()
    panel.listening()
    assert panel.on()
    panel.stop()
    panel.listening()
    assert not panel.on()


def test_explains_what_is_missing(panel, monkeypatch, tmp_path):
    (tmp_path / "qml").write_text("#!/bin/sh\necho no layershell >&2\nexit 2\n")
    assert "pacman" in panel.start() and not panel.on()
    monkeypatch.setattr(screen, "_qml", lambda: None)
    assert "pacman" in panel.start()


def test_popups_go_to_the_panel_while_it_is_on(panel, monkeypatch):
    shown = []
    monkeypatch.setattr(main, "panel", panel)
    monkeypatch.setattr(main.shutil, "which", lambda name: "notify-send")
    monkeypatch.setattr(main.subprocess, "run", lambda command, **_: shown.append(command[-1]))
    main.say("one")
    panel.program = SimpleNamespace(poll=lambda: None, terminate=lambda: None, wait=lambda: None)
    main.say("two")
    assert shown == ["one"] and news()["reply"] == "two"


@pytest.mark.parametrize(
    "said, wanted",
    [
        ("Jarvis, turn on your screen.", True),
        ("Jarvis, turn your screen off", False),
        ("Jarvis, show me your HUD", True),
        ("Jarvis, hide the display", False),
        ("Jarvis, what's on my screen?", None),
        ("Jarvis, take a picture of my screen", None),
        ("Jarvis, open Steam", None),
    ],
)
def test_turns_on_and_off_by_voice(said, wanted):
    assert screen.requested(said) is wanted


def test_hides_himself_for_a_picture_of_the_screen(monkeypatch, tmp_path):
    monkeypatch.setattr(screen, "NEWS", tmp_path / "news")
    monkeypatch.setattr(screen, "HIDES", 0)
    panel = screen.Screen()
    with panel.aside():  # nothing to hide
        assert not (tmp_path / "news").exists()
    monkeypatch.setattr(panel, "on", lambda: True)
    panel.heard("what is this")
    with panel.aside():
        assert json.loads((tmp_path / "news").read_text())["mode"] == "off"
    now = json.loads((tmp_path / "news").read_text())
    assert (now["mode"], now["heard"]) == ("thinking", "what is this")
