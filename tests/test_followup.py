import json

import pytest

from jarvis import followup, main, web
from jarvis.apps import App, DEFAULT_ALIASES
from jarvis.commands import Reply
from jarvis.steps import split_steps
from pathlib import Path

APPS = [App("Spotify", Path("/spotify.desktop")), App("Steam", Path("/steam.desktop")), App("Vesktop", Path("/vesktop.desktop")), App("Firefox", Path("/firefox.desktop"))]


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(followup, "last", followup.Last())


def there(text):
    return followup.with_place(text, APPS, DEFAULT_ALIASES)


@pytest.mark.parametrize(
    "said, becomes",
    [
        ("Jarvis, search for CachyOS tutorials.", "Jarvis, search youtube for cachyos tutorials"),
        ("Jarvis, now search it for castles", "Jarvis, search youtube for castles"),
        ("Jarvis, search for things to do in Paris", "Jarvis, search youtube for things to do in paris"),
        ("Jarvis, search for castles on Reddit", None),
        ("Jarvis, search Spotify for castles", None),
        ("Jarvis, google castles", None),
        ("Jarvis, search the web for castles", None),
        ("Jarvis, search for castles online", None),
        ("Jarvis, open Steam", None),
    ],
)
def test_searches_where_you_are(said, becomes):
    assert there(said) == said  # nothing was opened yet
    followup.went("youtube")
    assert there(said) == (becomes or said)


def test_the_place_is_forgotten(monkeypatch):
    followup.went("youtube")
    followup.last.when -= followup.REMEMBERED + 1
    assert there("Jarvis, search for castles") == "Jarvis, search for castles"
    followup.went("vesktop")  # searching there would jump to a chat
    assert there("Jarvis, search for castles") == "Jarvis, search for castles"


@pytest.mark.parametrize("said", ["open the second result", "play the first video", "open the 3rd one", "open number two", "open result number 2", "open the next result", "click on the first link", "open the first video on youtube"])
def test_knows_results(said):
    assert followup.is_result(said)


@pytest.mark.parametrize("said", ["play the first song", "play the next video", "open first person shooter", "open the second monitor", "open steam", "play number one hits", "open second life"])
def test_not_results(said):
    assert not followup.is_result(said)


def test_opens_results(monkeypatch):
    opened, asked = [], []
    monkeypatch.setattr(followup, "open_result", opened.append)
    monkeypatch.setattr(web, "youtube", lambda q: asked.append(q) or [("One", "https://y/1"), ("Two", "https://y/2")])
    assert "Search for something first" in followup.open_nth("open the second result").text
    followup.went("youtube", "castles")
    assert followup.open_nth("open the second result").text == "Opening number 2: Two."
    assert followup.open_nth("open the previous one").text == "Opening number 1: One."
    assert "only have results 1 to 2" in followup.open_nth("open the fifth one").text
    assert opened == ["https://y/2", "https://y/1"] and asked == ["castles"]
    followup.went("reddit", "castles")
    assert "only open results from" in followup.open_nth("open the first one").text


def test_reads_the_videos_of_a_page(monkeypatch):
    def video(number, title):
        return {"videoRenderer": {"videoId": f"abcdefghij{number}", "title": {"runs": [{"text": title}]}, "more": {"videoRenderer": {}}}}

    data = {"contents": [{"adSlotRenderer": {"x": 1}}, video(1, 'A "first"; one'), {"shelf": {"items": [video(2, "Second")]}}, {"videoRenderer": {"videoId": "../../bad"}}]}

    class Page:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            return f"<script>var ytInitialData = {json.dumps(data)};</script>".encode()

    monkeypatch.setattr(web.urllib.request, "urlopen", lambda *_, **__: Page())
    assert web.youtube("x") == [('A "first"; one', "https://www.youtube.com/watch?v=abcdefghij1"), ("Second", "https://www.youtube.com/watch?v=abcdefghij2")]


@pytest.mark.parametrize("said", ["put it in full screen", "fullscreen", "make the video full screen", "exit full screen", "go fullscreen", "get out of full screen", "full screen the video", "put it on fullscreen please"])
def test_knows_full_screen(said):
    assert followup.is_full_screen(said)


def test_not_full_screen():
    assert not followup.is_full_screen("full screen firefox") and not followup.is_full_screen("is this game in full screen")


def test_full_screen_is_for_the_video(monkeypatch):
    typed = []
    monkeypatch.setattr(followup, "type_text", lambda words, enter: typed.append(words))
    monkeypatch.setattr(followup, "active_title", lambda: "Castles - YouTube")
    window = lambda: Reply("window")  # noqa: E731
    assert followup.full_screen("put it in full screen", window).text == "window"  # a page with results
    followup.last.video = True
    assert "video" in followup.full_screen("put it in full screen", window).text and typed == ["f"]
    monkeypatch.setattr(followup, "active_title", lambda: "Terminal")
    assert followup.full_screen("put it in full screen", window).text == "window"


def test_steps_with_a_result():
    steps = split_steps("Jarvis, search YouTube for castles and open the first video")
    assert [(s.kind, s.value, s.place) for s in steps] == [("search", "castles", "youtube"), ("result", "open the first video", "")]
    steps = split_steps("Jarvis, go to YouTube, search for castles and play the second one")
    assert [s.kind for s in steps] == ["search", "result"]


def test_a_whole_conversation(monkeypatch):
    done = []
    monkeypatch.setattr(main, "installed", lambda: APPS)
    monkeypatch.setattr(main, "load_aliases", lambda: DEFAULT_ALIASES)
    monkeypatch.setattr(main, "open_site", lambda name, browser=None: done.append(f"site {name}") or "Going.")
    monkeypatch.setattr(main, "search", lambda place, query, apps, aliases, play=False: done.append(f"{place}: {query}") or "Searching.")
    monkeypatch.setattr(followup, "open_result", done.append)
    monkeypatch.setattr(web, "youtube", lambda q: [("One", "https://y/1"), ("Two", "https://y/2")])
    for said in ("open YouTube", "search for castles", "open the second result"):
        main.respond(f"Jarvis, {said}", None)
    assert done == ["site youtube", "youtube: castles", "https://y/2"]
