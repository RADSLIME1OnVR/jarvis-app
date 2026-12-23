from pathlib import Path

import pytest

from jarvis import workspaces
from jarvis.apps import App

APPS = [App("Kate", Path("org.kde.kate.desktop")), App("Vesktop", Path("dev.vencord.Vesktop.desktop"), "vesktop"), App("Terraria", Path("x.desktop"), "steam_app_105600", link="steam://rungameid/105600")]


def window(name, title="", **more):
    return {"names": [name], "title": title or name, "place": [0, 0, 800, 600], "small": False, "whole": False, "big": False, "desktop": "", **more}


@pytest.fixture
def desk(monkeypatch, tmp_path):
    seen = {"open": [], "launched": [], "put": []}
    monkeypatch.setattr(workspaces, "FILE", tmp_path / "workspaces.json")
    monkeypatch.setattr(workspaces, "open_windows", lambda: seen["open"])
    monkeypatch.setattr(workspaces, "put", lambda wanted: seen["put"].append(wanted) or len(wanted))
    monkeypatch.setattr(workspaces, "launch", lambda app: seen["launched"].append(app.name))
    monkeypatch.setattr(workspaces.threading, "Thread", lambda target, args, daemon: type("Now", (), {"start": lambda self: target(*args)})())
    monkeypatch.setattr(workspaces.time, "sleep", lambda s: None)
    return seen


def ask(text):
    return workspaces.handle_workspaces(f"Jarvis, {text}", APPS)


def test_save_and_restore(desk):
    desk["open"] = [window("org.kde.kate", "notes.txt"), window("vesktop", "Discord", big=True), window("steam_app_105600", "Terraria"), window("plasmashell")]
    assert ask("save my workspace as editing").text.startswith("Saved your editing workspace: Kate and Vesktop.")
    desk["open"] = [window("vesktop", "Discord")]
    assert ask("restore my editing workspace").text == "Restoring your editing workspace. Opening Kate."
    assert desk["launched"] == ["Kate"]  # Discord was still open, and the game doesn't start by itself
    assert [w["app"] for w in desk["put"][-1]] == ["Kate", "Vesktop"]


def test_saving_again_replaces_it_and_it_can_be_deleted(desk):
    desk["open"] = [window("vesktop")]
    ask("save my workspace as School")
    desk["open"] = [window("org.kde.kate")]
    ask("save my workspace as school")
    assert ask("what workspaces do I have").text == "School: Kate."
    assert "deleted" in ask("delete my school workspace").text
    assert "no school workspace" in ask("restore my school workspace").text


def test_nothing_to_save_and_a_broken_file(desk):
    assert "no open windows" in ask("save my workspace").text
    workspaces.FILE.write_text("{oops")
    assert "no usual workspace" in ask("restore my workspace").text


@pytest.mark.parametrize("text", ["open the steam setup", "open discord", "save this", "start my setup", "remember that my setup is new", "restore the window"])
def test_other_commands_are_left_alone(desk, text):
    assert ask(text) is None
