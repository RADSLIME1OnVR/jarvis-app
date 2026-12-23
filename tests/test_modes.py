import os
import subprocess
import sys

import pytest

from jarvis.brain import Brain
from jarvis.games import ALWAYS_IGNORE, running_game
from jarvis.modes import GAMING, NORMAL, requested_mode
from jarvis.process import parse_cores


@pytest.mark.parametrize(
    "said, mode",
    [
        ("Jarvis, gaming mode.", GAMING),
        ("Jarvis, switch to gaming mode", GAMING),
        ("Jarvis, turn on game mode", GAMING),
        ("Jarvis, go back to normal mode", None),
        ("Jarvis, normal mode", NORMAL),
        ("Jarvis, turn off gaming mode", NORMAL),
        ("Gaming Jarvis.", GAMING),
        ("Jarvis, switch to gaming Jarvis", GAMING),
        ("Normal Jarvis", NORMAL),
        ("Hey Jarvis", None),
        ("Jarvis, open a gaming video", None),
        ("Jarvis, what is gaming mode?", None),
    ],
)
def test_switching_modes(said, mode):
    if "back" in said:
        mode = NORMAL
    assert requested_mode(said) is mode


def test_reads_core_lists():
    assert parse_cores("16-19,22\n") == {16, 17, 18, 19, 22} and parse_cores("") == set()


def test_opened_apps_may_use_every_core(tmp_path):
    out = tmp_path / "cores"
    code = f"""
import os, time
from jarvis import process
os.sched_setaffinity(0, {{min(process.ALL_CORES)}})
process.open_detached([{sys.executable!r}, "-c", "import os; open({str(out)!r}, 'w').write(str(len(os.sched_getaffinity(0))))"])
time.sleep(1)
"""
    subprocess.run([sys.executable, "-c", code], check=True)
    assert out.read_text() == str(len(os.sched_getaffinity(0)))


NAMES = {"620": "Portal 2", "3419430": "Bongo Cat"}
STEAM = "/home/a/.local/share/Steam/ubuntu12_32/reaper SteamLaunch AppId={} -- /home/a/game"
LUNAR = "/home/a/.lunarclient/jre/bin/java -cp genesis.jar com.moonsworth.lunar.genesis.Genesis --version 1.8.9"


@pytest.mark.parametrize(
    "commands, game",
    [
        ([STEAM.format(620)], "Portal 2"),
        ([STEAM.format(3419430)], None),
        ([STEAM.format(3419430), STEAM.format(620)], "Portal 2"),
        ([STEAM.format(99)], "a Steam game"),
        ([LUNAR], "Minecraft"),
        (["/opt/Lunar Client/lunarclient --type=renderer", "/usr/bin/steam -silent", "nano .minecraft/options.txt"], None),
        (["/usr/bin/java -jar idea.jar"], None),
    ],
)
def test_notices_games_but_not_bongo_cat(commands, game):
    assert running_game(commands, NAMES, ALWAYS_IGNORE) == game


def test_more_games_can_be_ignored():
    assert running_game([STEAM.format(620)], NAMES, ["portal 2"]) is None


def test_the_card_belongs_to_the_game():
    for settings, card in (({}, [True, False, True]), ({"graphics_card_in_games": True}, [True, True, True]), ({"graphics_card": False, "graphics_card_in_games": True}, [False] * 3)):
        brain, used = Brain("test", settings), []
        for mode in (NORMAL, GAMING, NORMAL):
            brain.follow(mode)
            assert mode is NORMAL or brain.keep_loaded == ("0s" if card[1] else "10m")
            used.append(brain.options.get("num_gpu") != 0)
        assert used == card


def test_brain_follows_the_mode(monkeypatch):
    monkeypatch.setattr("jarvis.brain.PROCESSOR_THREADS", 8)  # never all of the processor
    brain = Brain("test", {"keep_loaded": "9m", "graphics_card_in_games": True})
    brain.follow(GAMING)
    assert (brain.keep_loaded, brain.options["num_thread"]) == ("0s", 4)
    brain.follow(NORMAL)
    assert brain.keep_loaded == "9m" and brain.options["num_thread"] == 8
