"""Clicking and filling in, in a pretend window."""

from pathlib import Path

import pytest

from jarvis import ask, hands
from jarvis.apps import DEFAULT_ALIASES, App
from jarvis.reach import Control

APPS = [App(n, Path(n)) for n in ("Kate", "Vesktop", "Steam")]


class Desk:
    """A window that writes down what was done to it."""

    def __init__(self):
        self.title, self.texts, self.log, self.opened = "notes.txt - Kate", "", [], []
        self.controls = [
            Control(*c, None)
            for c in (
                ("&Save", "button", True, False), ("Save As...", "menu item", False, False), ("Send", "button", True, False), ("Dark mode", "check", True, False),
                ("Search", "box", True, False), ("Name", "box", True, False), ("Password", "password", True, False), ("Edit", "link", True, False), ("Edit", "link", True, False), ("OK", "button", True, False), ("Save and Close", "button", True, False),
            )
        ]  # fmt: skip

    def look(self, whole=False):
        return self.title, self.controls, self.texts

    def press(self, control):
        self.log.append(control.name)
        control.checked = not control.checked
        return True

    def fill(self, control, text):
        self.log.append((control.name, text))
        return True

    def focus(self, control):
        return True


@pytest.fixture
def desk(monkeypatch):
    made = Desk()
    monkeypatch.setattr(hands, "desktop", made)
    monkeypatch.setattr(hands, "SETTLE", 0)
    monkeypatch.setattr(hands, "load_config", dict)
    monkeypatch.setattr(hands, "press_shortcut", lambda key: made.log.append(f"key {key}"))
    monkeypatch.setattr(hands, "type_text", lambda text, enter=False: made.log.append(f"typed {text!r} {enter}"))
    ask.forget()
    yield made
    ask.forget()


def say(desk, text):
    reply = hands.handle_hands(text, APPS, DEFAULT_ALIASES, lambda app, new: desk.opened.append(app.name) or True)
    return reply and reply.text


@pytest.mark.parametrize(("text", "log"), [
    ("Jarvis, click Save", ["&Save"]),
    ("click on the save button", ["&Save"]),
    ("press the save button", ["&Save"]),
    ("click save as", ["Save As..."]),
    ("click save and close", ["Save and Close"]),
    ("click the second edit", ["Edit"]),
    ("tick dark mode", ["Dark mode"]),
    ("check the dark mode box", ["Dark mode"]),
    ("turn on the dark mode switch", ["Dark mode"]),
    ("Type Old Castle in the search box", [("Search", "Old Castle")]),
    ("fill in the name with Tony Stark", [("Name", "Tony Stark")]),
    ("type castle in the search box and press enter", [("Search", "castle"), "typed '' True"]),
    ("click save, then tick dark mode", ["&Save", "Dark mode"]),
    ("scroll down", ["key pagedown"]),
    ("scroll to the top", ["key ctrl+home"]),
])  # fmt: skip
def test_does_it(desk, text, log):
    assert say(desk, text) and desk.log == log


def test_goes_to_the_app_first(desk):
    say(desk, "click save in Kate")
    say(desk, "open Kate and click save")
    assert desk.opened == ["Kate", "Kate"] and desk.log == ["&Save", "&Save"]


@pytest.mark.parametrize("text", [
    "check the weather", "check my email", "press H", "press enter", "press play", "hit the lights", "type hello", "write a poem about a box", "open Kate", "open Kate and Steam",
    "turn on the lights", "what buttons does an Xbox have", "put it in full screen", "put on some music", "turn the volume up", "what can you do",
])  # fmt: skip
def test_leaves_other_commands_alone(desk, text):
    assert say(desk, text) is None and not desk.log


def test_asks_before_sending(desk):
    assert "Should I click" in say(desk, "click send") and not desk.log
    ask.answer("no")()
    assert not desk.log
    say(desk, "click send")
    assert ask.answer("yes")().text == "Clicked Send." and desk.log == ["Send"]


def test_goes_on_after_the_yes(desk):
    assert "Clicked &Save. Should I" in say(desk, "click save, then click send, then tick dark mode")
    ask.answer("yes")()
    assert desk.log == ["&Save", "Send", "Dark mode"]


def test_a_yes_is_only_for_the_window_it_was_about(desk):
    say(desk, "click send")
    desk.title = "Bank - Firefox"
    assert "Another window" in ask.answer("yes")().text and not desk.log


def test_ok_depends_on_the_question(desk):
    assert say(desk, "click ok") == "Clicked OK."
    desk.texts = "Do you want to delete 3 files?"
    assert "Should I click" in say(desk, "click ok")


@pytest.mark.parametrize("name", ["Delete", "Buy now", "Place order", "Post", "Yes", "Don't Save", "Log out", "Uninstall", "Checkout", "Sign in", "Accept all"])
def test_risky(name):
    assert hands.is_risky(name, "")


@pytest.mark.parametrize("name", ["Save", "New", "Play", "Settings", "Next", "Back", "Cancel", "No", "Bold", "Preview"])
def test_not_risky(name):
    assert not hands.is_risky(name, "")


def test_never_fills_in_a_password(desk):
    assert "passwords" in say(desk, "type hunter2 in the password box") and not desk.log


def test_says_what_it_sees_when_unsure(desk):
    assert "I don't see" in say(desk, "click banana") and "I see 2 called Edit" in say(desk, "click edit")
    assert "Dark mode" in say(desk, "what can I click?") and not desk.log
    desk.controls = []
    assert "can't see any buttons" in say(desk, "click save")


def test_stays_out_of_his_own_window(desk):
    desk.title = "Tenna"
    assert "My own window" in say(desk, "click save") and not desk.log


def test_can_be_turned_off(desk, monkeypatch):
    monkeypatch.setattr(hands, "load_config", lambda: {"extras": {"hands": False}})
    assert say(desk, "click save") is None
