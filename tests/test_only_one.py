"""Two Jarvises at once would both answer."""

import subprocess
import sys

import pytest

from jarvis import main, mute

HOLD = "import sys; from pathlib import Path; from jarvis import mute; mute.LOCK = Path(sys.argv[1]); print(mute.only_one(), flush=True); sys.stdin.read()"


@pytest.fixture
def place(tmp_path, monkeypatch):
    monkeypatch.setattr(mute, "LOCK", tmp_path / "jarvis.lock")
    monkeypatch.setattr(mute, "_lock", None)
    yield tmp_path / "jarvis.lock"
    if mute._lock:
        mute._lock.close()


def hold(place):
    other = subprocess.Popen([sys.executable, "-c", HOLD, str(place)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert other.stdout.readline() == "True\n"
    return other


def test_a_second_one_waits_for_the_first_to_end(place):
    other = hold(place)
    assert not mute.only_one()
    other.kill()  # also after a crash
    other.communicate()
    assert mute.only_one()
    assert mute.only_one()  # it is still this one


def test_nothing_starts_next_to_one_that_is_still_loading(place, monkeypatch, capsys):
    monkeypatch.setattr(main, "switch_running", lambda mode: False)
    other = hold(place)
    assert not main.alone("normal", patience=0.3)
    assert "still starting up" in capsys.readouterr().out
    other.communicate("")
    assert main.alone("normal")


def test_the_loaded_one_gets_the_mode(place, monkeypatch):
    asked = []
    monkeypatch.setattr(main, "switch_running", lambda mode: bool(asked.append(mode) or len(asked) > 1))
    other = hold(place)
    assert not main.alone("gaming")
    assert asked == ["gaming", "gaming"]
    other.communicate("")
