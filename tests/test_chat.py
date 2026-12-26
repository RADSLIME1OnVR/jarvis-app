"""Typing to him, and answers that are said while they are still being written."""

import json
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import numpy as np
import pytest

from jarvis import brain as brains
from jarvis import chat, voice
from jarvis.brain import NoBrain, call_live, finished_part
from jarvis.listen import Ears


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "LINES", tmp_path / "jarvis.chat")
    monkeypatch.setattr(chat, "TYPED", tmp_path / "jarvis.typed")
    monkeypatch.setattr(chat, "_lines", None)
    return tmp_path


def test_the_window_can_read_what_was_said(files):
    chat.add("you", "too early")
    assert chat.read() == []
    chat.begin()
    chat.add("you", "hello")
    chat.add("him", "Good evening.")
    assert [(r["who"], r["words"]) for r in chat.read()] == [("you", "hello"), ("him", "Good evening.")]
    assert chat.LINES.stat().st_mode & 0o077 == 0
    chat.end()
    assert chat.read() == [] and not list(files.iterdir())


def test_a_typed_message_arrives_once(files):
    assert chat.take() == ""
    assert chat.send("open\nSteam") and not chat.send("another one")
    assert chat.take() == "open Steam" and chat.take() == ""


def test_typed_messages_need_no_name():
    ears = Ears.__new__(Ears)
    ears.typed, ears.before, ears.wake = deque(["open Steam"]), deque(), SimpleNamespace(reset=lambda: None)
    commands = ears.commands(iter([np.zeros(1280, dtype=np.int16)]), lambda: pytest.fail("not said"), str, bool)
    assert next(commands) == "open Steam" and ears.was_typed
    assert list(commands) == [] and not ears.was_typed


@pytest.mark.parametrize(("words", "done"), [
    ("Hello there", ""),
    ("Hello there.", ""),  # it may go on: "3.", then "5"
    ("Hello there. How", "Hello there."),
    ('He said "stop!" Then', 'He said "stop!"'),
    ("It is 3.5 meters. And", "It is 3.5 meters."),
    ("Ask Dr. Smith about", ""),
    ("One! Two? Thr", "One! Two?"),
    ("1. Castles are", ""),
])  # fmt: skip
def test_whole_sentences_only(words, done):
    assert finished_part(words) == done


@pytest.fixture
def ollama(monkeypatch):
    """A pretend Ollama that sends its lines one after another."""
    lines: list[dict] = []

    class Answer(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            for line in lines:
                self.wfile.write(json.dumps(line).encode() + b"\n")

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(brains, "URL", f"http://127.0.0.1:{server.server_port}")
    yield lines
    server.shutdown()


def words(*parts):
    return [*({"message": {"content": p}} for p in parts), {"message": {"content": ""}, "done": True, "eval_duration": 5}]


def test_puts_the_pieces_together(ollama):
    ollama += words("A wo", "lf. ", "Big.")
    seen = []
    answer = call_live("/api/chat", {}, seen.append)
    assert answer["message"]["content"] == "A wolf. Big." and answer["eval_duration"] == 5
    assert seen == ["A wo", "A wolf. ", "A wolf. Big."]


def test_actions_come_through(ollama):
    call = {"function": {"name": "open_apps", "arguments": {"names": ["steam"]}}}
    ollama += [{"message": {"content": "", "tool_calls": [call]}}, {"done": True}]
    assert call_live("/api/chat", {}, pytest.fail)["message"]["tool_calls"] == [call]


def test_half_an_answer_is_a_problem(ollama):
    ollama += words("A wolf. ")[:-1]
    with pytest.raises(NoBrain):
        call_live("/api/chat", {}, str)
    ollama[:] = [{"error": "out of memory"}]
    with pytest.raises(NoBrain, match="out of memory"):
        call_live("/api/chat", {}, str)


def test_never_says_early_that_he_did_something():
    mind = brains.Brain.__new__(brains.Brain)
    for answer, early in [
        ("**Octopuses** have three hearts. They are blue. An", ["Octopuses have three hearts.", "They are blue."]),
        ("I've opened Steam. Have fun. Bye", []),
        ("Okay. I've opened Steam. Have", []),
    ]:
        said = []
        mind.speak_part, mind.spoken = said.append, ""
        for end in range(len(answer) + 1):
            mind._so_far(answer[:end])
        assert said == early


class Player:
    def __init__(self, log, text, seconds):
        self.log, self.over = log, threading.Event()
        log.append(text)
        threading.Timer(seconds, self.over.set).start()

    def poll(self):
        return 0 if self.over.is_set() else None

    def terminate(self):
        self.log.append("cut off")
        self.over.set()

    def wait(self):
        self.over.wait()


@pytest.fixture
def speaker(monkeypatch):
    """A Speaker whose sentences take 0.15 seconds."""
    made = voice.Speaker("never", 1.0)
    made.mode = "sometimes"
    made.voice = voice.Voice.__new__(voice.Voice)
    made.voice.kind, made.voice.player, made.voice.saying = SimpleNamespace(model="alan"), None, ""
    made.voice.starting = threading.Lock()
    made.log = []
    monkeypatch.setattr(voice, "WINDOWS", False)
    made.voice.sound = lambda text: (text.encode(), 1)
    player = SimpleNamespace(Popen=lambda *_, **__: Player(made.log, made.voice.saying, 0.15), PIPE=-1, DEVNULL=-3)
    monkeypatch.setattr(voice, "subprocess", player)  # only his, because something else may start a program just now
    monkeypatch.setattr(voice.Voice, "_feed", staticmethod(lambda *_: None))
    return made


def test_says_the_parts_in_order_without_waiting(speaker):
    started = time.monotonic()
    for text in ("One.", "Two.", "Three."):
        speaker.more(text)
    assert time.monotonic() - started < 0.1 and speaker.talking()
    assert speaker.saying() == "One. Two. Three."
    speaker.wait()
    assert speaker.log == ["One.", "Two.", "Three."] and not speaker.talking()
    speaker.more("Four.")
    assert speaker.saying() == "Four."
    speaker.wait()


def test_interrupting_drops_the_rest(speaker):
    for text in ("One.", "Two.", "Three."):
        speaker.more(text)
    time.sleep(0.05)
    speaker.hush()
    speaker.wait()
    assert speaker.log == ["One.", "cut off"]


def test_two_threads_never_talk_at_once(speaker):
    threads = [threading.Thread(target=speaker, args=(f"{n}", True)) for n in range(4)]
    started = time.monotonic()
    for one in threads:
        one.start()
    for one in threads:
        one.join()
    speaker.wait()
    assert len(speaker.log) == 4 and time.monotonic() - started >= 0.6


def test_typed_answers_are_not_said(speaker, monkeypatch):
    monkeypatch.setattr(chat, "quiet_for", threading.get_ident())
    speaker("One.", True)
    speaker.more("Two.")
    speaker.aloud("Three.")
    assert speaker.log == []
    other = threading.Thread(target=speaker, args=("The timer is done.", True))  # that is something else
    other.start()
    other.join()
    speaker.wait()
    assert speaker.log == ["The timer is done."]
