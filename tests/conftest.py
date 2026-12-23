import pytest

from jarvis import games, history, memory, sessions
from jarvis.brain import Brain
from jarvis.screen import poses


@pytest.fixture(autouse=True)
def own_files(monkeypatch, tmp_path):
    """Tests must never read or change the real memory and history."""
    monkeypatch.setattr(memory.Memory.__init__, "__defaults__", (tmp_path / "memory.json",))
    monkeypatch.setattr(memory.ChatMemory.__init__, "__defaults__", (tmp_path / "chat.json",))
    monkeypatch.setattr(history, "LOG", tmp_path / "history.log")
    monkeypatch.setattr(poses, "FOLDER", tmp_path / "tenna")
    monkeypatch.setattr(sessions, "FILE", tmp_path / "sessions.jsonl")
    monkeypatch.setattr(games, "_now", None)
    monkeypatch.setattr(Brain, "_options", lambda self: self.options)  # tests don't depend on how busy this PC is
