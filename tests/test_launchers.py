import json

import pytest

from jarvis import games, launchers


@pytest.fixture
def running(tmp_path, monkeypatch):
    """Starts a pretend program and returns the game that Jarvis sees."""
    monkeypatch.setattr(launchers, "_names", {})
    monkeypatch.setattr(launchers, "_seen", {})
    library = tmp_path / "heroic" / "store_cache"
    library.mkdir(parents=True)
    (library / "legendary_library.json").write_text(json.dumps({"library": [{"app_name": "Sugar", "title": "Rocket League"}, {"app_name": "Broken"}]}))
    monkeypatch.setattr(launchers, "HEROIC", [tmp_path / "heroic"])

    def start(command: str, ignore=(), **settings):
        process = tmp_path / str(len(list(tmp_path.iterdir())))
        process.mkdir()
        (process / "environ").write_bytes(b"\0".join(f"{k}={v}".encode() for k, v in settings.items()))
        return games.running_game(launchers.look([(process, command.encode())]), {}, [*games.ALWAYS_IGNORE, *ignore])

    return start


def test_knows_epic_games(running):
    assert running("Z:\\Games\\RocketLeague.exe\0-epicapp=Sugar", HEROIC_APP_NAME="Sugar", HEROIC_APP_SOURCE="epic") == "Rocket League"
    assert running("Z:\\Games\\other.exe", HEROIC_APP_NAME="abc") == "a game from Heroic"
    assert running("Z:\\Games\\RocketLeague.exe", ignore=["rocket league"], HEROIC_APP_NAME="Sugar") is None


def test_knows_lutris_games_but_not_the_launchers(running):
    assert running("lutris-wrapper: Hades", GAME_NAME="Hades", LUTRIS_GAME_UUID="1") == "Hades"
    assert running("EpicGamesLauncher.exe", GAME_NAME="Epic Games Store", LUTRIS_GAME_UUID="1") is None


def test_ignores_everything_else(running):
    assert running("/usr/bin/firefox", HOME="/home/someone", GAME_NAME="x") is None
    assert running("/opt/wine/bin/wineserver", HEROIC_APP_NAME="Sugar") is None
    assert running("C:\\windows\\system32\\services.exe", HEROIC_APP_NAME="Sugar") is None
