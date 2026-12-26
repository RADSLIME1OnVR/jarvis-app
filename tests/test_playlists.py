from pathlib import Path

import pytest

from jarvis import clipboard, main, playlists, routines, search, spotify
from jarvis.apps import App
from jarvis.playlists import handle_playlists, to_link, wanted

ID = "37i9dQZF1DXcBWIGoYBM5M"
GYM = f"spotify:playlist:{ID}"


@pytest.fixture
def mine(monkeypatch):
    links = {}
    monkeypatch.setattr(playlists, "load_config", lambda: {"playlists": links})
    monkeypatch.setattr(routines, "save", lambda section, name, value: links.pop(name) if value is None else links.update({name: value}))
    return links


@pytest.mark.parametrize("copied", [f"https://open.spotify.com/playlist/{ID}?si=abc", f"https://open.spotify.com/intl-de/playlist/{ID}", f" {GYM}\n"])
def test_saves_the_copied_link(mine, monkeypatch, copied):
    monkeypatch.setattr(clipboard, "clipboard", lambda: copied)
    assert "play my gym playlist" in handle_playlists("Hey Jarvis, save this playlist as Gym.").text
    assert mine == {"Gym": GYM} and "Gym" in handle_playlists("Jarvis, what are my playlists?").text
    for said in ("my gym playlist", "gym", "the gym playlist", "my playlist", "the playlist called gym"):
        assert wanted(said).link == GYM, said
    assert "forgot" in handle_playlists("Jarvis, forget my gym playlist").text and not mine


@pytest.mark.parametrize("copied", ["", "hunter2", "https://example.com/playlist/" + ID, "https://open.spotify.com/playlist/short"])
def test_saves_nothing_without_a_spotify_link(mine, monkeypatch, copied):
    monkeypatch.setattr(clipboard, "clipboard", lambda: copied)
    answer = handle_playlists("Jarvis, save this playlist as gym").text
    assert "Copy link" in answer and not mine and (not copied or copied not in answer)


def test_other_sentences_are_left_alone(mine):
    for said in ("Jarvis, remember that my gym is closed", "Jarvis, play my gym playlist", "Jarvis, save this", "Jarvis, forget my birthday"):
        assert handle_playlists(said) is None, said


@pytest.mark.parametrize(
    "said, name, kind",
    [
        ("the playlist lofi beats", "lofi beats", "playlist"),
        ("the lofi beats playlist", "lofi beats", "playlist"),
        ("a chill playlist", "chill", "playlist"),
        ("the album meteora by linkin park", "meteora by linkin park", "album"),
        ("the meteora album by linkin park", "meteora by linkin park", "album"),
    ],
)
def test_public_ones_are_looked_up(mine, said, name, kind):
    found = wanted(said)
    assert (found.name, found.kind, found.link, found.problem) == (name, kind, "", "")


def test_songs_stay_songs_and_unknown_own_ones_are_explained(mine):
    assert wanted("just monika by random encounters") is None and wanted("my way") is None
    assert "save this playlist as gym" in wanted("my gym playlist").problem
    assert "haven't saved any" in wanted("my playlist").problem
    assert wanted("my liked songs").link == playlists.LIKED_SONGS


def test_plays_through_a_whole_sentence(mine, monkeypatch):
    mine["gym"] = GYM
    opened = []
    monkeypatch.setattr(main, "installed", lambda: [App("Spotify", Path("spotify"))])
    monkeypatch.setattr(search, "open_app", lambda app: opened.append("on the screen"))
    monkeypatch.setattr(search, "get_spotify", lambda app: opened.append(app.name))
    for started, words in ((True, "Playing gym."), (None, "didn't start"), (False, "didn't answer")):
        monkeypatch.setattr(spotify, "play_all", lambda link, seconds, s=started: opened.append(link) or s)
        for said in ("Jarvis, play my gym playlist", "Jarvis, open Spotify and play my gym playlist"):
            assert words in main.respond(said, None).text
    assert opened == ["Spotify", GYM] * 2 + ["Spotify", GYM, "on the screen"] * 2 + ["Spotify", GYM] * 2  # only if the user has to press play
    assert "I don't have your sleep playlist" in main.respond("Jarvis, play my sleep playlist", None).text


def test_only_says_playing_when_a_new_song_plays(monkeypatch):
    songs = iter(["old", "old", "new"])
    monkeypatch.setattr(spotify, "play", lambda link, seconds: True)
    monkeypatch.setattr(spotify, "now_playing", lambda: next(songs))
    monkeypatch.setattr(spotify.time, "sleep", lambda s: None)
    assert spotify.play_all(GYM, 1) is True
    clock = iter(range(100))
    monkeypatch.setattr(spotify.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(spotify, "now_playing", lambda: "old")
    assert spotify.play_all(GYM, 1) is None


def test_reads_links_of_every_kind():
    assert to_link(f"https://open.spotify.com/album/{ID}") == f"spotify:album:{ID}" and to_link("spotify") is None


@pytest.mark.parametrize("running, wanted, done", [(True, False, ["away 8"]), (False, False, ["away 25", "launch"]), (True, True, ["on the screen"])])
def test_spotify_stays_off_the_screen(monkeypatch, running, wanted, done):
    did = []
    monkeypatch.setattr(search, "load_config", lambda: {"extras": {"show_spotify": wanted}})
    monkeypatch.setattr(spotify, "running", lambda: running)
    monkeypatch.setattr(search, "keep_away", lambda name, program, seconds=8: did.append(f"away {seconds:.0f}"))
    monkeypatch.setattr(search, "launch", lambda app: did.append("launch"))
    monkeypatch.setattr(search, "open_app", lambda app: did.append("on the screen"))
    search.get_spotify(App("Spotify", Path("spotify")))
    assert did == done


def test_play_some_music(monkeypatch):
    shown = []
    monkeypatch.setattr(search, "get_spotify", lambda app: None)
    monkeypatch.setattr(search, "open_app", lambda app: shown.append(app.name))
    monkeypatch.setattr(spotify, "go_on", lambda seconds: True)
    assert search.play_last(App("Spotify", Path("spotify"))) == "Playing." and not shown
    monkeypatch.setattr(spotify, "go_on", lambda seconds: False)
    assert "Tell me what to play" in search.play_last(App("Spotify", Path("spotify"))) and shown
