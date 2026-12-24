from pathlib import Path

import pytest

from jarvis import focusing, timers
from jarvis.apps import DEFAULT_ALIASES, App

APPS = [App(n, Path(n)) for n in ("Vesktop", "Steam", "Kate")]


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setattr(timers, "FILE", tmp_path / "timers.json")
    monkeypatch.setattr(focusing, "hold_notifications", lambda: None)
    monkeypatch.setattr(focusing, "load_config", lambda: {"extras": {"focus_closes": ["discord", "steam"]}})


def say(text, closed=None):
    reply = focusing.handle_focus(text, APPS, DEFAULT_ALIASES, lambda name: not (closed if closed is not None else []).append(name))
    return reply and reply.text


@pytest.mark.parametrize(("text", "long"), [("Jarvis, focus for 30 minutes", "30 minutes"), ("start focus mode", "25 minutes"), ("I need to focus on homework for an hour", "1 hour"), ("focus mode for half an hour", "30 minutes"), ("lock in for 45 minutes", "45 minutes"), ("pomodoro", "25 minutes")])
def test_starts(text, long):
    closed = []
    said = say(text, closed)
    assert f"for {long}." in said and closed == ["discord", "steam"] and focusing.is_on()


def test_keeps_the_user_from_opening_them():
    assert say("open Discord") is None
    say("focus for 30 minutes")
    for text in ("Jarvis, open Discord", "launch steam please", "open Vesktop"):
        assert "stop focusing" in say(text), text
    assert say("open Kate") is None and say("what is steam made of") is None
    assert "30 minutes left" in say("how much time left in focus mode")
    assert "off" in say("stop focusing") and not focusing.is_on() and say("open Discord") is None


@pytest.mark.parametrize("text", ["focus on the window", "what is a pomodoro", "open focus", "focus Discord"])
def test_other_things(text):
    assert say(text) is None


def test_starting_again_replaces_the_first():
    say("focus for 30 minutes")
    say("focus for 10 minutes")
    assert [t["seconds"] for t in timers.load()] == [600]


def test_the_usual_apps_when_none_are_picked(monkeypatch):
    monkeypatch.setattr(focusing, "load_config", dict)
    apps = [*APPS, App("Heroic Games Launcher", Path("heroic"))]
    was_open = {"discord", "epic games"}
    said = focusing.handle_focus("focus for 30 minutes", apps, DEFAULT_ALIASES, was_open.__contains__).text
    assert "I closed Discord and Epic Games." in said
    assert "stop focusing" in focusing.handle_focus("open Epic", apps, DEFAULT_ALIASES, bool).text


def test_leaves_similar_names_alone(monkeypatch):
    monkeypatch.setattr(focusing, "load_config", dict)
    closed = []
    focusing.handle_focus("focus for 30 minutes", [App("Epic Battle", Path("battle")), App("Steam", Path("steam"))], DEFAULT_ALIASES, closed.append)
    assert closed == ["steam"]


def test_an_empty_list_closes_nothing(monkeypatch):
    monkeypatch.setattr(focusing, "load_config", lambda: {"extras": {"focus_closes": []}})
    closed = []
    assert "closed" not in say("focus for 30 minutes", closed) and not closed
