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


@pytest.mark.parametrize(
    "said, change",
    [
        ("Jarvis, make yourself smaller", ("size", "0.80")), ("Jarvis, make the chat bar a lot bigger", ("size", "1.30")), ("Jarvis, make the chat bar huge", ("size", "1.50")),
        ("Jarvis, make yourself normal size again", ("size", "1.00")), ("Jarvis, move the chat bar to the top left", ("place", "top left")), ("Jarvis, move yourself to the bottom of the screen", ("place", "bottom")),
        ("Jarvis, put the chat bar in the bottom right corner", ("place", "bottom right")), ("Jarvis, move Discord to the left", None), ("Jarvis, make the text bigger", None), ("Jarvis, get bigger speakers", None),
    ],
)  # fmt: skip
def test_moves_and_resizes_by_voice(said, change):
    assert screen.arranged(said) == change


def test_any_size_and_spot(panel):
    assert panel.start("30% 10%", size=9) == "" and panel.program.args[-5] == "1.50" and panel.program.args[-3] == "30% 10%"
    first = panel.program
    assert panel.start("30% 10%", size=1.5) == "" and panel.program is first
    assert panel.start("somewhere", size="big") == "" and panel.program.args[-5] == "1.00" and panel.program.args[-3] == "bottom"


def test_the_x_on_the_chat_bar_closes_him(monkeypatch, tmp_path):
    """It ends the panel with its own number. Any other end, such as KDE restarting, must not turn him off."""
    import sys
    import threading

    from jarvis import screen

    for number, closes in ((screen.CLOSED, True), (0, False), (1, False)):
        panel, clicked = screen.Screen(), threading.Event()
        panel.closed = clicked.set
        started = screen.queue.Queue()
        thread = threading.Thread(target=panel._run, args=([sys.executable, "-c", f"import time; time.sleep(0.2); raise SystemExit({number})"], started))
        thread.start()
        panel.program, panel.place = started.get(), "bottom"
        thread.join(5)
        assert clicked.is_set() is closes and (panel.place == "") is closes


def test_the_panel_outlives_the_thread_that_started_it(monkeypatch, tmp_path):
    """setpriv ends it with the thread that made it, and after a move that thread is over right away."""
    import shutil
    import threading
    import time

    from jarvis import screen

    if not shutil.which("setpriv"):
        return
    fake = tmp_path / "qml6"
    fake.write_text("#!/bin/sh\nexec sleep 20\n")
    fake.chmod(0o755)
    monkeypatch.setattr(screen, "_qml", lambda: str(fake))
    monkeypatch.setattr(screen, "NEWS", tmp_path / "news")
    panel = screen.Screen()
    thread = threading.Thread(target=panel.start)
    thread.start()
    thread.join()
    time.sleep(0.3)
    assert panel.on()
    panel.stop()


def test_closing_everything_also_closes_the_window(monkeypatch, tmp_path):
    from jarvis import background

    monkeypatch.setattr(background, "CLOSED", tmp_path / "closed")
    stopped = []
    monkeypatch.setattr(background, "stop", lambda: stopped.append(True))
    assert not background.closed_since(0)
    background.close_all()
    assert stopped and background.closed_since(0) and not background.closed_since(9e12)
