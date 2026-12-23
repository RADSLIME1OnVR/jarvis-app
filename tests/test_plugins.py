import pytest

from jarvis import plugins
from jarvis.commands import Reply


@pytest.fixture
def folder(monkeypatch):
    monkeypatch.setattr(plugins, "load_config", lambda: {"extras": {"plugins": True}})
    monkeypatch.setattr(plugins, "note_error", lambda *a: None)
    for kept in (plugins._skills, plugins._seen, plugins.problems):
        kept.clear()
    return plugins.make_folder()


def say(text):
    return plugins.handle_plugins(f"Jarvis, {text}", lambda step: Reply(f"<{step}>"))


def test_the_example_works(folder):
    assert say("roll the dice").text.startswith("You rolled a ")
    assert say("flip a coin for pizza").text.endswith("for pizza.")
    assert say("movie time").text == "<Jarvis, open youtube>"
    assert say("what plugins do I have").text == "Your plugins: example."
    assert say("roll the window") is None


def test_off_until_the_user_wants_them(folder, monkeypatch):
    monkeypatch.setattr(plugins, "load_config", dict)
    (folder / "bad.py").write_text("raise SystemExit")
    assert say("roll the dice") is None and "off" in say("list my plugins").text
    assert not plugins._seen  # nothing was even read


def test_mistakes_stay_in_the_plugin(folder):
    (folder / "broken.py").write_text("def oops(:")
    (folder / "wrong.py").write_text("from jarvis.plugins import command\n@command('divide')\ndef divide(): return 1 / 0\n")
    assert say("roll the dice")
    assert "broken" in say("list my plugins").text
    assert "ZeroDivisionError" in say("divide").text


def test_saved_changes_count(folder):
    file = folder / "hello.py"
    file.write_text("from jarvis.plugins import command\n@command('greet')\ndef a(): return 'one'\n")
    assert say("greet").text == "one"
    file.write_text("from jarvis.plugins import command\n@command('greet')\ndef a(): return 'three'\n")
    plugins._seen[file] = 0
    assert say("greet").text == "three"
    file.unlink()
    assert say("greet") is None


def test_a_plugin_that_never_ends(folder, monkeypatch):
    monkeypatch.setattr(plugins, "PATIENCE", 0.05)
    (folder / "slow.py").write_text("import time\nfrom jarvis.plugins import command\n@command('wait')\ndef a(): time.sleep(1)\n")
    assert "still busy" in say("wait").text
