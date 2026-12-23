import pytest

from jarvis import apps, main, themes
from jarvis import personality as module
from jarvis.brain import Brain
from jarvis.personality import CLASSIC, FUNNY, LIMITS, SERIOUS, TENNA, ULTRON, UNHINGED, add_quip, ending_for, from_config, requested_personality

PIRATE = from_config("a tired pirate")


@pytest.mark.parametrize(
    "text, personality",
    [
        ("Jarvis, be funny.", FUNNY),
        ("Hey Jarvis, be more serious please", SERIOUS),
        ("Jarvis, switch to classic mode", CLASSIC),
        ("Jarvis, be yourself again", CLASSIC),
        ("Jarvis, go unhinged mode", UNHINGED),
        ("Jarvis, funny personality", FUNNY),
        ("Jarvis, use my personality", PIRATE),
        ("Jarvis, normal mode please, and be quiet", None),
        ("Jarvis, tell me something funny", None),
        ("Jarvis, open Discord", None),
    ],
)
def test_switches_by_voice(text, personality):
    assert requested_personality(text, PIRATE) == personality


def test_config_takes_a_name_or_a_description():
    assert from_config(None) is CLASSIC and from_config(" Funny ") is FUNNY
    assert "a tired pirate" in PIRATE.style


def test_brain_is_told_the_personality():
    brain = Brain("test", {"personality": "serious"})
    assert SERIOUS.style in brain._rules([], {})["content"]
    brain.personality = PIRATE
    rules = brain._rules([], {})["content"]
    assert "a tired pirate" in rules and LIMITS in rules


def test_only_funny_jarvis_jokes_and_only_about_opening(monkeypatch):
    monkeypatch.setattr(module.random, "random", lambda: 0)
    assert add_quip("Opening Discord.", FUNNY) != "Opening Discord."
    assert add_quip("Opening Discord.", CLASSIC) == "Opening Discord."
    assert add_quip("I couldn't find that.", FUNNY) == "I couldn't find that."


@pytest.mark.parametrize(
    "heard, reply, ending",
    [
        ("Jarvis, open Discord", "Opening Discord.", "I'm being watched."),
        ("Jarvis, type hello", "Typed: hello", "I'm being watched."),
        ("Jarvis, why?", "Because. I\u2019m being watched.", ""),
        ("Jarvis, open Spotify", "Opening Spotify.", ""),
        ("Jarvis, play Monika", "Playing monika.", ""),
    ],
)
def test_ending_comes_after_everything_but_spotify(heard, reply, ending):
    assert ending_for(heard, reply, "I'm being watched") == ending
    assert ending_for(heard, reply, None) == ""


def test_tenna_theme_makes_him_tenna(monkeypatch):
    config = {"screen": {"animated": True}, "voice": {"personality": "serious"}}
    monkeypatch.setattr(themes, "load_config", lambda: config)
    assert main.usual_personality() is TENNA
    brain = Brain("test")
    brain.personality = TENNA
    rules = brain._rules([], {})["content"]
    assert rules.startswith("You are Mr. Tenna") and LIMITS in rules
    config["screen"]["character"] = False  # from earlier versions
    assert main.usual_personality().style == SERIOUS.style
    config["screen"] = {"animated": True, "theme": "Iron Man"}
    assert main.usual_personality() is SERIOUS
    config["screen"] = {}
    assert main.usual_personality() is SERIOUS
    config["screen"] = {"theme": "tenna", "animated": False}
    assert main.usual_personality() is TENNA


def test_can_be_asked_to_act_like_tenna():
    assert requested_personality("Jarvis, act like Tenna", CLASSIC) is TENNA


def test_each_theme_remembers_its_own_personality(monkeypatch, tmp_path):
    file = tmp_path / "config.toml"
    monkeypatch.setattr(themes, "load_config", lambda: apps.read_config(file)[0])
    monkeypatch.setattr(themes, "set_setting", lambda name, words: apps.set_setting(name, words, file))

    def say(text):
        main.remember_personality(main.wanted_personality(text))

    apps.set_setting("theme", "tenna", file)
    assert main.usual_personality() is TENNA
    say("Jarvis, be funny")
    assert main.usual_personality().style == FUNNY.style and main.usual_personality().who == TENNA.who
    apps.set_setting("theme", "jarvis", file)
    assert main.usual_personality() is CLASSIC
    say("Jarvis, be serious")
    say("Jarvis, act like Tenna")  # only for now
    assert main.usual_personality() is SERIOUS
    apps.set_setting("theme", "tenna", file)
    assert main.usual_personality().style == FUNNY.style
    say("Jarvis, be yourself")
    assert main.usual_personality() is TENNA
    apps.set_setting("tenna_personality", "a tired pirate", file)
    say("Jarvis, be funny")
    assert "tired pirate" in main.usual_personality().style and main.usual_personality().who == TENNA.who
    themes.become("ultron")
    assert main.usual_personality() is ULTRON
    say("Jarvis, act like Tenna")
    assert main.usual_personality() is ULTRON
    say("Jarvis, be unhinged")
    assert main.usual_personality().style == UNHINGED.style and main.usual_personality().who == ULTRON.who


def test_a_theme_brings_its_voice(monkeypatch, tmp_path):
    file = tmp_path / "config.toml"
    monkeypatch.setattr(themes, "load_config", lambda: apps.read_config(file)[0])
    monkeypatch.setattr(themes, "set_setting", lambda name, words: apps.set_setting(name, words, file))

    def voice(theme):
        themes.become(theme)
        assert themes.current() == theme
        return apps.read_config(file)[0]["voice"].get("voice")

    assert [voice(t) for t in ("ultron", "jarvis", "tenna", "ultron")] == ["ultron", "alan", "blips", "ultron"]
    apps.set_setting("voice", "ryan", file)
    assert voice("jarvis") == "ryan"  # his own pick
