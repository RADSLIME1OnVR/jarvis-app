"""Learning how the user talks."""

import numpy as np
import pytest

from jarvis import own_voice
from jarvis.own_voice import AS_IS, SENTENCES, WAYS


@pytest.fixture(autouse=True)
def file(monkeypatch, tmp_path):
    monkeypatch.setattr(own_voice, "FILE", tmp_path / "own_voice.json")
    monkeypatch.setattr(own_voice, "_known", (0, {}))


def heard(**better: str) -> list:
    """Every way gets every sentence right, but the usual way misses these."""
    return [(s, {way: better.get(f"s{i}", s) if way != "faster" else s for way in WAYS}) for i, s in enumerate(SENTENCES)]


def test_keeps_the_way_that_gets_more_words_right():
    found = own_voice.best_way(heard(s0="Hey Jarvis, open the stream and this chord.", s9="Jarvis, remind me to drink some otter."))
    assert found["way"] == "faster" and found["right"] == 12 and found["before"] == 10
    assert own_voice.best_way(heard(s9="Jarvis, remind me to drink some otter."))["way"] == AS_IS  # one word may be luck
    assert own_voice.best_way(heard(s2="Hey Jarvis, set a timer for 10 minutes."))["wrong"] == 0


@pytest.mark.parametrize("said, name", [
    ("Hey Darwin, open Steam and Discord.", "darwin"), ("Hey draw the sword, open Steam and Discord.", "draw the sword"), ("Hey Jarvis, open Steam and Discord.", ""),
    ("Open Steam and Discord.", ""), ("I like bread and butter.", ""), ("", ""),
])  # fmt: skip
def test_learns_what_his_name_is_written_as(said, name):
    assert own_voice.name_in(SENTENCES[0], said) == name


def test_uses_what_he_learned():
    assert own_voice.way() == AS_IS and not own_voice.his_name("Hey draw the sword, open Steam")
    own_voice.save({"way": "faster", "names": ["draw the sword"]})
    assert own_voice.way() == "faster"
    found = own_voice.his_name("Hey, draw the sword, open Steam")
    assert found and found["name"] == "draw the sword"
    assert not own_voice.his_name("I want to draw the sword")
    own_voice.FILE.write_text("broken")
    assert own_voice.way() == AS_IS
    own_voice.forget()
    assert own_voice.way() == AS_IS


@pytest.mark.parametrize("way", WAYS)
def test_every_way_gives_a_recording(way):
    tone = (np.sin(np.arange(16000) / 20) * 3000).astype(np.int16)
    for sound in (tone, tone[:3], tone[:0], np.zeros(16000, dtype=np.int16), np.full(16000, -32768, dtype=np.int16)):
        assert own_voice.changed(sound, way).dtype == np.int16
    assert own_voice.changed(tone, "a way from a later version") is tone


def test_one_sentence_at_a_time():
    frame = np.zeros(1280, dtype=np.int16)

    def talk(pattern: str):
        marks = iter(pattern)
        return own_voice.one_sentence((frame for _ in pattern), lambda _: next(marks) == "x", 0.08)

    assert talk("." * 200) is None
    assert talk("." * 20 + "xx" + "." * 200) is None  # a click
    sound = talk("." * 50 + "x" * 20 + "." * 8 + "x" * 20 + "." * 40)
    assert 40 * 1280 < len(sound) < 80 * 1280
    assert len(talk("x" * 400)) <= 16 * own_voice.RATE  # a radio


def test_the_surest_of_three(monkeypatch):
    from jarvis.listen import Transcriber

    said = {AS_IS: "Jarvis, open the drawer", "faster": "Jarvis, open the door.", "brighter and faster": "Jarvis, open the door"}
    transcriber = Transcriber.__new__(Transcriber)
    monkeypatch.setattr(transcriber, "_write", lambda audio, way: said[way], raising=False)
    assert transcriber.surer() == ""
    assert transcriber.text(np.zeros(100, dtype=np.int16)) == said[AS_IS]
    assert transcriber.surer().startswith("Jarvis, open the door")
