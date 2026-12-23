import pytest

from jarvis import history, memory
from jarvis.screen import poses


@pytest.fixture(autouse=True)
def own_files(monkeypatch, tmp_path):
    """Tests must never read or change the real memory and history."""
    monkeypatch.setattr(memory.Memory.__init__, "__defaults__", (tmp_path / "memory.json",))
    monkeypatch.setattr(memory.ChatMemory.__init__, "__defaults__", (tmp_path / "chat.json",))
    monkeypatch.setattr(history, "LOG", tmp_path / "history.log")
    monkeypatch.setattr(poses, "FOLDER", tmp_path / "tenna")
