from pathlib import Path

import pytest

from jarvis import ask, clocks, downloads, experimental, finder, gamenews, web


@pytest.fixture(autouse=True)
def apart(monkeypatch, tmp_path):
    monkeypatch.setattr(experimental, "load_config", dict)
    monkeypatch.setattr(downloads, "special", lambda name: tmp_path)
    monkeypatch.setattr(downloads, "_manifests", lambda home=None: [])
    monkeypatch.setattr(finder.Path, "home", lambda: tmp_path)
    clocks._since = None
    yield
    ask.forget()


def say(text):
    reply = experimental.handle_experimental(text)
    return reply and reply.text


@pytest.mark.parametrize("text", ["tell me when my download is done", "let me know when the download finishes", "tell me when it's done downloading", "notify me when my downloads are finished", "tell me when the game is downloaded"])
def test_watches_a_download(monkeypatch, tmp_path, text):
    monkeypatch.setattr(downloads, "tell", lambda words: None)
    monkeypatch.setattr(downloads, "_watch", lambda tell: None)
    assert "don't see a download" in say(text)
    (tmp_path / "movie.Xy12-abC.mp4.part").touch()
    assert say(text) == "OK, I'll tell you when movie.mp4 is done."


def test_download_is_done(monkeypatch, tmp_path):
    import time

    part, told = tmp_path / "game.zip.crdownload", []
    part.touch()
    downloads._watch(told.append, 0.01)
    time.sleep(0.05)
    part.unlink()
    for _ in range(100):
        if told:
            break
        time.sleep(0.01)
    assert told == ["game.zip is done downloading."]


def test_steam_download(monkeypatch):
    text = '"AppState" { "appid" "105600" "name" "Terraria" "BytesToDownload" "200" "BytesDownloaded" "50" }'
    monkeypatch.setattr(downloads, "_manifests", lambda home=None: [(Path("a"), text)])
    assert say("how far is my download?") == "Terraria is at 25 percent."


def test_finds_files(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(finder, "open_path", opened.append)
    (tmp_path / "Pictures/old").mkdir(parents=True)
    (tmp_path / "Pictures/old/castle_plan.png").touch()
    (tmp_path / "castle tool.sh").touch()
    (tmp_path / ".hidden castle.png").touch()
    assert say("find the picture called castle plan") == "I found castle_plan.png in old. Should I open it? Say yes or no."
    assert ask.answer("yes")().text == "Opening castle_plan.png." and opened == [str(tmp_path / "Pictures/old/castle_plan.png")]
    assert "Should I open its folder?" in say("find my file called castle tool")
    ask.answer("yes")()
    assert opened[-1] == str(tmp_path)  # a program is never started
    assert "couldn't find" in say("find the video named castle") and "2" not in say("where's my castle plan picture")


def test_time_elsewhere(monkeypatch):
    monkeypatch.setattr(web, "_get", lambda url, **q: {"results": [{"name": "Castleton", "country": "Norway", "timezone": "Europe/Oslo", "latitude": 1, "longitude": 1}]} if q["name"] == "castleton" else {})
    assert say("what time is it in Castleton?").endswith("in Castleton, Norway.") and say("what's the time in Tokyo right now")
    assert say("what time is it in blurgh") is None and say("what time is it") is None


def test_stopwatch(monkeypatch):
    monkeypatch.setattr(clocks, "_stopped", 0.0)
    assert "isn't running" in say("stop the stopwatch") and say("how long has it been") is None
    say("start a stopwatch")
    clocks._since -= 65
    assert say("how long has it been") == say("stop the stopwatch") == "1 minute and 5 seconds." and clocks._since is None


def test_game_news(monkeypatch):
    items = [{"title": "Big Update", "date": 1577880000, "contents": "[h1]Hi[/h1] <b>New</b> boss. https://x.y/z"}]
    monkeypatch.setattr(gamenews, "installed_games", lambda: {"Terraria": "105600"})
    monkeypatch.setattr(web, "_get", lambda url, **q: {"appnews": {"newsitems": items}})
    for text in ("what's new in Terraria?", "any news about terraria", "did Terraria get an update", "latest patch notes for Terraria"):
        assert say(text) == "The latest from Terraria is from January 1, 2020: Big Update."
    assert say("what's new in Paris") is None and gamenews._plain(items[0]["contents"]) == "Hi New boss."


@pytest.mark.parametrize("text", ["find a good pizza place", "find me a song", "where is my mind", "tell me when it's 5", "search for the file format on google", "find the homework folder", "what's new"])
def test_other_things(text):
    assert say(text) is None
