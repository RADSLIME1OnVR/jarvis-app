import subprocess

import pytest

from jarvis import history, update


@pytest.fixture
def log(monkeypatch, tmp_path):
    monkeypatch.setattr(history, "LOG", tmp_path / "state" / "history.log")
    return history.LOG


def test_history_shows_the_last_commands_and_errors(log):
    assert history.recent() == "Nothing yet."
    for i in range(5):
        history.note(f"command {i}", "Done.")
    try:
        1 / 0
    except ZeroDivisionError as error:
        history.note_error("doing math", error)
    shown = history.recent(2)
    assert "command 4" in shown and "command 3" not in shown and "test_reliability.py" in shown
    assert log.stat().st_mode & 0o077 == 0


def test_history_stays_small(log, monkeypatch):
    monkeypatch.setattr(history, "LARGEST", 1000)
    for i in range(200):
        history.note(f"command {i}", "Done.")
    assert log.stat().st_size < 1200 and "command 199" in history.recent(1)


@pytest.fixture
def copies(monkeypatch, tmp_path):
    """A published Jarvis and the user's copy of it."""

    def git(where, *words):
        name = ["-c", "user.name=a", "-c", "user.email=a@b"]
        return subprocess.run(["git", "-C", str(where), *name, *words], check=True, capture_output=True, text=True).stdout.strip()

    published, copy = tmp_path / "published", tmp_path / "copy"
    published.mkdir()
    git(published, "init", "-q")

    def publish(text):
        (published / "code").write_text(text)
        git(published, "add", "code")
        git(published, "commit", "-qm", text)

    publish("one")
    subprocess.run(["git", "clone", "-q", str(published), str(copy)], check=True)
    monkeypatch.setattr(update, "HOME", copy)
    monkeypatch.setattr(update, "_install", lambda: None)
    monkeypatch.setattr(update, "_starts", lambda: (copy / "code").read_text() != "broken")
    return publish, lambda: (copy / "code").read_text()


def test_an_update_can_be_undone_and_done_again(copies):
    publish, installed = copies
    assert "no update" in update.undo()
    publish("two")
    assert "up to date" in update.update() and installed() == "two"
    update.update()  # nothing new, so undo still means the version before "two"
    assert "back" in update.undo() and installed() == "one"
    update.update()
    assert installed() == "two"


def test_a_version_that_does_not_start_is_undone_by_itself(copies):
    publish, installed = copies
    publish("broken")
    assert "went back" in update.update() and installed() == "one"
    publish("fixed")
    update.update()
    assert installed() == "fixed"
