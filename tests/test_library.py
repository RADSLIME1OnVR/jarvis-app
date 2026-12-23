import os

import pytest

from jarvis import library
from jarvis.brain import NoBrain


@pytest.fixture
def notes(monkeypatch, tmp_path):
    folder = tmp_path / "home/School"
    (folder / "History").mkdir(parents=True)
    (folder / "History/castles.md").write_text("Castles were built with thick walls.\n\nThe moat kept attackers away from the walls.")
    (folder / "biology.txt").write_text("Plants make sugar from light. This is called photosynthesis.")
    (folder / ".secret.txt").write_text("castles hidden")
    chosen = [folder]
    monkeypatch.setattr(library, "folders", lambda: list(chosen))
    monkeypatch.setattr(library, "_change", lambda new: chosen.__setitem__(slice(None), new))
    monkeypatch.setattr(library, "find_folder", lambda name: {"school": folder, "work": tmp_path / "home/Work"}.get(name))
    return folder


class Mind:
    def work_on(self, task, copied, what=""):
        self.seen = task, copied
        return "The moat did."


def test_reads_only_what_changed(notes):
    assert library.refresh() == (2, 0)
    assert library.refresh() == (2, 0)
    assert [f.name for f, _ in library.search("what about the castle walls?")] == ["castles.md"]
    (notes / "biology.txt").write_text("Frogs are amphibians.")
    os.utime(notes / "biology.txt", (1, 1))
    (notes / "History/castles.md").unlink()
    assert library.refresh() == (1, 0)
    assert library.search("castles") == [] and library.search("photosynthesis") == [] and library.search("frog")


@pytest.mark.parametrize("text", ["what do my notes say about the moat", "according to my notes, what kept attackers away", "search my library for moat", "what kept attackers away in my notes"])
def test_questions(notes, text):
    mind = Mind()
    reply = library.handle_library(f"Jarvis, {text}?", mind)
    assert reply.text == "The moat did. I looked in castles." and reply.private
    assert "moat kept attackers" in mind.seen[1] and "hidden" not in mind.seen[1]


def test_without_a_brain_or_an_answer(notes):
    assert library.handle_library("what do my notes say about photosynthesis", None).text.startswith("In biology: Plants make sugar")
    assert library.handle_library("what do my notes say about volcanoes", None).text == "I found nothing about that in your files."

    class Gone:
        def work_on(self, *_):
            raise NoBrain("off")

    assert "castles.md" in library.handle_library("what do my notes say about the moat", Gone()).text


def test_folders_by_voice(notes, monkeypatch):
    monkeypatch.setattr(library.threading, "Thread", lambda target, daemon: type("Now", (), {"start": lambda self: target()})())
    assert "already" in library.handle_library("add my school folder to your library", None).text
    assert "added Work" in library.handle_library("add my work folder to your library", None).text
    assert "couldn't find" in library.handle_library("add my secret folder to your library", None).text
    assert "2 files" in library.handle_library("what's in your library", None).text
    assert "out of my library" in library.handle_library("remove school from your library", None).text
    assert library.search("photosynthesis") == []
    assert (notes / "biology.txt").exists()


def test_the_setting_is_written(monkeypatch):
    saved = []
    monkeypatch.setattr(library, "set_setting", lambda name, words: saved.append((name, words)))
    library._change([library.Path.home() / "Notes", library.Path("/data/more")])
    library._change([])
    assert saved == [("library", "~/Notes,/data/more"), ("library", ",")]


@pytest.mark.parametrize("text", ["what is a black hole", "add milk to my list", "what is in the news", "search my files for cats", "remember that my notes are blue"])
def test_other_questions(monkeypatch, text):
    monkeypatch.setattr(library, "folders", list)
    assert library.handle_library(text, None) is None
