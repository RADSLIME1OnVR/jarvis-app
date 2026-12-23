"""The one-button setup for Windows. It uses nothing that only Windows has until it runs, so it can be tested here."""

import http.server
import json
import threading

import pytest

import jarvis.windows.brain as ollama
import jarvis.windows.set_up as set_up
from jarvis.brain_setup import fits_this_pc


@pytest.fixture
def server(monkeypatch):
    class Handler(http.server.BaseHTTPRequestHandler):
        lines: list[dict] = []
        body = b""
        promised = 0

        def log_message(self, *_): ...

        def do_GET(self):
            answer = json.dumps({"models": [{"name": "have:1b"}]}).encode() if self.path == "/api/tags" else self.body
            self.send_response(200)
            self.send_header("Content-Length", str(max(len(answer), self.promised)))
            self.end_headers()
            self.wfile.write(answer)

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            for line in self.lines:
                self.wfile.write(json.dumps(line).encode() + b"\n")

    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{web.server_port}"
    monkeypatch.setattr(set_up, "URL", address)
    monkeypatch.setattr("jarvis.brain.URL", address)
    monkeypatch.setattr(ollama, "INSTALLER", address + "/setup.exe")
    yield Handler
    web.shutdown()


def test_the_brain_shows_how_far_it_is(server):
    server.lines = [{"status": "pulling manifest"}, {"digest": "a", "total": 2e9, "completed": 1e9}, {"digest": "b", "total": 2e9}, {"digest": "a", "total": 2e9, "completed": 2e9}, {"status": "success"}]
    told = []
    set_up.get_model("new:4b", lambda text, part: told.append((text, part)))
    assert [part for _, part in told] == [0.5, 0.25, 0.5]
    assert told[-1][0] == "Getting his brain (2.0 GB of 4.0 GB)"


def test_a_brain_that_is_there_is_not_downloaded(server):
    server.lines = [{"error": "asked for nothing"}]
    set_up.get_model("have:1b", lambda *_: None)


@pytest.mark.parametrize("lines", [[{"error": "no space"}], [{"digest": "a", "total": 5, "completed": 1}]])
def test_a_download_that_fails_says_so(server, lines):
    server.lines = lines
    with pytest.raises(RuntimeError):
        set_up.get_model("new:4b", lambda *_: None)


def test_a_wrong_or_half_ollama_is_never_started(server, monkeypatch, tmp_path):
    monkeypatch.setattr(ollama, "HOME", tmp_path / "Programs" / "Ollama")
    monkeypatch.setattr(ollama.subprocess, "run", lambda *_, **__: pytest.fail("it ran"))
    monkeypatch.setattr(ollama, "genuine", lambda file: False)
    server.body = b"MZ" * 1000
    with pytest.raises(RuntimeError, match="genuine"):
        ollama.install(lambda *_: None, lambda: None)
    server.promised = 5000
    with pytest.raises((RuntimeError, OSError)):
        ollama.install(lambda *_: None, lambda: None)


def test_a_full_disk_is_noticed_first(monkeypatch):
    monkeypatch.setattr(ollama, "find", lambda: None)
    monkeypatch.setattr(set_up, "graphics_memory", lambda: 16_000)
    monkeypatch.setattr(set_up.shutil, "disk_usage", lambda _: type("Disk", (), {"free": 3e9}))
    with pytest.raises(RuntimeError, match="3.0 GB of free space, and he needs about 12.0 GB"):
        set_up.set_up(lambda *_: None)


@pytest.mark.parametrize(
    ("card", "memory", "cores", "model"),
    [
        (16_000, 32_000, 24, "qwen3.5:4b"),  # a gaming PC
        (6_144, 16_000, 12, "qwen3.5:4b"),
        (4_096, 7_800, 8, "qwen3.5:2b"),
        (0, 16_000, 8, "qwen3.5:2b"),  # a laptop without a graphics card
        (512, 7_800, 4, "qwen3.5:2b"),
        (0, 3_900, 4, None),  # it would only fill the memory
        (0, 16_000, 2, None),
    ],
)
def test_the_brain_fits_the_pc(card, memory, cores, model):
    choice = fits_this_pc(card, memory, cores)
    assert (choice and choice[0]) == model


@pytest.mark.parametrize(("rate", "saved", "deleted"), [(60, {"model": "qwen3.5:4b", "card": True, "speeds": {"qwen3.5:4b": 60}}, []), (5, {"model": "qwen3.5:2b", "card": False, "speeds": {"qwen3.5:4b": 5, "qwen3.5:2b": 5}}, ["qwen3.5:4b"])])
def test_a_slow_brain_is_swapped_for_a_smaller_one(monkeypatch, tmp_path, rate, saved, deleted):
    gone = []
    monkeypatch.setattr("jarvis.brain_setup.SAVED", tmp_path / "brain.json")
    monkeypatch.setattr(ollama, "find", lambda: "ollama")
    monkeypatch.setattr(set_up, "running", lambda: True)
    monkeypatch.setattr(set_up, "get_model", lambda model, tell: True)
    monkeypatch.setattr(set_up, "speed", lambda model: rate)
    monkeypatch.setattr(set_up, "call", lambda path, body, method: gone.append(body["model"]))
    set_up.get_brain("qwen3.5:4b", True, lambda *_: None)
    assert json.loads((tmp_path / "brain.json").read_text()) == saved
    assert gone == deleted
