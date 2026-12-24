"""Hearing the user right: his name, waiting for the end, corrections and the sick voice."""

import json

import numpy as np
import pytest

from jarvis import ask, careful, experimental, notes
from jarvis.hearing import like_jarvis
from jarvis.listen import DOUBT, FRAME, FRAME_SECONDS, SOUNDS_LIKE, UNFINISHED, WAITS, Ears


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    setting = {}
    monkeypatch.setattr(careful, "FILE", tmp_path / "heard.json")
    monkeypatch.setattr(careful, "_last", "")
    monkeypatch.setattr(careful, "load_config", lambda: {"voice": setting})
    monkeypatch.setattr(careful, "set_setting", lambda name, value: setting.update({name: value == "true"}))
    return setting


@pytest.mark.parametrize("name", ["Dravis", "Travis", "Drevis", "Davis", "Jarvus", "Javist", "Darvis", "Chavis", "Yarvis"])
def test_close_names_are_his(name):
    ears = Ears.__new__(Ears)
    ears.theme = ""
    assert ears.as_jarvis(f"{name}, open Steam.") == "Jarvis, open Steam."
    assert ears.as_jarvis(f"Hey {name}, what time is it?").startswith("Hey Jarvis, what")


@pytest.mark.parametrize("text", ["Travis is coming over.", "Dravis said hello.", "Drivers are out of date.", "Trains are loud.", "The service is bad."])
def test_other_people_and_words(text):
    assert not SOUNDS_LIKE.match(text) and like_jarvis(text, 0.6) is None


def ears_with(voice):
    made = Ears.__new__(Ears)
    made.vad = type("Vad", (), {"predict": lambda self, frame, frame_size: voice})()
    return made


def test_a_hoarse_moment_still_counts():
    loud, silent = np.full(FRAME, 2000, np.int16), np.full(FRAME, 10, np.int16)
    assert ears_with(0.35)._talks(silent, True, 2000) and not ears_with(0.35)._talks(silent, False, 2000)
    hoarse = ears_with(0.1)
    assert hoarse._talks(loud, True, 3000) and not hoarse._talks(silent, True, 3000)
    assert sum(hoarse._talks(loud, True, 3000) for _ in range(200)) * FRAME_SECONDS < DOUBT + 0.1  # music doesn't go on forever
    room = ears_with(0.1)
    room.hum = 1500  # a loud fan is no reason to wait
    assert not room._talks(loud, True, 3000)


def test_waits_longer_after_and():
    assert all(UNFINISHED.search(t) for t in ("Jarvis, open Discord and", "Remind me to...", "Search for um,", "Take a note that"))
    assert not any(UNFINISHED.search(t) for t in ("Jarvis, open Discord.", "What time is it?", "Turn it up."))
    assert UNFINISHED.search("Jarvis, how do I get?")
    assert WAITS["quick"][1] < WAITS["normal"][1] < WAITS["patient"][1]


KNOWN = lambda text: text.lower().strip(" .").endswith(("open steam", "start dictation")) or "take a note" in text.lower()  # noqa: E731


def test_learns_from_a_correction():
    assert careful.correction("No, I said open Steam.", KNOWN) is None  # nothing was said before
    careful.heard("Jarvis, open steep.")
    assert careful.correction("No, I said open Steam.", KNOWN) == ("open Steam", "open steep.")
    assert careful.fix("Jarvis, open steep.") == "Jarvis, open Steam"


def test_learns_one_word():
    careful.heard("Jarvis, take a note that the boss is winked to fire.")
    assert careful.correction("no I said weak to fire", KNOWN)[0] == "take a note that the boss is weak to fire."
    assert careful.fix("Jarvis, is the dragon winked to ice?") == "Jarvis, is the dragon weak to ice?" and careful.words() == ["weak"]
    careful.heard("Jarvis, tell me about the wizard.")
    assert careful.correction("I meant wither, not wizard", KNOWN)[0] == "tell me about the wither."
    careful.learn("the", "a", "words")
    assert careful.fix("Jarvis, the end") == "Jarvis, the end"


@pytest.mark.parametrize("text", ["I said hello to my friend yesterday", "No, thanks.", "no", "what did I say"])
def test_no_correction(text):
    careful.heard("Jarvis, open steep.")
    assert careful.correction(text, KNOWN) is None


def test_no_needs_no_name_right_away(monkeypatch):
    assert careful.just_no("No, I said open Steam.") == ""
    careful.heard("Jarvis, open steep.")
    assert careful.just_no("No, I said open Steam.") == "Jarvis, No, I said open Steam." and careful.just_no("I said open Steam.") == careful.just_no("No way.") == ""
    monkeypatch.setattr(careful, "_when", careful._when - 13)
    assert careful.just_no("No, I said open Steam.") == ""


def test_sick_and_better(fresh):
    assert "get well" in careful.handle("i m sick").text and careful.is_on() and careful.handle("i have a cold") and careful.handle("my voice is gone")
    assert careful.handle("i m feeling better") and not careful.is_on() and careful.handle("i m better") is None
    assert careful.handle("i m sick of this game") is None and careful.handle("that was sick") is None


def test_did_you_mean(fresh):
    assert careful.guess("Jarvis, stark the tation", KNOWN) == "start dictation"  # it asks, and never just does it
    assert careful.guess("Jarvis, tell me a story", KNOWN) == careful.guess("Jarvis, I like this song", KNOWN) == careful.guess("Jarvis, what did I do", KNOWN) == ""
    assert careful.guess("Jarvis, open steep", KNOWN, ["Steam", "Discord"]) == "open Steam" and careful.guess("Jarvis, open the garden", KNOWN, ["Steam", "Discord"]) == ""
    fresh["sick_voice"] = True
    assert careful.guess("Jarvis, stark the tation", KNOWN) == "start dictation" and careful.guess("Jarvis, start dictation", KNOWN) == ""
    assert careful.guess("Jarvis, tell me about the ocean", KNOWN) == ""


@pytest.mark.parametrize("answer, wanted", [("The boss is weak to fire", "The boss is weak to fire"), ("A completely different sentence about cats", "The boss is winked to fire"), ("", "The boss is winked to fire")])
def test_the_brain_may_only_swap_a_word(answer, wanted):
    brain = type("Brain", (), {"_chat": lambda self, messages, **more: {"content": json.dumps({"sentence": answer})}})()
    assert careful.tidy("The boss is winked to fire", brain) == wanted


def test_knows_its_own_commands():
    for text in ("start dictation", "take a note", "flip a coin", "what time is it in Tokyo", "find my file called castle", "I'm sick"):
        assert experimental.is_about(text), text
    for text in ("open Steam", "hello there", "find a way", "stop", "play some music", "tell me about the moon"):
        assert not experimental.is_about(text), text
    assert not notes.is_waiting()


def test_yes_twice():
    for text in ("yes yes", "yes yeah yeah", "no no no", "yes", "no thanks"):
        assert ask.is_answer(text), text
    assert ask.YES.match("yes yes") and not ask.YES.match("no no") and not ask.is_answer("yes but later")


def test_the_quiz_is_about_the_lesson(monkeypatch):
    from jarvis import quiz

    asked = []
    pairs = [("Who made these notes", "Robin"), ("What year was the document written?", "2025"), ("Who owns the copyright?", "The school"), ("Who was the first emperor?", "Augustus")]

    class Brain:
        def _chat(self, messages, **more):
            asked.append(messages[1]["content"])
            return {"content": json.dumps({"questions": [{"question": q, "answer": a} for q, a in pairs]})}

    lesson = "Augustus was the first emperor of Rome. " * 10
    assert quiz._make(Brain(), f"Name: Robin\nDate: March 3\n© 2025 Castle School\n{lesson}\nPage 1 of 2") == [("Who was the first emperor?", "Augustus")]
    assert "Robin" not in asked[0] and "2025" not in asked[0] and "Augustus" in asked[0]


def test_does_not_insist():
    from jarvis.brain import Brain

    brain = Brain.__new__(Brain)
    brain.history = [{"role": "assistant", "content": "I am already at peak efficiency and do not need updates."}]
    assert brain._said_before("I am already running at peak efficiency, so I do not need updates yet.") and not brain._said_before("Ooh, what's in it?") and not brain._said_before("Yes.")
