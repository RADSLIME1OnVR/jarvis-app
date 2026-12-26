"""Things that a speech model gets wrong."""

import pytest

from jarvis import ask, brain, careful, experimental, feed, finder, hearing, lists
from jarvis.commands import is_shut_down, says_his_name, strip_wake_word
from jarvis.listen import Ears
from jarvis.main import SCRAP


def heard(text):
    ears = type("Ears", (), {"theme": "jarvis", "called": ""})()
    knows = lambda t: experimental.is_about(strip_wake_word(t))  # noqa: E731
    return hearing.repair(hearing.without_fillers(Ears.as_jarvis(ears, text)), knows), knows


@pytest.mark.parametrize("text, meant", [
    ("Hey drivist, what time is it in Tokyo?", "Hey Jarvis, what time is it in Tokyo?"),
    ("Hey drivers. Good morning, friend.", "Hey Jarvis. Good morning, friend."),
    ("Hey, drivers, open Steam.", "Hey, Jarvis, open Steam."),
    ("Driver Star Dictation.", "Jarvis, start dictation"),
    ("Hey, Jarvis, Jarvis, Jarvis, Jarvis.", "Hey, Jarvis."),
    ("Hey Jarvis, um open the calendar.", "Hey Jarvis, open the calendar."),
    ("Hey Jarvis, give me some some info", "Hey Jarvis, give me some info"),
])  # fmt: skip
def test_his_name_and_fillers(text, meant):
    assert heard(text)[0] == meant


def test_asks_about_a_strange_command():
    text, knows = heard("Hey Jarvis, Quizzing on my notice.")
    assert careful.guess(text, knows) == "quiz me on my notes"


def test_drops_scraps():
    assert all(map(SCRAP.match, ("It's", "The", "um", "And.")))
    assert not any(map(SCRAP.match, ("Yes.", "No", "Discord", "It's fine", "2026")))


@pytest.mark.parametrize("text", ["Hey Jarvis, when will Castle Crashers come back?", "Jarvis, can you give me some info as to what's happening in the cooking world right now?", "Jarvis, who won the World Cup?"])
def test_news_is_looked_up(text):
    assert brain.must_look_up(text) and "Jarvis" not in brain.must_look_up(text)


@pytest.mark.parametrize("text", ["Jarvis, what's going on with you?", "Jarvis, how do I return an item?", "Jarvis, when will I be able to return this?", "Jarvis, tell me a joke", "Jarvis, my update is coming out today"])
def test_other_questions_are_not(text):
    assert not brain.must_look_up(text)


def test_keeps_his_promise_to_look():
    offer = "I cannot confirm it. Would you like me to check for more about that? How are you today?"
    assert brain.offers_to_check(offer) and not brain.offers_to_check("I am fine. How is your day going?")
    for yes in ("I would like you to check that.", "Just look for it.", "Yes, search it"):
        assert brain.ASKS_FOR_IT.search(yes)
    assert not brain.ASKS_FOR_IT.search("My day is going good.")
    for promise in ("I shall consult the web for any updates.", "I am initiating a web search for the answer."):
        assert brain.PROMISE.match(promise)


def test_finds_a_file_by_its_sound(monkeypatch, tmp_path):
    for name in ("Daft Punk - Around.mp3", "shopping.txt", "castle.png"):
        (tmp_path / name).touch()
    monkeypatch.setattr(finder.Path, "home", lambda: tmp_path)
    assert "Daft Punk - Around.mp3" in finder.handle("can you find my file daff punk arownd dot mp three", "").text
    assert "couldn't find" in finder.handle("find my file called spaceship", "").text


def test_adds_to_the_shopping_list_after_asking(monkeypatch, tmp_path):
    monkeypatch.setattr(lists, "FILE", tmp_path / "lists.json")
    assert "Uncle Ben's Rice to your shopping list?" in lists.handle("add uncle ben s rice", "Add Uncle Ben's Rice").text
    ask.answer("yes")()
    assert lists.load() == {"shopping": ["Uncle Ben's Rice"]}
    assert lists.handle("add me on discord", "add me on Discord") is None


def test_yes_but_not_that_one():
    kept = []
    memory = type("Memory", (), {"add": lambda self, fact, told: kept.append(fact) or True})()

    def but(what, only):
        names = [n for n in ("castle builds", "tennis news") if (what in n.lower()) is only]
        return feed._remember(memory, names)

    ask.first("Remember?", lambda: None, but=but)
    assert ask.is_answer("yes but not the tennis") and not ask.is_answer("open steam")
    ask.answer("yes but not the tennis")()
    assert kept == ["I like castle builds on YouTube"] and not ask.is_waiting()


def clear(text):
    return strip_wake_word(text) in ("open steam", "gaming mode") or is_shut_down(text)


@pytest.mark.parametrize("text, meant", [
    ("Hey draw the sword, kill yourself. Who is that?", "Jarvis, kill yourself."),
    ("Hey, jar of this, open Steam. What a goal!", "Jarvis, open Steam."),
    ("Hey Jarvis. Gaming mode. What a goal!", "Hey Jarvis. Gaming mode."),
    ("Hey Jarvis, open Steam. And then gaming mode.", "Hey Jarvis, open Steam. And then gaming mode."),
    ("Hey Jarvis, how tall is it? I forgot.", "Hey Jarvis, how tall is it? I forgot."),
    ("Hey draw the sword. What a goal!", "Hey draw the sword. What a goal!"),
])  # fmt: skip
def test_other_talk_around_a_command(text, meant):
    knows = lambda t: "gaming mode" in t  # noqa: E731
    assert hearing.without_the_rest(hearing.with_his_name(text, clear), clear, knows) == meant


def test_turning_him_off():
    for text in ("Jarvis, kill yourself does he know", "Hey Jarvis, shut down now", "Jarvis, just turn yourself off please"):
        assert is_shut_down(text) and says_his_name(text)
    for text in ("Jarvis, shut down the computer", "Jarvis, turn off the lights", "Jarvis, how do I kill yourself in that game", "Jarvis, kill yourself is a mean thing to say"):
        assert not is_shut_down(text)
    assert not says_his_name("kill yourself") and not says_his_name("He told Jarvis to kill yourself")
