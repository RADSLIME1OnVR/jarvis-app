import wave

import numpy as np
import pytest

from jarvis import blips, screen
from jarvis.voice import ASK, DEFAULT, KINDS, Speaker, Voice, old_tv, requested_voice


@pytest.mark.parametrize(
    "said, name",
    [
        ("change your voice to ryan", "ryan"),
        ("use the amy voice", "amy"),
        ("talk like a game show host", "host"),
        ("talk like tenna", "blips"),
        ("change your voice to ultron", "ultron"),
        ("use the deep voice", "ultron"),
        ("talk in blips", "blips"),
        ("talk to me", None),
        ("change your voice back to normal", None),
        ("change your voice to normal", "alan"),
        ("change your voice to batman", ""),
        ("switch to kate", None),
        ("use the headset", None),
        ("open steam", None),
    ],
)
def test_understands_which_voice(said, name):
    assert requested_voice(said) == name


def test_can_talk_in_blips_only():
    sound, rate = Voice(0.3, None, "blips").sound("Opening Discord.")
    assert sound and rate == blips.RATE


@pytest.mark.parametrize("readable, words", [(True, False), (False, True)])
def test_blips_turn_into_words_when_nobody_can_read_them(monkeypatch, readable, words):
    played = []
    speak = Speaker("sometimes", 0.3, None, DEFAULT, lambda: readable)
    monkeypatch.setattr(speak.voice, "play", lambda audio, rate, text: played.append(text))
    speak.words = type("Words", (), {"sound": lambda self, text: (b"12", 22_050)})()
    speak("It's seven o'clock.", True)
    assert played == (["It's seven o'clock."] if words else ["..."])
    assert speak.blips_only() is readable


def test_asks_for_the_list():
    assert ASK.match("what voices do you have") and ASK.match("change your voice") and not ASK.match("what do you have")
    assert "host" in KINDS and "alan" in KINDS


def test_old_tv_loses_bass_and_keeps_its_loudness():
    time = np.arange(22_050) / 22_050
    low, middle = np.sin(2 * np.pi * 60 * time), np.sin(2 * np.pi * 1500 * time)
    out = np.abs(np.fft.rfft(old_tv(0.5 * low + 0.5 * middle, 22_050)))
    assert out[60] < out[1500] / 20
    assert len(old_tv(np.zeros(0), 22_050)) == 0


@pytest.mark.parametrize(
    "said, theme",
    [
        ("Jarvis, change your theme to Tenna.", "tenna"),
        ("Jarvis, change your theme to tenor.", "tenna"),
        ("Jarvis, use the Iron Man theme", "jarvis"),
        ("Jarvis, make your UI look like Tenna", "tenna"),
        ("Jarvis, set the theme to iron man", "jarvis"),
        ("Jarvis, change into Tenna", "tenna"),
        ("Jarvis, switch to Tenna.", "tenna"),
        ("Jarvis, act like Tenna", "tenna"),
        ("Jarvis, change into Ultron.", "ultron"),
        ("Jarvis, change into Altron", "ultron"),
        ("Jarvis, turn into Ultra", "ultron"),
        ("Jarvis, use the Ultron theme", "ultron"),
        ("Change into Ultron.", "ultron"),
        ("Jarvis, open Ultra", None),
        ("Jarvis turned back into Jarvis.", "jarvis"),  # how "turn back" is sometimes heard
        ("Jarvis, change into Jarvis.", "jarvis"),
        ("Jarvis, turn back into Jarvis", "jarvis"),
        ("Hey Jarvis, change your theme to Jarvis", "jarvis"),
        ("change into Jarvis", "jarvis"),
        ("Hey Jarvis", None),
        ("Jarvis, open Tenna", None),
        ("Jarvis, go to tennis", None),
        ("Jarvis, switch to Firefox", None),
    ],
)
def test_understands_which_theme(said, theme):
    assert screen.requested_theme(said) == theme


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(blips, "OWN", tmp_path / "blips")
    monkeypatch.setattr(blips, "_kept", None)
    return tmp_path / "blips"


def test_blips_last_as_long_as_the_text(folder):
    short, rate = blips.blips("Hi there.", 0.35)
    long, _ = blips.blips("Opening Discord and Spotify for you.", 0.35)
    assert len(long) > len(short) > 0
    assert len(blips.blips("x" * 5000, 0.35)[0]) / 2 / rate < 5
    assert 0 < np.abs(np.frombuffer(long, np.int16)).max() < 32767 * 0.35


def test_uses_the_users_own_sounds(folder):
    folder.mkdir()
    with wave.open(str(folder / "mine.wav"), "wb") as file:
        file.setnchannels(1), file.setsampwidth(2), file.setframerate(blips.RATE)
        file.writeframes((np.ones(500) * 9000).astype(np.int16).tobytes())
    (folder / "notes.txt").write_text("not a sound")
    (folder / "broken.wav").write_text("not a sound either")
    assert [round(len(s), -2) for s in blips._sounds()[0]] == [500]


def test_cuts_a_recording_into_its_sounds(folder, tmp_path):
    beep = np.sin(2 * np.pi * 300 * np.arange(1500) / blips.RATE) * np.hanning(1500)
    recording = np.concatenate([np.concatenate([beep * loud, np.zeros(1300)]) for loud in (1, 0.8, 0.9, 1, 0.7, 1)])
    file = tmp_path / "talking.wav"
    with wave.open(str(file), "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(blips.RATE)
        out.writeframes((recording * 20000).astype(np.int16).tobytes())
    assert "6 separate sounds" in blips.install(file)
    sound, rate = blips.blips("Opening Discord and Spotify for you.", 0.35)
    assert 0.9 < len(sound) / 2 / rate < 1.5
    assert blips.remove() and not blips._own()
    with pytest.raises(RuntimeError):
        blips.install(tmp_path / "nothing.mp3")
