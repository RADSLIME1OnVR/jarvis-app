from pathlib import Path
from types import SimpleNamespace

import pytest

from jarvis import controls
from jarvis.apps import DEFAULT_ALIASES, App

APPS = [App(n, Path(f"{n}.desktop")) for n in ("Vesktop", "Firefox", "Spotify")]


@pytest.fixture
def done(monkeypatch):
    log = []

    def run(command, **options):
        log.append(" ".join(command[1:]))
        return SimpleNamespace(stdout="Volume: front-left: 32768 /  50% / -18 dB")

    monkeypatch.setattr(controls.subprocess, "run", run)
    monkeypatch.setattr(controls, "media", lambda method, words: log.append(method))
    monkeypatch.setattr(controls, "switch_to", lambda *names: log.append(f"go to {names[0]}") or True)
    monkeypatch.setattr(controls, "ask_kwin", lambda code: log.append(code) or "ok")
    return log


@pytest.mark.parametrize(
    "said, last",
    [
        ("volume up", "set-sink-volume @DEFAULT_SINK@ 60%"),
        ("turn the volume down by 20%", "set-sink-volume @DEFAULT_SINK@ 30%"),
        ("turn down the music", "set-sink-volume @DEFAULT_SINK@ 40%"),
        ("turn it up a bit", "set-sink-volume @DEFAULT_SINK@ 60%"),
        ("volume up by 90", "set-sink-volume @DEFAULT_SINK@ 100%"),
        ("Set the volume to 40%.", "set-sink-volume @DEFAULT_SINK@ 40%"),
        ("volume thirty percent", "set-sink-volume @DEFAULT_SINK@ 30%"),
        ("mute the sound", "set-sink-mute @DEFAULT_SINK@ 1"),
        ("unmute the sound", "set-sink-mute @DEFAULT_SINK@ 0"),
        ("pause the music", "Pause"),
        ("resume", "Play"),
        ("skip this song", "Next"),
        ("previous song", "Previous"),
        ("close Discord", "closeWindow"),
        ("close this window", "closeWindow"),
        ("minimize it", "minimized = true"),
        ("maximise Firefox", "setMaximize"),
        ("full screen this", "fullScreen"),
        ("move Discord to the left", "TileLeft"),
        ("snap this to the right half", "TileRight"),
        ("next desktop", "slotSwitchDesktopNext"),
        ("show me the desktop", "slotToggleShowDesktop"),
    ],
)
def test_does_what_was_asked(done, said, last):
    controls.control(said, APPS, DEFAULT_ALIASES)()
    assert last in done[-1]


@pytest.mark.parametrize(
    "said",
    ["close", "close the door", "mute", "play music", "pause for a second and think", "what is the volume of a sphere", "move on", "open the desktop folder",
     "skip to the good part", "set a timer to 40", "music", "is it left or right", "put this in a folder"],
)
def test_leaves_other_things_alone(said):
    assert controls.control(said, APPS, DEFAULT_ALIASES) is None


def test_closing_an_app_never_touches_another_window(done):
    controls.control("close Discord", APPS, DEFAULT_ALIASES)()
    assert "'vesktop'" in done[-1] and done[-2] == "go to Vesktop"
