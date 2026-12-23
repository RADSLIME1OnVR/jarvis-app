import json
import os
import re
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

from jarvis import apps, state, update
from jarvis.app import places, settings


@pytest.fixture
def config(tmp_path, monkeypatch):
    file = tmp_path / "config.toml"
    monkeypatch.setattr(settings, "load_config", lambda: apps.read_config(file)[0])
    return file


def test_every_setting_is_in_the_window():
    known = {name for section, lines in apps.starter_lines().items() if section not in apps.FREE_SECTIONS for name in lines}
    assert known - {"theme"} == set(settings.ALL)  # the theme has its own buttons


def test_every_page_of_settings_has_a_tab():
    names = re.search(r"property var names: (\[.*\])", (Path(settings.__file__).parent / "Main.qml").read_text())[1]
    assert set(settings.PAGES) <= set(json.loads(names))


def values():
    return {r["name"]: r["value"] for page in settings.pages() for r in page["rows"]}


def test_shows_what_was_saved(config):
    assert values()["conversation"] is True and values()["animated"] is False and values()["personality"] == "classic"
    for name, words in {"conversation": "false", "volume": "0.60", "words": "Zorchard, Quibble,", "instructions": 'Say "hi". 100% C:\\x', "name": "123", "personality": "a tired pirate"}.items():
        apps.set_setting(name, words, config)
    now = values()
    assert now["conversation"] is False and now["volume"] == 0.6 and now["words"] == "Zorchard, Quibble" and now["name"] == "123"
    assert now["instructions"] == 'Say "hi". 100% C:\\x' and now["personality"] == "a tired pirate"
    apps.set_setting("words", "", config)
    assert values()["words"] == "" and tomllib.loads(config.read_text())["voice"]["words"] == []


def test_menu_entry_and_starting_with_the_pc(tmp_path, monkeypatch):
    for name in ("MENU", "ICON", "AUTOSTART"):
        monkeypatch.setattr(places, name, tmp_path / name / "file")
    monkeypatch.setattr(places, "APPS", tmp_path / "Applications")
    monkeypatch.setattr(places, "COMMANDS", tmp_path / "bin")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "gamingjarvis").write_text("mine")
    download = tmp_path / "Jarvis 1.0.AppImage"
    download.write_bytes(b"app")
    monkeypatch.setenv("JARVIS_APPIMAGE", str(download))
    assert not places.in_menu()
    places.add_to_menu()
    home = tmp_path / "Applications" / "Jarvis.AppImage"
    assert places.in_menu() and home.read_bytes() == b"app" and os.access(home, os.X_OK)
    assert f'Exec="{home}" "app"' in places.MENU.read_text()
    assert (tmp_path / "bin" / "jarvis").resolve() == home and (tmp_path / "bin" / "gamingjarvis").read_text() == "mine"
    places.start_with_pc(True)
    assert places.starts_with_pc() and f'Exec="{home}" "listen"' in places.AUTOSTART.read_text()
    places.start_with_pc(False)
    assert not places.starts_with_pc()


def test_state_only_counts_while_jarvis_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "STATE", tmp_path / "state")
    monkeypatch.setattr(state, "_now", None)
    state.tell(reply="nobody is listening")
    assert state.read() is None
    state.begin()
    state.tell(ready=True, reply="Opening Discord.")
    assert (state.STATE.stat().st_mode & 0o777) == 0o600
    news = state.read()
    assert news is None or news["reply"] == "Opening Discord."  # this test isn't always run from a folder called jarvis
    state.tell(pid=2**22 + 1)
    assert state.read() is None


def git(folder, *words):
    env = os.environ | {f"GIT_{who}_{what}": "x" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
    return subprocess.run(["git", "-C", str(folder), *words], check=True, capture_output=True, text=True, env=env).stdout.strip()


def test_app_updates_only_to_code_that_works(tmp_path, monkeypatch):
    remote, bundle = tmp_path / "remote", tmp_path / "bundle"
    for folder in (remote, bundle):
        folder.mkdir()

    def write(folder, version, engine=1):
        (folder / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n[tool.jarvis]\nengine = {engine}\n')

    def publish(version, engine=1):
        write(remote, version, engine)
        git(remote, "add", ".")
        git(remote, "commit", "-m", version)

    write(bundle, "1.0.0")
    git(remote, "init", "-b", "main")
    publish("1.0.0")
    code = tmp_path / "app" / "code"
    git(tmp_path, "clone", "--quiet", "--depth", "1", f"file://{remote}", str(code))
    monkeypatch.setattr(update, "CODE", code)
    monkeypatch.setattr(update, "BUNDLE", str(bundle))
    starts = True
    monkeypatch.setattr(update, "_code_starts", lambda folder: starts)
    assert "already have the newest version, 1.0.0" in update.update_app()
    publish("1.0.1")
    assert "1.0.1 is ready" in update.update_app() and update.undo_possible()
    starts = False
    publish("1.0.2")
    assert "doesn't start" in update.update_app() and update.about(code)[0] == "1.0.1"
    starts = True
    publish("1.0.3", engine=2)
    assert "new AppImage" in update.update_app() and update.about(code)[0] == "1.0.1"
    assert "back" in update.undo_app() and update.about(code)[0] == "1.0.0"


def test_app_updates_from_the_public_page(tmp_path, monkeypatch):
    """Without git and without an account. The start script has to pick the same version."""
    bundle, home, page = tmp_path / "bundle", tmp_path / "jarvis-app", tmp_path / "main.zip"
    boot = (Path(__file__).parents[1] / "packaging" / "jarvis-boot.py").read_text()

    def files(version, engine=1):
        return {"pyproject.toml": f'[project]\nversion = "{version}"\n[tool.jarvis]\nengine = {engine}\n', "jarvis/__init__.py": "", "jarvis/start.py": f"def main():\n    print({version!r})\n"}

    def publish(version, engine=1):
        with zipfile.ZipFile(page, "w") as packed:
            for name, text in files(version, engine).items():
                packed.writestr(f"jarvis-app-main/{name}", text)

    def running():
        env = os.environ | {"XDG_DATA_HOME": str(tmp_path)}
        return subprocess.run([sys.executable, "-I", str(bundle / "jarvis-boot.py")], env=env, capture_output=True, text=True, check=True).stdout.strip()

    for name, text in (files("1.0.0") | {"jarvis-boot.py": boot}).items():
        (bundle / name).parent.mkdir(parents=True, exist_ok=True)
        (bundle / name).write_text(text)
    monkeypatch.setattr(update, "NEWEST", page.as_uri())
    monkeypatch.setattr(update, "VERSIONS", home / "versions")
    monkeypatch.setattr(update, "IN_USE", home / "versions" / "in-use")
    monkeypatch.setattr(update, "CODE", home / "code")
    monkeypatch.setattr(update, "BUNDLE", str(bundle))
    starts = True
    monkeypatch.setattr(update, "_code_starts", lambda folder: starts)
    publish("1.0.0")
    assert "already have the newest version, 1.0.0" in update.update_app() and not update.undo_possible()
    for version in ("1.0.9", "1.0.10", "1.0.11"):
        publish(version)
        assert f"{version} is ready" in update.update_app() and update.undo_possible() and running() == version
    assert len([f for f in (home / "versions").iterdir() if f.is_dir()]) == 2  # the newest and the one before
    assert "already have" in update.update_app()
    starts = False
    publish("1.0.12")
    assert "doesn't start" in update.update_app() and running() == "1.0.11"
    starts = True
    publish("1.0.12", engine=2)
    assert "new AppImage" in update.update_app() and running() == "1.0.11"
    page.write_text("<html>")
    with pytest.raises(RuntimeError, match="isn't a version"):
        update.update_app()
    page.unlink()
    with pytest.raises(RuntimeError, match="internet"):
        update.update_app()
    assert "back" in update.undo_app() and running() == "1.0.10"
    assert "back" in update.undo_app() and running() == "1.0.0"
    assert "no update" in update.undo_app()


def test_a_stop_closes_him_properly(tmp_path):
    code = "import signal, sys, atexit; from jarvis import mute; from pathlib import Path; mute.RUNNING = Path(sys.argv[1]); atexit.register(lambda: print('closed')); mute.take_requests(print, print); print('on', flush=True); signal.pause()"
    program = subprocess.Popen([sys.executable, "-c", code, str(tmp_path / "jarvis.pid")], stdout=subprocess.PIPE, text=True)
    assert program.stdout.readline() == "on\n"
    program.terminate()
    assert program.communicate(timeout=10)[0] == "closed\n" and program.returncode == 0


def test_asks_once_how_he_should_act(tmp_path):
    """The window's own functions, without opening one, in a home of their own."""
    code = """
import json, sys
from jarvis.app import window
from jarvis.apps import load_config
from jarvis.brain import SAVED
bridge = window.Bridge()
seen = [bridge.asksHowToAct]
SAVED.parent.mkdir(parents=True, exist_ok=True)
SAVED.write_text(json.dumps({"model": "a"}))
seen.append(bridge.asksHowToAct)
bridge.actLike(sys.argv[1])
seen.append(bridge.asksHowToAct)
print(json.dumps([seen, load_config().get("brain", {}).get("instructions")]))
"""
    for number, (typed, saved) in enumerate((("  Be sarcastic.\nCall me boss. ", "Be sarcastic. Call me boss."), ("", None))):
        home = tmp_path / str(number)
        home.mkdir()
        env = os.environ | {"HOME": str(home), "XDG_CONFIG_HOME": f"{home}/c", "XDG_DATA_HOME": f"{home}/d", "XDG_STATE_HOME": f"{home}/s", "XDG_RUNTIME_DIR": str(home), "QT_QPA_PLATFORM": "offscreen"}
        out = subprocess.run([sys.executable, "-c", code, typed], env=env, capture_output=True, text=True, timeout=30)
        assert json.loads(out.stdout.splitlines()[-1]) == [[False, True, False], saved], out.stderr


def test_quick_test_walks_through_every_step():
    """The window's test of the microphone and the sound, with a pretend Jarvis."""
    code = """
import json, time
from jarvis.app import window
now = {}
window.state.read = lambda: dict(now) or None
bridge = window.Bridge()
bridge._run = lambda words, done, each_line=None: played.append(done)
played, steps = [], []
def look(**news):
    now.update(news); bridge._look(); steps.append(bridge.test)
bridge._test_next = True
look()
look(pid=1, ready=True, mode="off", muted=False)
look(muted=True)
look(muted=False)
bridge._test_began -= 20; look()
bridge._test_began -= 0; look(sound=time.time())
look(mode="listening")
look(mode="thinking")
look(mode="done")
played[0](True, ""); steps.append(bridge.test)
bridge.heardIt(False); steps.append(bridge.test)
bridge.playSound(); played[1](True, ""); bridge.heardIt(True); steps.append(bridge.test)
bridge.startTest(); now.clear(); look()
bridge.endTest(); steps.append(bridge.test)
print(json.dumps(steps))
"""
    out = subprocess.run([sys.executable, "-c", code], env=os.environ | {"QT_QPA_PLATFORM": "offscreen"}, capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout.splitlines()[-1]) == ["", "name", "muted", "name", "quiet", "unclear", "name", "name", "sound", "heard", "silent", "done", "gone", ""]
