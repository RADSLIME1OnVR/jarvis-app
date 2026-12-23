import time

import pytest

from jarvis import hardware
from jarvis.hardware import Device
from jarvis.hearing import fix_verb, like_jarvis, repair

HEADSET = Device("a", "HyperX Cloud II Wireless Analog Stereo")
SPEAKER = Device("b", "Raptor Lake High Definition Audio Controller Analog Stereo", current=True)
SCREEN = Device("c", "GB206 High Definition Audio Controller Digital Stereo (HDMI)", "HDMI")


@pytest.fixture
def pc(monkeypatch):
    done = []
    hardware.forget()
    monkeypatch.setattr(hardware, "devices", lambda microphone: [Device("m", "Blue Yeti")] if microphone else [HEADSET, SPEAKER, SCREEN])
    monkeypatch.setattr(hardware, "use", lambda device, microphone: done.append(device.id))
    monkeypatch.setattr(hardware, "power", lambda what: done.append(what) or True)
    monkeypatch.setattr(hardware, "lock", lambda: done.append("lock") or True)
    monkeypatch.setattr(hardware, "sleep", lambda: done.append("sleep") or True)
    monkeypatch.setattr(hardware, "bluetooth", lambda on: done.append(on) or "ok")
    monkeypatch.setattr(hardware, "connect", lambda name, on: done.append((name, on)) or "ok")
    monkeypatch.setattr(hardware, "known_bluetooth", lambda name: name == "galaxy buds")
    monkeypatch.setattr(hardware, "change_brightness", lambda level, step: done.append((level, step)) or [50])
    yield done
    hardware.forget()


@pytest.mark.parametrize(
    "said, wanted",
    [
        ("switch to my headset", "a"), ("switch the sound to my headphones", "a"), ("use the speakers", "b"), ("change audio to the tv", "c"),
        ("switch the sound to hyperx", "a"), ("set my mic to the yeti", "m"), ("lock my pc", "lock"), ("put the computer to sleep", "sleep"),
        ("turn off bluetooth", False), ("bluetooth on", True), ("connect my headphones", ("headphones", True)), ("disconnect galaxy buds", ("galaxy buds", False)),
        ("set the brightness to forty", (40, 0)), ("brightness 70 percent", (70, 0)), ("turn the brightness down", (None, -15)), ("make the screen brighter", (None, 15)), ("dim the screen", (None, -15)),
    ],
)  # fmt: skip
def test_does_what_was_asked(pc, said, wanted):
    hardware.hardware(said)()
    assert pc == [wanted]


@pytest.mark.parametrize("said", ["shut down", "turn off", "switch to discord", "open my downloads", "connect four", "turn it up", "yes", "no", "play the sound of silence", "use tenna", "restart", "restart the song", "is bluetooth on"])
def test_leaves_other_sentences_alone(pc, said):
    assert hardware.hardware(said) is None


def test_asks_before_the_pc_goes_off(pc):
    assert "Should I really shut down" in hardware.hardware("shut down my pc")().text and pc == []
    hardware.hardware("yes")()
    assert pc == ["off"] and hardware.hardware("yes") is None  # only once
    hardware.hardware("restart the computer")()
    assert "leave it on" in hardware.hardware("no")().text and hardware.hardware("yes") is None
    hardware.hardware("restart the computer")()
    hardware._asked = ("restart", time.monotonic() - 31)
    assert hardware.hardware("yes") is None and pc == ["off"]
    hardware.hardware("yes restart the pc")()
    assert pc == ["off", "restart"]


def test_only_a_real_answer_keeps_the_question():
    assert hardware.is_answer("yes") and hardware.is_answer("shut down the pc")
    assert not hardware.is_answer("open steam") and not hardware.is_answer("no")


def test_asks_which_one_and_says_what_there_is(pc, monkeypatch):
    assert "HyperX" in hardware.hardware("switch the sound to sony")().text and not pc
    monkeypatch.setattr(hardware, "devices", lambda microphone: [HEADSET, Device("d", "Arctis 7"), SPEAKER])
    assert "Which one" in hardware.hardware("switch to my headset")().text and not pc
    monkeypatch.setattr(hardware, "devices", lambda microphone: [HEADSET, Device("d", "Arctis 7", current=True), SPEAKER])
    hardware.hardware("switch to my headset")()
    assert pc == ["a"]


@pytest.mark.parametrize(
    "heard, meant",
    [
        ("Jarvis, deaf and mead on Discord.", "Jarvis, deafen me on discord"), ("Jarvis, gaining mode.", "Jarvis, gaming mode"), ("Jarvis, turn on your green.", "Jarvis, turn on your screen"),
        ("Jarvis, what's that?", None), ("Jarvis, tell me a story.", None), ("Jarvis, type clip hat.", None), ("Jarvis, open gaming moat.", None),
    ],
)  # fmt: skip
def test_repairs_only_what_makes_no_sense(heard, meant):
    assert repair(heard, lambda text: "open" in text) == (meant or heard)
    assert repair(heard, lambda text: True) == heard


def test_repairs_verbs_and_his_name():
    assert fix_verb("Jarvis, paused the music.") == "Jarvis, pause the music." and fix_verb("Hey Jarvis minimised Steam") == "Hey Jarvis minimize Steam"
    assert fix_verb("He paused the music.") == "He paused the music."
    assert like_jarvis("Hey Jorgis, open Steam.", 0.5) == "Hey Jarvis, open Steam." and like_jarvis("Jaris open Steam", 0.6) == "Jarvis open Steam"
    for other in ("George, open the door.", "Just open it.", "Joris is here.", "I saw Jorvis.", "James, pause the music."):
        assert like_jarvis(other, 0.6) is None, other
