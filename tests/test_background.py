"""Running without the window."""

from types import SimpleNamespace

import pytest

from jarvis import background, main, tray
from jarvis.app import places
from jarvis.commands import Reply


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A PC with systemd that writes down what it was asked."""
    asked = []
    monkeypatch.setattr(background, "FILE", tmp_path / "units" / "jarvis.service")
    monkeypatch.setattr(background, "KNOWN", tmp_path / "known")
    monkeypatch.setattr(background, "KEEPER", tmp_path / "keeper")
    monkeypatch.setattr(background, "OUTPUT", tmp_path / "output.log")
    monkeypatch.setattr(background, "WINDOWS", False)
    monkeypatch.setattr(background, "MINE", False)
    monkeypatch.setattr(background, "_systemctl", lambda *words: asked.append(words[0]) or True)
    monkeypatch.setattr(background.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(background.mute, "stop_running", lambda: False)
    monkeypatch.setattr(places, "AUTOSTART", tmp_path / "autostart" / "jarvis.desktop")
    return asked


def test_the_first_start_also_starts_him_with_the_pc(pc):
    assert background.start() is None
    assert "enable" in pc and "start" in pc
    text = background.FILE.read_text()
    assert '"listen"' in text and "Restart=on-failure" in text and "KillMode=process" in text  # his apps stay open
    background.start_with_pc(False)
    pc.clear()
    background.start()
    assert "enable" not in pc and "start" in pc  # a no stays a no


def test_takes_over_from_the_old_entry(pc):
    assert not background.adopt()
    places.start_with_pc(True)
    assert background.adopt() and not places.starts_with_pc() and "enable" in pc


def test_a_path_with_odd_signs(pc, monkeypatch):
    monkeypatch.setattr(places, "command", lambda *words: ["/home/a b/100%/$x", *words])
    assert 'ExecStart="/home/a b/100%%/$$x" "listen"' in background.unit()


@pytest.mark.parametrize("ends, times", [([1, 1, 0], 3), ([0], 1), ([1] * 9, 5)])
def test_starts_him_again_only_after_a_crash(pc, monkeypatch, ends, times):
    started = []

    def popen(*_, **how):
        started.append(how["env"][background.MARK])
        return SimpleNamespace(wait=lambda: ends[len(started) - 1], terminate=lambda: None)

    monkeypatch.setattr(background.subprocess, "Popen", popen)
    monkeypatch.setattr(background.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(background.signal, "signal", lambda *_: None)
    try:
        background.keep()
    except SystemExit as error:
        assert "several times" in str(error)
    assert started == ["1"] * times


@pytest.mark.parametrize("asked, reply, how_much", [
    ("Jarvis, open Discord", Reply("Opening Discord."), main.DONE), ("Jarvis, open Discrod", Reply("I couldn't find an app called discrod."), main.ANSWER),
    ("Jarvis, how tall is it?", Reply("Two meters."), main.ANSWER), ("Jarvis, shut down the PC", Reply("Should I really shut down the PC?"), main.ALERT),
])  # fmt: skip
def test_how_much_a_message_matters(asked, reply, how_much):
    main.ask.forget()
    assert main.matter_of(asked, reply) == how_much


@pytest.mark.parametrize("setting, shown", [("always", [0, 1, 2]), ("less", [1, 2]), ("rarely", [2]), ("never", []), ("something", [1, 2])])
def test_how_often_he_pops_up(monkeypatch, setting, shown):
    monkeypatch.setattr(main, "load_config", lambda: {"screen": {"popups": setting}})
    assert [m for m in (0, 1, 2) if main.pops_up(m)] == shown


def test_the_picture_next_to_the_clock():
    on, muted = tray.properties({}), tray.properties({"muted": True})
    assert len(on["IconPixmap"][1][0][2]) == tray.SIZE**2 * 4 and on["IconPixmap"] != muted["IconPixmap"] and muted["ToolTip"][1][3] == "Muted"


def test_the_tray_during_a_voice_check(monkeypatch, tmp_path):
    from jarvis import mute

    monkeypatch.setattr(mute, "LESSON", tmp_path / "lesson")
    monkeypatch.setattr(mute, "alive", lambda pid: pid == 7)
    assert not mute.lesson()
    mute.LESSON.write_text("8")  # that check ended without tidying up
    assert not mute.lesson()
    mute.LESSON.write_text("7")
    assert mute.lesson()
    during = tray.properties({"lesson": True})
    assert during["ToolTip"][1][3] == "Learning your voice" and during["IconPixmap"] == tray.properties({})["IconPixmap"]
