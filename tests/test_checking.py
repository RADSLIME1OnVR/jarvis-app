import pytest

from jarvis import brain as brain_module, main
from jarvis.brain import AGREES, OFFER, PROMISE, Brain
from jarvis.commands import is_goodbye


@pytest.fixture
def talk(monkeypatch):
    """A conversation with scripted answers. Gives the reply, what was said along the way, and what was looked up."""
    mind, said, looked_up, answers = Brain("test", {"learn": False, "asks_back": False}), [], [], []
    monkeypatch.setattr(brain_module.web, "search", lambda query: looked_up.append(query) or "June 24")
    monkeypatch.setattr(brain_module, "installed", lambda: [], raising=False)
    mind.speak_part = said.append

    def run(text, *replies):
        answers[:] = replies
        monkeypatch.setattr(mind, "_chat", lambda *_, **__: answers.pop(0))
        return mind.ask(text, [], {}, *[lambda *_: None] * 3).text

    run.said, run.looked_up, run.mind = said, looked_up, mind
    return run


def say(words):
    return {"content": words}


def test_checks_after_a_yes_and_then_says_the_answer(talk):
    assert talk("When does Portal 3 come out?", say("I'm not sure. Want me to check?")).endswith("check?")
    assert talk("yeah, go ahead", say("It comes out on June 24.")) == "Checking. It comes out on June 24."
    assert talk.said == ["Checking."] and talk.looked_up == ["When does Portal 3 come out"]
    assert talk("yes", say("Great.")) == "Great." and len(talk.looked_up) == 1  # the offer is used up


def test_finds_out_what_it_was_about(talk):
    talk("is it out yet?", say("I don't know. Should I look that up?"))
    assert talk("yes", say('{"search": "Portal 3 release date"}'), say("Not yet.")) == "Checking. Not yet."
    assert talk.looked_up == ["Portal 3 release date"]


def test_never_leaves_it_at_checking(talk):
    assert talk("Tell me the price of the new controller", say("Sure, let me check that for you."), say('{"search": "controller price"}'), say("It costs 70 dollars.")) == "Checking. It costs 70 dollars."


def test_something_else_is_not_a_yes(talk):
    talk("When does Portal 3 come out?", say("Not sure. Want me to check?"))
    assert talk("I like cats", say("Cats are great.")) == "Cats are great." and talk.looked_up == []


def test_says_so_without_internet(talk):
    talk.mind.online = False
    assert "internet is off" in talk("How much is it?", say("Checking."))


@pytest.mark.parametrize("words", ["Want me to check?", "Would you like me to look that up?", "I'm not sure. Should I check online?", "Shall I search for it?", "I could be wrong, want me to check for you?"])
def test_knows_an_offer(words):
    assert OFFER.search(words)


@pytest.mark.parametrize("words", ["yes", "Yes please.", "yeah, check it", "sure go ahead", "ok do it", "look it up", "please do that"])
def test_knows_a_yes(words):
    assert AGREES.match(words) and not is_goodbye(words)


def test_knows_what_is_neither():
    assert not OFFER.search("Did you check the oven?") and not OFFER.search("What does it look like?") and not AGREES.match("yes but tell me a joke first")
    assert PROMISE.match("Okay, I'll look that up.") and not PROMISE.match("Checking accounts are for everyday money.") and not PROMISE.match("Look at that!")
