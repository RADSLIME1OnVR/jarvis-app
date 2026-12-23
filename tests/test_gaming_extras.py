import os
import stat
from pathlib import Path

import pytest

from jarvis import captures, games, playtime
from jarvis.commands import is_clip
from jarvis.controls import control


@pytest.fixture
def home(tmp_path, monkeypatch):
    tools = tmp_path / "bin"
    tools.mkdir()
    scripts = {
        "spectacle": '#!/bin/sh\nfor f; do :; done\necho "$@" > "$(dirname "$0")/asked"; echo png > "$f"\n',
        "gpu-screen-recorder": '#!/bin/bash\necho "$@" > "$(dirname "$0")/asked"\nfor f; do :; done\ntrap \'echo video > "$f"; exit 0\' INT\nwhile :; do sleep 0.05; done\n',
        "xdg-user-dir": '#!/bin/sh\necho "$HOME"\n',
    }
    for name, script in scripts.items():
        (tools / name).write_text(script)
        (tools / name).chmod(stat.S_IRWXU)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(captures, "STATE", tmp_path / "recording")
    monkeypatch.setattr(games, "_now", "Half-Life 2")
    return tmp_path


def asked(home):
    return (home / "bin" / "asked").read_text()


def test_screenshots_go_in_a_folder_for_the_game(home):
    assert "Half-Life 2" in control("take a screenshot", [], {})().text
    assert len(list((home / "Pictures/Screenshots/Half-Life 2").glob("*.png"))) == 1 and "--fullscreen" in asked(home)
    control("screenshot this window", [], {})()
    assert "--activewindow" in asked(home)


def test_records_until_told_to_stop(home):
    assert control("stop recording", [], {})().text == "I'm not recording."
    assert "Recording with your microphone" in control("start recording with my mic", [], {})().text
    assert "default_output|default_input" in asked(home)
    assert "already" in control("start recording", [], {})().text
    assert "Saved" in control("stop recording", [], {})().text
    assert (next((home / "Videos/Recordings/Half-Life 2").glob("*.mp4"))).read_text() == "video\n"


def test_explains_a_missing_recorder(home):
    (home / "bin" / "gpu-screen-recorder").unlink()
    assert "pacman -S gpu-screen-recorder" in control("record my screen", [], {})().text


@pytest.mark.parametrize("said", ["record a clip", "what is a screenshot", "stop", "record store day", "start recording software"])
def test_other_sentences_do_not_record(said):
    assert captures.capture(said) is None


def test_clips_still_clip():
    assert is_clip("Jarvis, record a clip") and is_clip("Jarvis, clip that")


CONFIG = """"UserLocalConfigStore"
{ "friends" { "name" "a \\"b\\" {" }
  "Software" { "Valve" { "Steam" { "apps" {
    "105600" { "LastPlayed" "1" "Playtime2wks" "90" "Playtime" "7530" }
    "322170" { "Playtime" "61" }
    "999" { "Playtime" "99999" }
    "5" { "cloud" { "x" "1" } }
} } } } }
"""


@pytest.fixture
def steam(tmp_path, monkeypatch):
    file = tmp_path / ".local/share/Steam/userdata/1/config/localconfig.vdf"
    file.parent.mkdir(parents=True)
    file.write_text(CONFIG)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(playtime, "installed_games", lambda: {"Terraria": "105600", "Geometry Dash": "322170", "Portal 2": "620"})


@pytest.mark.parametrize(
    "said, words",
    [
        ("how long have i played terraria", "Terraria for 125 hours, 1 hour and 30 minutes of that"),
        ("how many hours do i have in geometry dash", "1 hour and 1 minute"),
        ("what is my playtime in portal two", "any time for Portal 2"),
        ("how many hours do i have on fortnite", "can't find fortnite"),
        ("whats my most played game", "Terraria with 125 hours, Geometry Dash with"),
        ("what have i played lately", "two weeks: Terraria with 1 hour and 30 minutes."),
    ],
)
def test_playtime(steam, said, words):
    assert words in playtime.handle_playtime(said).text


def test_guitar_is_not_a_steam_game(steam):
    assert playtime.handle_playtime("how long have i played guitar") is None


def test_time_in_the_running_game(monkeypatch):
    monkeypatch.setattr(games, "_now", "Terraria")
    monkeypatch.setattr(games, "since", playtime.time.monotonic() - 45 * 60)
    assert "Terraria for 45 minutes" in playtime.handle_playtime("how long have i been playing").text
