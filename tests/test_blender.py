import json
import re
import threading
import time

import pytest

from jarvis import blender, experimental
from jarvis.apps import normalize


@pytest.fixture
def closed(monkeypatch, tmp_path):
    monkeypatch.setattr(blender, "FOLDER", tmp_path / "blender")
    monkeypatch.setattr(blender, "HOMES", [tmp_path / "config"])
    monkeypatch.setattr(blender, "is_open", lambda: False)
    monkeypatch.setattr(blender, "_home", lambda: "/models")
    return tmp_path


@pytest.fixture
def opened(closed, monkeypatch):
    """A pretend Blender that answers with what it was asked."""
    blender.prepare()
    monkeypatch.setattr(blender, "is_open", lambda: True)
    asked, stop = [], threading.Event()
    (blender.FOLDER / "here").touch()

    def loop():
        while not stop.is_set():
            (blender.FOLDER / "here").touch()
            file = blender.FOLDER / "request.json"
            if file.exists():
                wish = json.loads(file.read_text())
                file.unlink()
                asked.append((wish["do"], wish["with"]))
                nobody = wish["do"] == "make_rig" and stop.nobody
                (blender.FOLDER / "answer.new").write_text(json.dumps({"id": wish["id"]} | ({"problem": "I see no character."} if nobody else {"text": "Done it."})))
                (blender.FOLDER / "answer.new").replace(blender.FOLDER / "answer.json")
            time.sleep(0.01)

    stop.nobody = False
    thread = threading.Thread(target=loop)
    thread.start()
    yield asked, stop
    stop.set()
    thread.join()


@pytest.mark.parametrize(
    "said, action, values",
    [
        ("Rig this character.", "make_rig", {}),
        ("Make a rig for my character", "make_rig", {}),
        ("Give him a skeleton", "make_rig", {}),
        ("Can you rig my model?", "make_rig", {}),
        ("Make me a rig in Blender", "make_rig_or_person", {}),
        ("Make a mannequin", "figure", {}),
        ("Make him walk in Blender", "move", {"name": "walk"}),
        ("Play the running animation in Blender", "move", {"name": "run"}),
        ("In Blender, make him stand still", "rest", {}),
        ("Hide the bones", "bones", {"shown": False}),
        ("Turn on the arm controls in Blender", "controls", {"which": "arm", "on": True}),
        ("Turn the leg controls off in Blender", "controls", {"which": "leg", "on": False}),
        ("Add a cube in Blender", "add", {"shape": "cube"}),
        ("Make it twice as big in Blender", "scale", {"times": 2.0}),
        ("Make it a bit smaller in Blender", "scale", {"times": 1 / 1.1}),
        ("Rotate it 45 degrees in Blender", "turn", {"degrees": 45.0, "axis": "Z"}),
        ("Move it 2 meters to the left in Blender", "shift", {"way": "left", "far": 2.0}),
        ("Move it up 50 centimeters in Blender", "shift", {"way": "up", "far": 0.5}),
        ("Export it for Unity in Blender", "export", {"folder": "/models", "kind": "fbx"}),
        ("Export it as GLB in Blender", "export", {"folder": "/models", "kind": "glb"}),
        ("Import my newest model in Blender", "bring", {"name": ""}),
        ("Import the model called castle in Blender", "bring", {"name": "castle"}),
        ("Undo that in Blender", "undo", {}),
    ],
)
def test_what_he_understands(closed, said, action, values):
    assert blender.understand(normalize(said), lambda: False) == (action, pytest.approx(values) if action in ("scale", "shift") else values)


@pytest.mark.parametrize("said", ["Undo", "Delete it", "Save", "Make it bigger", "Add a cube", "Play the animation", "Select all", "Turn it up", "Make him walk", "Rest pose", "Stop moving", "Go to camera", "Open Blender", "What is Blender?", "Search for rigs in Blender", "Close Blender", "The election was rigged", "Make a build in Blender Studio"])  # fmt: skip
def test_everyday_words_are_not_for_blender(closed, said):
    assert blender.understand(normalize(said), lambda: False) is None


@pytest.mark.parametrize("said, action", [("Undo", "undo"), ("Delete it", "delete"), ("Add a sphere", "add"), ("Make it red", "color"), ("Front view", "look"), ("Make him jump", "move"), ("Stop moving", "rest"), ("Save my project", "save")])
def test_in_front_the_short_words_are_enough(opened, said, action):
    assert blender.understand(normalize(said), lambda: True)[0] == action
    assert blender.understand("open discord", lambda: True) is None and blender.understand("skip this song", lambda: True) is None


@pytest.mark.parametrize("title, is_it", [("(Unsaved) - Blender 5.0.1", True), ("* castle [/home/me/castle.blend] - Blender 4.5 LTS", True), ("Blender", True), ("Blender [/home/me/castle.blend]", True), ("Rigging in Blender 5 for beginners - YouTube — Mozilla Firefox", False), ("How to use Blender - YouTube", False), ("", False)])
def test_whether_blender_is_in_front(title, is_it):
    assert bool(blender.TITLE.search(title)) is is_it


def test_he_moves_into_every_blender(closed):
    for version in ("4.5", "5.0", "cache"):
        (closed / "config" / version).mkdir(parents=True)
    blender.prepare()
    found = sorted(str(f.relative_to(closed / "config")) for f in (closed / "config").rglob("*.py"))
    assert found == [f"{v}/scripts/startup/{blender.STARTER}" for v in ("4.5", "5.0")]
    words = (closed / "config/5.0/scripts/startup" / blender.STARTER).read_text()
    assert json.dumps(str(blender.FOLDER)) in words and "@FOLDER@" not in words
    compile(words, "start", "exec")
    assert blender.FOLDER.stat().st_mode & 0o077 == 0


def test_blender_does_it(opened):
    asked, stop = opened
    assert experimental.handle_experimental("Jarvis, rename it to Big Box in Blender").text == "Done it."
    assert asked[-1] == ("rename", {"name": "Big Box"})
    stop.nobody = True
    assert experimental.handle_experimental("Jarvis, make me a rig").text == "Done it."
    assert [a for a, _ in asked[-2:]] == ["make_rig", "person_rig"]
    assert blender.handle("rig this character").text == "I see no character."
    assert experimental.is_about("Jarvis, rig this character")


def test_a_blender_he_has_not_moved_into(closed, monkeypatch):
    monkeypatch.setattr(blender, "is_open", lambda: True)
    assert "start once more" in blender.handle("rig this character").text


def test_no_blender_on_this_pc(closed, monkeypatch):
    monkeypatch.setattr(blender, "_program", lambda: None)
    assert "can't find Blender" in blender.handle("rig this character").text


def test_opening_blender_takes_a_moment(closed, monkeypatch):
    done, told = threading.Event(), []
    monkeypatch.setattr(blender, "ask", lambda action, values: done.wait(5) and "Here is a rig.")
    monkeypatch.setattr(blender, "tell", lambda words: (told.append(words), done.clear()))
    assert blender.handle("rig this character").text == "Opening Blender. One moment."
    done.set()
    until = time.monotonic() + 3
    while not told and time.monotonic() < until:
        time.sleep(0.01)
    assert told == ["Here is a rig."]


def test_every_action_exists_in_blender():
    inside = (blender.HERE / "inside.py").read_text()
    for action in {a for _, a, _ in blender.CLEAR} | {a for _, a in blender.BUILD} | {"move", "rest", "controls", "bring", "person_rig"}:
        name = {"make_rig_or_person": "make_rig", "close": "look", "stop": "play"}.get(action, action)
        assert re.search(rf"\b{name}\b", inside), action
