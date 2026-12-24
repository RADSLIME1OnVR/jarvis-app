"""The features of version 2.2.2 that aren't in a file of their own."""


import pytest

from jarvis import ask, clocks, downloads, experimental, finder


def say(text, brain=None):
    reply = experimental.handle_experimental(text, brain)
    return reply and reply.text


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(clocks, "_since", None)
    monkeypatch.setattr(clocks, "_stopped", 0.0)
    yield
    downloads._watching.clear()


# ---- the stopwatch


def test_just_stop():
    assert clocks.just_stop("Stop.", 1) == ""  # nothing is running
    say("start a stopwatch")
    clocks._since -= 10
    assert clocks.just_stop("Stop playing that.", 0) == clocks.just_stop("Don't stop.", 0) == ""
    assert say(clocks.just_stop("Okay, stop!", 3)) == "7 seconds." and not clocks.running()  # not the time it took to understand


@pytest.mark.parametrize("text", ["what time is it over in Tokyo", "what time is it in Tokyo Japan", "what's the time in Tokio", "what time is it in Osaka"])
def test_tokyo(text, monkeypatch):
    monkeypatch.setattr(clocks.web, "_get", lambda *a, **k: pytest.fail("asked the internet"))
    assert " in " in say(text)


# ---- files and downloads


def test_finds_files_without_their_kind(monkeypatch, tmp_path):
    monkeypatch.setattr(finder.Path, "home", lambda: tmp_path)
    (tmp_path / "Homework week 3.docx").touch()
    assert "I found Homework week 3.docx" in say("find my homework") and "I found" in say("where did I save my homework") and "I found" in say("find the file homework")
    assert "What's it called" in say("find a file") and say("find my cat") is None and say("where is my mind") is None
    ask.forget()


def test_waits_for_a_download(monkeypatch):
    going, told = {}, []
    monkeypatch.setattr(downloads, "_going", lambda: dict(going))
    monkeypatch.setattr(downloads, "tell", told.append)
    monkeypatch.setattr(downloads, "_watch_soon", lambda tell: told.append("waiting"))
    for text in ("tell me when my download is done", "start a download, then say tell me when my download is done", "start a download then tell me when it's done", "monitor my download"):
        assert "next ten minutes" in say(text)
    assert told[-1] == "waiting"
    going["a"] = "castle.zip"
    assert say("let me know when it's done") == "OK, I'll tell you when castle.zip is done."
