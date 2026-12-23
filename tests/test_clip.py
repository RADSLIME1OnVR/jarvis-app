import pytest

from jarvis import main
from jarvis.commands import is_clip
from jarvis.typing import CannotType, parse_shortcut


@pytest.mark.parametrize("text", ["Jarvis, clip.", "Jarvis, clip that!", "Hey Jarvis, clip it", "Jarvis, save that clip", "Jarvis clip this please", "Jarvis Kleb.", "Jarvis Clipit", "Jarvis Clippett.", "Jarvis Clipp"])
def test_hears_clip(text):
    assert is_clip(text)


@pytest.mark.parametrize("text", ["Jarvis, open Clip Studio", "Jarvis, search YouTube for clips", "Jarvis, type clip that", "Jarvis, what is a clip?"])
def test_other_clips_are_left_alone(text):
    assert not is_clip(text)


def test_reads_shortcuts():
    assert parse_shortcut("F8") == [66] and parse_shortcut("Ctrl + Shift+F12") == [29, 42, 88]
    for wrong in ("", "F99", "Banana+F8", "ctrl"):
        with pytest.raises(CannotType):
            parse_shortcut(wrong)


def test_presses_the_key_from_the_config(monkeypatch):
    pressed = []
    monkeypatch.setattr(main, "press_shortcut", pressed.append)
    for games in ({}, {"clip_key": "Alt+F10"}):
        monkeypatch.setattr(main, "load_config", lambda: {"games": games})
        assert not main.respond("Jarvis, clip that.", None).important
    assert pressed == ["F8", "Alt+F10"]
