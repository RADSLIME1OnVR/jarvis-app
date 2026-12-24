"""The features of version 2.2.5 that aren't in a file of their own."""

import json

import pytest

from jarvis import ask, chat, captures, clocks, coach, downloads, experimental, filming, finder, games, hardware, notices, obs, odd, sight


def say(text, brain=None):
    reply = experimental.handle_experimental(text, brain)
    return reply and reply.text


@pytest.fixture(autouse=True)
def fresh(monkeypatch, tmp_path):
    notices._seen.clear()
    notices._waiting.clear()
    monkeypatch.setattr(notices, "_told", 0.0)
    monkeypatch.setattr(notices, "load_config", lambda: {})
    monkeypatch.setattr(notices, "WINDOWS", False)
    monkeypatch.setattr(filming, "_now", {})
    coach.forget()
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
    monkeypatch.setattr(downloads, "_watch", lambda tell: None)  # it would go on after this test
    going["a"] = "castle.zip"
    assert say("let me know when it's done") == "OK, I'll tell you when castle.zip is done."


# ---- the game coach


class Brain:
    can_see, online = True, True

    class personality:
        who = "Jarvis"

    def __init__(self):
        self.asked = []

    def _options(self):
        return {}

    def _character(self):
        return ""

    def _spoken(self, answer):
        return answer["content"]

    def _chat(self, messages, **options):
        self.asked.append(messages)
        if "images" in messages[-1]:
            return {"content": '{"place": "A room with four levers", "problem": "a locked door", "search": "Castle Quest lever room'}  # cut off
        words = f"Hint {len(self.asked)}."
        return {"content": json.dumps({"solution": "Pull the red lever.", "hint": words}) if options.get("format") else words}


@pytest.fixture
def game(monkeypatch):
    searched = []
    monkeypatch.setattr(games, "_now", "Castle Quest")
    monkeypatch.setattr(sight, "screenshot", lambda size: "x")
    monkeypatch.setattr(coach.web, "search", lambda query: searched.append(query) or "Pull the red lever.")
    return searched


def test_hints_get_clearer(game):
    brain = Brain()
    assert say("I'm stuck on this puzzle", brain).startswith("Hint 2.") and game == ["Castle Quest lever room walkthrough"]
    assert "small hint" in brain.asked[-1][-1]["content"] and "four levers" in brain.asked[-1][-1]["content"]
    say("another hint", brain)
    assert "clearer hint" in brain.asked[-1][-1]["content"] and "- Hint 2." in brain.asked[-1][-1]["content"]
    assert "red" not in say("I need another hint", brain)
    say("I give up", brain)
    assert "gave up" in brain.asked[-1][-1]["content"] and len(game) == 1  # one look is enough


@pytest.mark.parametrize("text", ["I'm stuck in traffic", "help me with this essay", "give me a break", "I give up", "another hint", "how do I do this homework"])
def test_not_about_a_game(text, monkeypatch):
    monkeypatch.setattr(games, "_now", None)
    assert not coach.is_about(experimental.normalize(text))


# ---- notifications


def test_who_wrote():
    assert "haven't seen" in say("who just messaged me?")
    assert notices.arrived("Jarvis", "Jarvis", "Opening Discord.") is None
    notices.arrived("vesktop", "Robin (#boss-fights, Castle Club)", "<b>ready</b> &amp; waiting https://x.y/z")
    notices.arrived("Firefox", "Download", "done")
    assert say("who just messaged me?").startswith("Robin in boss fights on Castle Club: ready & waiting a link. That was just now")
    assert say("what did Robin say") and say("what did Sam say") is None
    assert "Firefox: Download: done." in say("what did I miss") or "Download" in say("what did I miss")
    assert experimental.handle_experimental("who just messaged me").private


def test_announcing(monkeypatch):
    told, setting = [], {}
    monkeypatch.setattr(notices, "tell", told.append)
    monkeypatch.setattr(notices, "load_config", lambda: {"experimental": setting})
    notices.arrived("vesktop", "Robin", "hi")
    assert told == []
    assert say("tell me when Sam messages me") == "I'll tell you when Sam writes."
    notices.arrived("vesktop", "Sam", "hello")
    notices.arrived("vesktop", "Sam", "again")
    assert told == ["You got a message from Sam: hello"]
    setting["announce_messages"] = True
    notices.arrived("vesktop", "Robin", "hi there")
    assert told[-1] == "Message from Robin: hi there"


# ---- recording


def test_marks_moments(monkeypatch, tmp_path):
    video = tmp_path / "Castle.mp4"
    monkeypatch.setattr(obs, "installed", lambda: False)
    monkeypatch.setattr(captures, "start", lambda mic: captures.Reply("Recording. Say stop recording when you're done."))
    monkeypatch.setattr(captures, "stop", lambda: captures.Reply("Saved the recording in Castle."))
    monkeypatch.setattr(captures, "_recording", lambda: (1, video))
    monkeypatch.setattr(captures, "WINDOWS", False)
    assert say("that was funny") is None and filming.just_mark("that was funny") == ""
    say("start recording")
    filming._now["started"] -= 75
    assert say(filming.just_mark("that was so funny")) == "Marked at 1:11." and say("mark that as the boss fight") == "Marked at 1:11."
    assert "2 moments" in say("stop recording")
    assert (tmp_path / "Castle moments.txt").read_text() == "1:11 that was so funny\n1:11 the boss fight\n"
    assert say("what were my moments") == "1:11, that was so funny. 1:11, the boss fight." and say("that was funny") is None


def test_titles():
    class Titles(Brain):
        def _chat(self, messages, **options):
            self.asked.append(messages)
            return {"content": json.dumps({"titles": ["I Fought the Castle", "Why Is It Always Me?", "Four Levers, No Clue"]})}

    brain = Titles()
    assert "Tell me what it's about" in say("give me a title for my video", brain)
    assert say("title ideas for my video about a castle boss", brain) == "One: I Fought the Castle. Two: Why Is It Always Me? Three: Four Levers, No Clue."
    assert "a castle boss" in brain.asked[-1][-1]["content"]


def test_asks_before_changing_obs(monkeypatch, tmp_path):
    monkeypatch.setattr(obs, "HOMES", [tmp_path, tmp_path])
    monkeypatch.setattr(obs, "installed", lambda: True)
    monkeypatch.setattr(obs, "is_open", lambda: False)
    opened = []
    monkeypatch.setattr(filming, "_open_and_record", lambda: opened.append(1) or captures.Reply("ok"))
    assert "Open OBS once" in say("start recording")
    (tmp_path / "user.ini").touch()
    assert "Should I turn on" in say("start recording") and not obs.settings()
    ask.answer("yes")()
    assert obs.settings()["server_enabled"] and obs.settings()["auth_required"] and len(obs.settings()["server_password"]) > 15 and opened


# ---- the PC


def test_battery_and_asking_first(monkeypatch):
    done = []
    monkeypatch.setattr(hardware, "batteries", lambda: [("DualSense Wireless Controller", "controller", 60, True), ("Cloud", "headset", 30, False)])
    monkeypatch.setattr(hardware, "power", lambda what: done.append(what) or True)
    monkeypatch.setattr(hardware, "empty_trash", lambda: done.append("trash") or True)
    assert hardware.hardware("how much battery does my controller have")().text == "DualSense Wireless Controller is at 60 percent and charging."
    assert hardware.hardware("headset battery")().text == "Cloud is at 30 percent." and "can't see" in hardware.hardware("mouse battery")().text
    for text, wanted in (("log out", "log out"), ("empty the trash", "trash")):
        hardware.hardware(text)()
        assert wanted not in done
        ask.answer("yes")()
        assert done[-1] == wanted
    assert hardware.hardware("log out of discord") is None


# ---- odd chats


def test_saves_odd_chats(monkeypatch, tmp_path):
    lines = [{"who": "you", "words": f"message {n}", "at": ""} for n in range(9)] + [{"who": "him", "words": "I need no updates.", "at": ""}, {"who": "you", "words": "Jarvis, that was weird.", "at": ""}]
    monkeypatch.setattr(chat, "read", lambda: lines)
    monkeypatch.setattr(odd, "FILE", tmp_path / "odd.txt")
    monkeypatch.setattr(odd, "COPIED", tmp_path / "copied.txt")
    assert odd.count() == 0 and "saved it" in say("that was weird") and odd.count() == 1
    say("that made no sense")
    assert odd.count() == 1  # the same messages again
    lines.append({"who": "him", "words": "Another odd one.", "at": ""})
    odd.save()
    assert odd.count() == 2
    text = odd.take()
    assert "Jarvis: I need no updates." in text and "message 3" not in text and "that was weird" not in text.split("---")[1] and odd.count() == 0 and odd.take() == ""
    assert say("it was weird") is None and say("that was fun") is None
