import pytest

from jarvis import party
from jarvis.apps import normalize


@pytest.fixture(autouse=True)
def fresh():
    party._game = None
    yield
    party._game = None


def say(text, brain=None):
    reply = party.handle_party(text, brain)
    return reply and reply.text


@pytest.mark.parametrize(("text", "kind"), [("Jarvis, let's play trivia", "trivia"), ("play a trivia game about space", "trivia"), ("movie trivia", "trivia"), ("quiz", "trivia"), ("Let's play Would You Rather", "rather"), ("guess my number", "number")])
def test_starts(text, kind):
    assert say(text).endswith("?") and party._game["kind"] == kind


@pytest.mark.parametrize("text", ["open Discord", "play some music", "quiz me on my history notes", "what is trivia"])
def test_other_things_are_no_game(text):
    assert say(text) is None


def test_a_round_of_trivia():
    say("trivia about games")
    for i in range(party.ROUND):
        answer = party._game["left"][0][1]
        said = say(f"Is it {answer}?" if i else "skip")
    assert "9 out of 10" in said and not party.is_on()


def test_every_answer_counts_and_none_is_a_command():
    for theme in party.TRIVIA:
        for question, *answers in party._questions(theme):
            assert answers and question[-1] in "?.", question
            for answer in answers:
                assert party._same(normalize(answer), answers), answer
    assert all(len(r.split(" | ")) == 2 for r in party.RATHER)


def test_wrong_answers():
    assert not party._same("blue", ["red"]) and not party._same("12", ["206"]) and not party._same("i was in the red car yesterday with my dad", ["red"])
    assert party._same("the jupitor", ["Jupiter"]) and party._same("i think its neil armstrong", ["Neil Armstrong"])


def test_a_command_in_between_is_still_done():
    say("trivia")
    before = party._game["left"][0]
    assert say("open Discord") is None and party.is_on() and party._game["left"][0] is before
    assert say("stop the game").startswith("Good game")


def test_guess_my_number(monkeypatch):
    monkeypatch.setattr(party.random, "randint", lambda a, b: 42)
    say("guess my number")
    assert say("Fifty.").startswith("Lower than 50") and say("Is it 30?").startswith("Higher than 30")
    assert say("forty two") == "Yes, 42! You needed 3 tries."


def test_twenty_questions(monkeypatch):
    class Mind:
        yes_or_no = staticmethod(lambda secret, question: "Yes.")

    monkeypatch.setattr(party.random, "choice", lambda things: "a cat")
    assert "need my brain" in say("20 questions")
    say("let's play twenty questions", Mind())
    assert say("Is it alive?", Mind()) == "Yes. What else?"
    assert say("Is it a cat?", Mind()) == "Yes, it's a cat! You needed 2 questions."


def test_would_you_rather():
    say("would you rather")
    assert "Would you rather" in say("the first one") and party.is_on()


def test_is_over_after_a_while(monkeypatch):
    say("trivia")
    party._game["at"] -= party.PATIENCE + 1
    assert say("Paris") is None and not party.is_on()
