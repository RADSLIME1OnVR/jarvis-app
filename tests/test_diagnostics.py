import numpy as np
import pytest

from jarvis import diagnostics
from jarvis.brain import NoBrain
from jarvis.diagnostics import BROKEN, OK, WARNING, Check


@pytest.mark.parametrize("text", ["run diagnostics", "run a full diagnostic", "do a self check", "check yourself", "is everything working", "what's wrong with you"])
def test_asked(text):
    assert diagnostics.is_about(text)


@pytest.mark.parametrize("text", ["are you ok", "check my email", "run minecraft", "is spotify working", "why isn't my microphone working"])
def test_not_asked(text):
    assert not diagnostics.is_about(text)


@pytest.mark.parametrize(("sound", "state", "word"), [(np.array([0, 3, -2]), OK, "works"), (np.zeros(9), BROKEN, "muted"), (np.zeros(0), BROKEN, "no sound")])
def test_microphone(monkeypatch, sound, state, word):
    monkeypatch.setattr(diagnostics, "_record", lambda: sound)
    found = diagnostics.microphone()
    assert found.state == state and word in found.text


def test_ollama(monkeypatch):
    def gone(*_, **__):
        raise NoBrain("no")

    monkeypatch.setattr("jarvis.brain.saved_model", lambda: "qwen3.5:4b")
    monkeypatch.setattr("jarvis.brain.call", gone)
    assert [c.state for c in diagnostics.ollama(object())] == [BROKEN]
    monkeypatch.setattr("jarvis.brain.call", lambda path, **_: {"version": "1"} if "version" in path else {"models": [{"name": "other"}]})
    assert [c.state for c in diagnostics.ollama(object())] == [OK, BROKEN]
    monkeypatch.setattr("jarvis.brain.call", lambda path, **_: {"version": "1"} if "version" in path else {"models": [{"name": "qwen3.5:4b"}]})
    monkeypatch.setattr("jarvis.brain.check_up", lambda brain: "My brain is working, on your graphics card. It answered in 0.5 seconds.")
    assert diagnostics.ollama(object())[1] == Check("Brain", OK, "On your graphics card. It answered in 0.5 seconds.")


def test_one_failing_check_does_not_stop_the_others(monkeypatch):
    def strange():
        raise ValueError("odd")

    for name in ("microphone", "graphics_card", "tools", "internet", "config"):
        monkeypatch.setattr(diagnostics, name, lambda: Check("X", OK, "fine"))
    monkeypatch.setattr(diagnostics, "permissions", strange)
    monkeypatch.setattr(diagnostics, "ollama", lambda brain: [])
    monkeypatch.setattr(diagnostics, "voice", lambda settings: (Check("Voice", OK, "fine"), None))
    found = diagnostics.look(None, {}, understood=True)
    assert [c.text for c in found if c.state == BROKEN] == ["The check itself failed. odd"]


def test_what_he_says():
    assert diagnostics.spoken([Check("A", OK, "x")]) == "All 1 checks are fine. Everything works."
    said = diagnostics.spoken([Check("A", OK, "x"), Check("B", WARNING, "slow."), Check("C", BROKEN, "gone.")])
    assert said == "1 of 3 checks failed. C: gone. B: slow."
