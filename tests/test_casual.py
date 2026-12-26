import re
from pathlib import Path

import pytest

from jarvis import ask, casual, clipboard, experimental, feed, main
from jarvis.apps import DEFAULT_ALIASES, App
from jarvis.brain import Brain
from jarvis.commands import Reply
from jarvis.memory import Memory

APPS = [App(n, Path(n)) for n in ("Vesktop", "Spotify", "Steam", "Kate", "Terraria", "Spider Man")]


def plain(text, **more):
    return casual.plain(text, APPS, DEFAULT_ALIASES, **more)


@pytest.mark.parametrize(("said", "meant"), [
    ("Jarvis, crank it up.", "turn it up"), ("turn that down a bit", "turn it down"), ("it's too loud", "turn it down by 15"), ("the music is way too quiet", "turn it up by 15"),
    ("turn the volume all the way up", "set the volume to 100"), ("set volume to thirty five", "set the volume to 35"), ("raise the volume by 20", "turn it up by 20"), ("lower the volume", "turn it down by 10"),
    ("mute", "mute the sound"), ("unmute everything", "unmute the sound"), ("play", "resume"), ("next", "next song"), ("skip this one", "next song"), ("turn the music off", "pause"), ("this song sucks", "next song"),
    ("quit Discord", "close discord"), ("shut down Steam", "close steam"), ("get off Discord", "close discord"), ("hop on Discord", "open discord"), ("fire up Steam", "open steam"), ("Terraria", "open terraria"),
    ("yo can you open Discord for me real quick", "open discord"), ("put on some lofi", "play lofi"), ("pull up YouTube", "open youtube"),
])  # fmt: skip
def test_knows_casual_talk(said, meant):
    assert plain(said) == meant


@pytest.mark.parametrize("said", ["open Spider Man", "set the music to jazz", "type crank it up", "how do I quit Steam", "kill the boss", "get on with it", "put on a movie", "shut up", "quit", "what is Terraria", "mute me on Discord"])
def test_leaves_the_rest_alone(said):
    assert plain(said) == said


def test_an_answer_does_not_open_a_game():
    assert plain("Terraria", bare=False) == "Terraria"


@pytest.fixture
def did(monkeypatch):
    """What happened on the PC, in order."""
    did = []

    def control(command, *_):
        command = command.lower()
        known = command in ("pause", "pause the music", "next song", "minimize this") or re.match(r"turn it|close (?:discord|steam|kate)$", command)
        return (lambda: did.append(command) or Reply(f"Did {command}.")) if known else None

    monkeypatch.setattr(main, "installed", lambda: APPS)
    monkeypatch.setattr(main, "control", control)
    monkeypatch.setattr(main, "open_app", lambda app, new=False: did.append(f"open {app.name}"))
    monkeypatch.setattr(casual, "press_shortcut", did.append)
    return did


@pytest.mark.parametrize(("said", "done"), [
    ("Jarvis, pause the music and close Discord", ["pause the music", "close discord"]), ("close Discord and Steam", ["close discord", "close steam"]),
    ("crank it up, then skip this song", ["turn it up", "next song"]), ("open Discord and Steam", ["open Vesktop", "open Steam"]),
    ("refresh the page and minimize this", ["f5", "minimize this"]), ("close this tab", ["ctrl+w"]), ("undo that", ["ctrl+z"]),
])  # fmt: skip
def test_does_it_all(did, said, done):
    main.respond(said, None)
    assert did == done


def test_waits_for_the_rest():
    assert casual.is_finished("close this tab") and casual.is_finished("what song is this")
    assert not any(map(casual.is_finished, ("what time is it", "what s on", "copy this", "play", "back")))


def test_does_nothing_if_one_part_is_unclear(did):
    main.respond("pause the music and do my homework", None)
    assert did == []


def test_the_time_needs_no_brain(did, monkeypatch):
    assert main.respond("what time is it?", None).text.endswith("M.") and main.respond("what's today's date?", None).text.startswith("It's ")
    monkeypatch.setattr(clipboard, "last_answer", "Cats sleep a lot.")
    assert main.respond("say that again", None).text == "Cats sleep a lot."
    monkeypatch.setattr(casual.spotify, "song_now", lambda: "Megalovania by Toby Fox")
    assert main.respond("what song is this?", None).text == "That's Megalovania by Toby Fox."


def test_asks_before_closing_everything(did, monkeypatch):
    closed = []
    monkeypatch.setattr(casual, "_close_all", lambda: closed.append(1) or Reply("Closed."))
    assert main.respond("close everything", None).text.endswith("Say yes or no.") and not closed
    ask.answer("yes")()
    assert closed == [1]


@pytest.mark.parametrize(("asked", "text", "done"), [
    ({"action": "volume_up"}, "I can't hear the game", ["turn it up by 15"]), ({"action": "close_app", "app": "Steam"}, "steam is annoying, get rid of it", ["close steam"]),
    ({"action": "close_app", "app": "Kate"}, "I'm tired", []), ({"action": "format_disk"}, "clean up", []),
])  # fmt: skip
def test_the_brain_can_control_the_pc(did, monkeypatch, asked, text, done):
    brain = Brain("test", {"learn": False})
    monkeypatch.setattr(brain, "_chat", lambda *_, **__: {"tool_calls": [{"function": {"name": "control_pc", "arguments": asked}}]})
    main.respond(text, brain)
    assert did == done


@pytest.mark.parametrize(("text", "hint"), [("I can't hear the game", True), ("this screen is burning my eyes", True), ("this song sucks", True), ("I like this song", False), ("why is the volume low in old films?", False), ("my ears hurt after the concert", False)])
def test_a_hint_makes_him_act(text, hint):
    assert bool(casual.is_hint(text)) == hint


def test_opens_spotify_if_nothing_is_playing(did, monkeypatch):
    from jarvis import controls

    monkeypatch.setattr(controls, "media", lambda *_: Reply("Nothing is playing."))
    monkeypatch.setattr(main, "play_last", lambda app: did.append(f"play in {app.name}") or "Playing.")
    assert not main.respond("I want to listen to some music", None).important
    assert did == ["play in Spotify"]


def test_every_action_is_a_real_command():
    from jarvis.controls import control

    assert all(control(phrase, APPS, DEFAULT_ALIASES) for phrase in casual.ACTIONS.values())


def test_picks_a_video_from_what_he_learned(monkeypatch):
    memory, opened = Memory(), []
    monkeypatch.setattr(feed, "open_result", opened.append)
    assert "don't know your taste" in feed.suggest(memory).text
    memory.add("I like Bendy lore theories on YouTube", told=True)
    memory.add("I like pizza", told=True)
    assert "Bendy lore theories" in experimental.handle_experimental("Jarvis, what should I watch?").text and not opened
    ask.answer("yes")()
    assert opened == ["https://www.youtube.com/results?search_query=Bendy+lore+theories"]
