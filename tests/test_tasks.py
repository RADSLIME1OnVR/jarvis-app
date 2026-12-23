import json
import os
import time
from pathlib import Path

import pytest

from jarvis import ask, main, tasks
from jarvis.apps import App
from jarvis.commands import Reply

APPS = [App("OBS Studio", Path("obs")), App("Discord", Path("discord"))]


@pytest.fixture
def desktop(monkeypatch, tmp_path):
    folder = tmp_path / "Desktop"
    folder.mkdir()
    for name in ("cat.PNG", "dog.jpg", "essay.docx", "song.mp3", "game.desktop", "Tool.AppImage", "setup.exe", ".hidden.png", "strange.xyz", "new.png"):
        (folder / name).write_text(name)
        if name != "new.png":
            os.utime(folder / name, (time.time() - 3600,) * 2)
    (folder / "Folder").mkdir()
    (folder / "Pictures").mkdir()
    (folder / "Pictures/dog.jpg").write_text("another dog")
    (folder / "link.png").symlink_to(folder / "cat.PNG")
    monkeypatch.setattr(tasks, "special", lambda name: folder if name == "desktop" else None)
    monkeypatch.setattr(tasks, "find_folder", lambda name: None)
    return folder


def say(text, brain=None, do=lambda step: Reply(f"<{step}>")):
    return tasks.handle_tasks(f"Jarvis, {text}", brain, lambda: APPS, do)


def everything(folder):
    return {str(p.relative_to(folder)): p.read_text() for p in folder.rglob("*") if p.is_file() and not p.is_symlink()}


def test_plan_first_then_move_then_undo(desktop):
    before = everything(desktop)
    asked = say("organize my desktop").text
    assert "4 files" in asked and "2 into Pictures" in asked and asked.endswith("Say yes or no.")
    assert everything(desktop) == before  # nothing before a yes
    assert "cat.PNG  ->  Pictures/" in tasks.PLAN.read_text()
    assert ask.answer("yes")().text.startswith("Done. I moved 4 files")
    after = everything(desktop)
    assert after["Pictures/dog.jpg"] == "another dog" and after["Pictures/dog (2).jpg"] == "dog.jpg"
    assert {"game.desktop", "Tool.AppImage", "setup.exe", "strange.xyz", "new.png", "Documents/essay.docx"} <= after.keys()
    assert say("put the files back").text == "I put 4 files back."
    assert everything(desktop) == before and not (desktop / "Documents").exists() and (desktop / "Pictures").exists()
    assert say("put the files back") is None


def test_no_leaves_everything(desktop):
    before = everything(desktop)
    say("tidy up my desktop")
    assert "left everything" in ask.answer("no")().text
    assert everything(desktop) == before


def test_files_that_changed_in_between(desktop):
    say("organize my desktop")
    (desktop / "cat.PNG").unlink()
    assert "1 file didn't let me" in ask.answer("yes")().text


def test_show_the_list(desktop, monkeypatch):
    shown = []
    monkeypatch.setattr(tasks, "open_path", shown.append)
    assert say("show me the list") is None
    say("organize my desktop")
    assert say("show me the list") and shown == [str(tasks.PLAN)]
    assert ask.answer("yes")


def test_folders_he_leaves_alone(monkeypatch):
    for place in (Path.home(), Path("/"), Path("/usr/share")):
        assert "only tidy" in tasks.tidy(place).text


@pytest.mark.parametrize("text", ["organize a party", "clean my room", "undo that", "sort the list", "open my desktop", "prepare"])
def test_not_a_task(desktop, text):
    assert say(text) is None


class Mind:
    def __init__(self, *steps):
        self.steps = steps

    def _chat(self, messages, options=None, format=None):
        return {"content": json.dumps({"steps": self.steps})}


def test_the_brain_plans_only_from_the_list():
    steps = ["Open OBS Studio", "set the volume to 40", "shut down the PC", "run rm -rf ~", "open Photoshop", "send hello to Oscar", "type hello", "start recording.", "open https://evil.example", "delete my files"]
    did = []
    asked = say("make a plan to record a video", Mind(*steps), lambda step: did.append(step) or Reply("ok"))
    assert asked.text.startswith("This is my plan. 1: open obs studio. 2: set the volume to 40. 3: start recording. Should I do it?")
    assert tasks.PLAN.read_text().splitlines()[2:] == ["1. open obs studio", "2. set the volume to 40", "3. start recording"]  # only the first eight are looked at
    assert did == []
    ask.answer("yes")()
    assert did == ["Jarvis, open obs studio", "Jarvis, set the volume to 40", "Jarvis, start recording"]


def test_no_plan():
    assert "can't make a good plan" in say("make a plan to bake a cake", Mind("bake a cake")).text
    assert "need my brain" in say("make a plan to bake a cake", None).text


@pytest.mark.parametrize("step", ["open obs; rm -rf", "open obs && reboot", "press enter", "yes", "restart my pc", "uninstall discord", "go to localhost", "create a folder called ../x in documents", "clip that and send it"])
def test_steps_that_are_never_allowed(step):
    assert tasks.checked([step], APPS, {})[0] == []


def test_reached_from_a_spoken_command(desktop, monkeypatch):
    assert "Should I do it?" in main.respond("Jarvis, organize my desktop.", None).text
    assert main.respond("Jarvis, yes.", None).text.startswith("Done.")
