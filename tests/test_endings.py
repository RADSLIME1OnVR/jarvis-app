import re

import pytest

from jarvis import endings

WATCHED = {"ending": "I'm being watched"}


@pytest.mark.parametrize(("reply", "topic"), [
    ("Opening Cheese Rolling.", "rolling"), ("Opening Discord.", "Discord"), ("Typed: hello", "all this typing"), ("Volume at 40 percent.", "the volume"), ("Timer set for 5 minutes.", "the clock ticking"),
    ("Opening Geometry Dash.", "dash"), ("Paris is the capital of France.", ""),
])  # fmt: skip
def test_topic(reply, topic):
    assert endings._topic(reply) == topic


def test_always_says_the_ending_and_varies():
    said = [endings.after("open cheese rolling", "Opening Cheese Rolling.", WATCHED) for _ in range(40)]
    assert all("I'm being watched" in s and "{" not in s and s.endswith(".") for s in said)
    assert "The rolling kinda reminds me of how I'm being watched." in said
    assert all(a != b for a, b in zip(said, said[1:])) and len(set(said)) >= 5


@pytest.mark.parametrize("reply", ["Opening Discord.", "Typed: hi", "Volume at 40 percent.", "Goodbye, Tony.", "It is 5."])
def test_reads_like_a_sentence(reply):
    for _ in range(30):
        said = endings.after("x", reply, WATCHED)
        assert not re.search(r"\bthe (?:the|all|Discord)\b| ,|  |\bthe leaving", said, re.IGNORECASE), said


def test_an_ending_that_is_no_sentence():
    said = {endings.after("open kate", "Opening Kate.", {"ending": "At your service."}) for _ in range(40)}
    assert said == {"Speaking of Kate, at your service.", "Not to change the subject from Kate, but at your service.", "Anyway, at your service."}


def test_when_it_stays_out():
    assert endings.after("open kate", "Opening Kate.", {}) == ""
    assert endings.after("open spotify", "Opening Spotify.", WATCHED) == ""
    assert endings.after("set a timer", "For how long?", WATCHED) == "" and endings.after("x", "Should I do it? Say yes or no.", WATCHED) == ""
    assert endings.after("open kate", "Opening Kate.", WATCHED | {"casual_ending": False}) == "I'm being watched."


@pytest.mark.parametrize(("heard", "reply", "topic"), [
    ("Who is Boris?", "Boris is a friendly wolf.", "Boris"), ("What is the capital of France?", "Paris is the capital of France.", "France"), ("How heavy is a whale?", "A whale weighs 150 tons.", "whale"),
    ("How much does a whale weigh?", "They weigh 150 tons.", ""), ("Tell me a joke.", "Why did the scarecrow win an award?", ""), ("Hey Jarvis, how are you?", "Jarvis is fine.", ""),
])  # fmt: skip
def test_picks_up_what_the_question_was_about(heard, reply, topic):
    assert endings._topic(reply, heard) == topic
