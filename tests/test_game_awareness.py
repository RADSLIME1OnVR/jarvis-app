import os
import time
from datetime import date, datetime

import pytest

from jarvis import brain, clips, gamefiles, games, load, main, routines, sessions, steam
from jarvis.brain import Brain

OPTIONS = Brain._options  # before the tests replace it
INSTALLED = {"Geometry Dash": "322170", "Terraria": "105600", "Grand Theft Auto V": "271590", "Portal 2": "620"}


@pytest.fixture
def library(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(gamefiles, "installed_games", lambda: INSTALLED)
    monkeypatch.setattr(gamefiles, "game_folders", lambda: {"322170": tmp_path / "steamapps/common/Geometry Dash"})
    monkeypatch.setattr(gamefiles, "show", lambda folder: opened.append(folder.name))
    monkeypatch.setattr(gamefiles, "open_path", opened.append)
    monkeypatch.setattr(gamefiles, "load_aliases", lambda: {"gta 5": ["Grand Theft Auto V"]})
    return opened


@pytest.mark.parametrize(("said", "name"), [
    ("GD", "Geometry Dash"), ("G D", "Geometry Dash"), ("geometry dash", "Geometry Dash"), ("geometri dash", "Geometry Dash"), ("portal two", "Portal 2"),
    ("gta five", "Grand Theft Auto V"), ("geometry", "Geometry Dash"), ("minecraft", "Minecraft"), ("clips", None), ("sound", None), ("my game", None),
])  # fmt: skip
def test_which_game(library, said, name):
    found = gamefiles.find_game(said)
    assert (found and found.name) == name


@pytest.mark.parametrize(("text", "opened"), [
    ("open my GD folder", "Geometry Dash"), ("open the folder of geometry dash", "Geometry Dash"), ("open my geometry dash settings", "steam://gameproperties/322170"),
    ("open the settings for terraria", "steam://gameproperties/105600"), ("open my downloads folder", None), ("open the sound settings", None), ("open settings", None),
])  # fmt: skip
def test_folders_and_settings(library, text, opened):
    reply = gamefiles.handle_game_files(f"Jarvis, {text}")
    assert library == ([opened] if opened else []) and bool(reply) == bool(opened)


def test_this_game(library, monkeypatch):
    monkeypatch.setattr(games, "_now", "Geometry Dash")
    assert gamefiles.handle_game_files("open the game folder").text == "Opening the folder of Geometry Dash."


def test_saves_inside_proton(library, tmp_path):
    saves = tmp_path / "steamapps/compatdata/322170/pfx/drive_c/users/steamuser/AppData/Local/GeometryDash"
    saves.mkdir(parents=True)
    assert gamefiles.save_folder(gamefiles.Game("Geometry Dash", "322170"), tmp_path / "home") == saves
    assert gamefiles.save_folder(gamefiles.Game("Terraria", "105600"), tmp_path / "home") is None


def test_game_folders(tmp_path):
    apps = tmp_path / ".local/share/Steam/steamapps"
    (apps / "common/Geometry Dash").mkdir(parents=True)
    (apps / "appmanifest_322170.acf").write_text('"AppState" { "appid" "322170" "name" "Geometry Dash" "installdir" "Geometry Dash" }')
    assert steam.game_folders(tmp_path) == {"322170": apps / "common/Geometry Dash"}
    assert steam.installed_games(tmp_path) == {"Geometry Dash": "322170"}


@pytest.mark.parametrize(("text", "keys"), [("press H", ["h"]), ("press control and F5", ["ctrl+f5"]), ("press the space bar twice", ["space"] * 2), ("hit the five key", ["5"]), ("press the left arrow", ["left"])])
def test_press(monkeypatch, text, keys):
    pressed = []
    monkeypatch.setattr("jarvis.typing.press_shortcut", pressed.append)
    gamefiles.press(text.lower())()
    assert pressed == keys


@pytest.mark.parametrize("text", ["press enter", "press the attack", "press play", "press conference"])
def test_not_a_key(text):
    assert gamefiles.press(text) is None


def test_own_commands_only_work_in_their_game(library, monkeypatch):
    saved = {}
    monkeypatch.setattr(routines, "save", lambda section, name, steps: saved.update({name: steps}) if section == "game_commands" else None)
    assert "In Geometry Dash" in routines.handle_routines("Jarvis, in GD, when I say practice, press Z").text
    assert saved == {"Geometry Dash: practice": ["press Z"]}
    monkeypatch.setattr(routines, "load_config", lambda: {"game_commands": saved})
    assert routines.find_routine("practice") is None
    monkeypatch.setattr(games, "_now", "Terraria")
    assert routines.find_routine("practice") is None
    monkeypatch.setattr(games, "_now", "Geometry Dash")
    assert routines.find_routine("Jarvis, practice")[1] == ["press Z"]


@pytest.fixture
def videos(monkeypatch, tmp_path):
    now, opened = time.time(), []
    for name, age in (("Medal/Terraria/boss.mp4", 1), ("Medal/Terraria/old.mp4", 40 * 24), ("Medal/Geometry Dash/run.mkv", 26), ("Recordings/Terraria/Terraria 1.mp4", 2), ("Screenshots/Terraria/a.png", 1), ("notes.txt", 1)):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("x")
        os.utime(file, (now - age * 3600,) * 2)
    monkeypatch.setattr(clips, "desktop_folder", lambda kind: tmp_path)
    monkeypatch.setattr(clips, "_folder", lambda kind, name: tmp_path / name)
    monkeypatch.setattr(clips, "load_config", dict)
    monkeypatch.setattr(clips, "show", lambda folder: opened.append(folder.name))
    monkeypatch.setattr(clips, "open_path", lambda file: opened.append(os.path.basename(file)))
    monkeypatch.setattr(clips, "found_last", clips.Found())
    monkeypatch.setattr(gamefiles, "installed_games", lambda: INSTALLED)
    return opened


def test_find_clips(videos):
    assert clips.handle_clips("Jarvis, find my last clip").text.startswith("Opening boss")
    assert clips.handle_clips("show my last recording").text.startswith("Opening Terraria 1")
    assert "2 terraria clips" in clips.handle_clips("show me my terraria clips").text
    assert clips.handle_clips("play the second one").text.startswith("Opening old")
    assert clips.handle_clips("show my gd clips").text.startswith("Opening run")
    assert videos == ["boss.mp4", "Terraria 1.mp4", "Terraria", "old.mp4", "run.mkv"]
    assert clips.handle_clips("how many clips have i made").text.startswith("I found 3 clips")
    assert clips.handle_clips("show my portal clips").text == "I found no portal clips."


@pytest.mark.parametrize("text", ["clip that", "open my recordings folder", "open my screenshots", "search for minecraft clips", "play the first one", "take a screenshot", "show me funny clips on youtube"])
def test_not_about_clips(videos, text):
    assert clips.handle_clips(text) is None


def test_days():
    wednesday = date(2026, 12, 23)
    day = lambda when: tuple(datetime.fromtimestamp(t).day if t != float("inf") else None for t in clips.span(when, wednesday))  # noqa: E731
    assert day("today") == (23, None) and day("yesterday") == (22, 23) and day("monday") == (21, 22) and day("last wednesday") == (16, 17)
    assert day("last week") == (14, 21) and day("last month") == (1, 1) and day("last night") == (22, 23)


def test_session(videos, monkeypatch):
    monkeypatch.setattr(sessions, "load_config", dict)
    assert sessions.closed("Terraria", 30) == ""
    assert sessions.closed("Terraria", 2.5 * 3600) == "You played Terraria for 2 hours and 30 minutes and made 1 clip, 1 recording and 1 screenshot."
    assert sessions.handle_sessions("Jarvis, how was my last session?").text.startswith("You played Terraria for 2 hours")
    monkeypatch.setattr(sessions, "load_config", lambda: {"games": {"summary": False}})
    assert sessions.closed("Portal 2", 9000) == "" and len(sessions.past()) == 1


def test_played_today(monkeypatch):
    now = datetime.combine(date.today(), datetime.min.time()).timestamp() + 60
    monkeypatch.setattr(sessions, "past", lambda: [{"game": "A", "began": now, "seconds": 3600}, {"game": "B", "began": now, "seconds": 1800}, {"game": "A", "began": now - 99999, "seconds": 60}])
    assert sessions.handle_sessions("what did i play today").text == "Today you played A for 1 hour and B for 30 minutes. That is 1 hour and 30 minutes in total."


def test_the_brain_holds_back_only_when_it_loads(monkeypatch):
    mind, loaded = Brain("small"), []
    monkeypatch.setattr(brain, "call", lambda path, **_: {"models": loaded})
    monkeypatch.setattr(load, "now", lambda: load.Load(processor=True, card=True))
    usual = mind.options["num_thread"]
    assert OPTIONS(mind)["num_gpu"] == 0 and OPTIONS(mind)["num_thread"] == max(2, usual // 2)
    loaded.append({"model": "small"})
    monkeypatch.setattr(load, "now", lambda: 1 / 0)  # nothing is measured now
    assert OPTIONS(mind)["num_gpu"] == 0
    mind.gentle = False
    assert OPTIONS(mind) == mind.options


def test_load_can_be_measured():
    assert 0 <= load.processor() <= 100


def test_closing_a_game_is_reported(monkeypatch):
    seen, rounds = [], iter([["SteamLaunch AppId=1"], ["SteamLaunch AppId=2"], []])

    def lines():
        return next(rounds)

    monkeypatch.setattr(games, "command_lines", lines)
    monkeypatch.setattr(games, "load_config", dict)
    monkeypatch.setattr(games, "installed_games", lambda: {"One": "1", "Two": "2"})
    monkeypatch.setattr(games, "note_error", lambda *a: (_ for _ in ()).throw(SystemExit))
    monkeypatch.setattr(games.time, "sleep", lambda s: None)
    monkeypatch.setattr(games.threading, "Thread", lambda target, daemon: type("Now", (), {"start": lambda self: target()})())
    with pytest.raises(SystemExit):
        games.watch(lambda game: seen.append(game), lambda game, seconds: seen.append(f"{game} closed"))
    assert seen == ["One", "One closed", "Two closed", None]


def test_reached_from_a_spoken_command(videos):
    assert main.respond("Jarvis, show my last clip.", None).text.startswith("Opening boss")
