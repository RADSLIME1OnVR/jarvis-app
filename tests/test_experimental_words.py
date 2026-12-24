from datetime import date

import pytest

from jarvis import aloud, countdown, dictation, experimental, notes


@pytest.fixture(autouse=True)
def apart(monkeypatch, tmp_path):
    monkeypatch.setattr(notes, "special", lambda name: tmp_path)
    monkeypatch.setattr(experimental, "load_config", dict)
    notes._waiting, dictation._last = 0.0, None
    yield
    notes._waiting, dictation._last = 0.0, None


def say(text):
    reply = experimental.handle_experimental(text)
    return reply and reply.text


def test_dictation(monkeypatch):
    typed = []
    monkeypatch.setattr(dictation, "type_text", lambda text, enter: typed.append((text, enter)))
    assert say("Jarvis, start dictation") == "Go ahead." and dictation.is_on()
    for heard in ("Hello everyone.", "Open Discord is what I said.", "Press enter."):
        dictation.hear(heard)
    assert typed == [("Hello everyone. ", False), ("Open Discord is what I said. ", False), ("", True)]
    assert dictation.hear("Jarvis, stop dictation.").text == "Done typing." and not dictation.is_on()


def test_dictation_ends_if_he_cannot_type_or_nobody_talks(monkeypatch):
    def cannot(*_):
        raise dictation.CannotType("No.")

    monkeypatch.setattr(dictation, "type_text", cannot)
    say("start dictation")
    assert dictation.hear("Hello.").text == "No." and not dictation.is_on()
    say("start dictation")
    dictation._last -= 200
    assert not dictation.is_on()


def test_notes():
    assert say("Jarvis, note that the Boss is weak to fire.") == "Noted: The Boss is weak to fire."
    assert say("take a note") == "What should I write down?" and say("Buy a new mouse, a wireless one.") == "Noted: Buy a new mouse, a wireless one."
    assert say("take a note about the castle") == "Noted: About the castle."
    assert say("what did I write down today?") == "Your notes: The Boss is weak to fire. Buy a new mouse, a wireless one. About the castle."
    assert say("read my last note") == "Your last note: About the castle."
    assert "deleted" in say("delete that note") and len(notes.load()) == 2
    assert say("read my notes from yesterday") == "You wrote nothing down yesterday."
    say("take a note")
    assert say("never mind") == "OK, no note." and say("open Discord") is None


@pytest.mark.parametrize("text", ["what do my notes say about castles", "quiz", "take a screenshot", "read my notes about history", "how long until my timer is done", "when is dinner", "what day is it", "read the document homework", "how many days in a week do I play", "stop"])
def test_other_things(text):
    reply = say(text)
    assert reply is None, reply


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("how many days until christmas", "2 days until Christmas. That's a Friday."), ("how long until new year s", "9 days until New Year's Day. That's a Friday."), ("how many days until halloween", "312 days, or 44 weeks and 4 days until Halloween. That's a Sunday."),
        ("how many days until friday", "2 days until Friday. That's a Friday."), ("how many days until december 24", "December 24 is tomorrow!"), ("how long is it until january 5th", "13 days until January 5. That's a Tuesday."),
        ("what day is july 4th", "July 4 is a Sunday."), ("what day of the week was march 3 2020", "March 3, 2020 was a Tuesday."), ("when is easter", "95 days, or 13 weeks and 4 days until Easter. That's a Sunday."), ("when is thanksgiving", "337 days, or 48 weeks and 1 day until Thanksgiving. That's a Thursday."),
        ("how many days until february 30", None), ("what day is february 29", "February 29 is a Tuesday."), ("how many days until the twenty fifth of december", "2 days until December 25. That's a Friday."),
    ],
)  # fmt: skip
def test_days(text, answer):
    reply = countdown.handle(text, text, date(2026, 12, 23))
    assert (reply and reply.text) == answer


def test_reading_out_loud(monkeypatch):
    monkeypatch.setattr(aloud, "selected", lambda: "# Title\nSee https://www.example.com/a/b?c for *more*.")
    monkeypatch.setattr(aloud, "clipboard", lambda: "Copied words.")
    assert say("Jarvis, read this to me") == "Title. See a link to example.com for more."
    assert say("read what I copied out loud") == "Copied words." and experimental.handle_experimental("read the selected text").aloud
    monkeypatch.setattr(aloud, "selected", str)
    assert say("read this out loud") == "Copied words."
    monkeypatch.setattr(aloud, "clipboard", lambda: "Word word. " * 1000)
    assert len(say("read this to me")) < 3100
    assert say("read this") is None and say("read this document") is None
