import tomllib

import pytest

from jarvis import apps, routines
from jarvis.commands import Reply


@pytest.fixture
def config(tmp_path, monkeypatch):
    file = tmp_path / "config.toml"
    monkeypatch.setattr(routines, "load_config", lambda: apps.load_config(file))
    monkeypatch.setattr(routines.save, "__defaults__", (file,))
    return file


@pytest.mark.parametrize(
    "said, name, steps",
    [
        ("Jarvis, when I say lock in, open Spotify, open Discord and turn on gaming mode.", "lock in", ["open Spotify", "open Discord", "turn on gaming mode"]),
        ("Jarvis, when I say get me ready to play, open Discord and then open Terraria", "get me ready to play", ["open Discord", "open Terraria"]),
        ("Jarvis when I say get me ready to play open Discord", "get me ready to play", ["open Discord"]),
        ("Jarvis, make a routine called movie night that opens Firefox and sets the volume to 60", "movie night", ["open Firefox", "set the volume to 60"]),
        ("Jarvis, when I say good night, tell Robin good night and pause the music", "good night", ["tell Robin good night", "pause the music"]),
        ("Jarvis, when I say hype, open Discord, go to Zorchard and type W Oscar and send it", "hype", ["open Discord and go to Zorchard and type W Oscar and send it"]),
    ],
)
def test_makes_a_routine_by_voice(config, said, name, steps):
    assert "Got it" in routines.handle_routines(said).text
    assert tomllib.loads(config.read_text())["routines"] == {name: steps}
    assert routines.find_routine(f"Jarvis, {name}.")[1] == steps


def test_finds_a_name_that_was_glued_together(config):
    routines.handle_routines("Jarvis, when I say lockin, open Spotify")
    assert routines.find_routine("Jarvis, lock in")


def test_there_is_one_to_start_with_and_it_can_be_replaced_and_deleted(config):
    assert "open Minecraft" in routines.find_routine("Jarvis, get me ready to play!")[1]
    routines.handle_routines("Jarvis, when I say get me ready to play, open Steam")
    routines.handle_routines("Jarvis, when I say get me ready to play, open Terraria")
    assert routines.find_routine("Jarvis, get me ready to play")[1] == ["open Terraria"]
    assert "deleted" in routines.handle_routines("Jarvis, delete the get me ready to play routine").text
    assert routines.find_routine("Jarvis, get me ready to play") is None


def test_keeps_the_rest_of_the_config(config):
    config.write_text('[voice]\nname = "Tony"\n\n[routines]\n"lock in" = [\n  "open Steam",\n  "open Discord",\n]\nother = "open Kate"\n\n[games]\nclip_key = "F9"\n')
    routines.handle_routines("Jarvis, when I say lock in, open Spotify")
    now = tomllib.loads(config.read_text())
    assert now["routines"] == {"lock in": ["open Spotify"], "other": ["open Kate"]} or now["routines"] == {"lock in": ["open Spotify"], "other": "open Kate"}
    assert now["voice"]["name"] == "Tony" and now["games"]["clip_key"] == "F9"
    assert apps.read_config(config)[1] == []


def test_settings_for_one_game(config):
    assert "Terraria starts" in routines.handle_routines("Jarvis, when I play Terraria, set the volume to 40 and open Spotify").text
    routines.handle_routines("Jarvis, when I played Terraria, set the volume to 40 and opened Spotify")  # heard a little wrong
    assert "Terraria closes" in routines.handle_routines("Jarvis, when I close Terraria, set the volume to 70").text
    assert routines.for_game("Terraria", True) == ["set the volume to 40", "open Spotify"]
    assert routines.for_game("Terraria", False) == ["set the volume to 70"]
    assert routines.for_game("Celeste", True) == []
    routines.handle_routines("Jarvis, delete the Terraria settings")
    assert routines.for_game("Terraria", True) == routines.for_game("Terraria", False) == []


@pytest.mark.parametrize("said", ["Jarvis, open Steam", "Jarvis, play", "Jarvis, when is Christmas?", "Jarvis, when I die, say F in chat", "Jarvis, when I was young what was popular?", "Jarvis, create a folder called routine", "Jarvis, delete my notes"])
def test_other_sentences_are_left_alone(config, said):
    assert routines.handle_routines(said) is None and routines.find_routine(said) is None


def test_a_failing_step_does_not_stop_the_rest():
    done = []

    def do(text):
        done.append(text)
        if "bad" in text:
            raise OSError("no")
        return Reply("Fine.", understood="odd" not in text)

    reply = routines.run(["bad", "odd thing", "good"], do)
    assert len(done) == 3 and "didn't work: bad" in reply.text and "don't know how to odd thing" in reply.text and reply.text.endswith("Fine.")
