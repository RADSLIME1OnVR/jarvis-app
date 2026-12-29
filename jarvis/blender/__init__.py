"""Work in Blender by voice: rigs for characters, moves to try them, and simple building.

The other files in this folder run inside Blender. A small starter in Blender's own startup folder looks into a folder of the user for
requests. A request is one of the actions in inside.py with its values. No program text ever goes there because of something that was said.
"""

import json
import os
import re
import shutil
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from ..commands import Reply
from ..folders import special
from ..pc import CACHE, CONFIG_HOME, WINDOWS, replace
from ..process import open_detached

FOLDER = CACHE / "blender"
HERE = Path(__file__).parent
FLATPAK = "org.blender.Blender"
HOMES = [Path(os.environ.get("APPDATA", "")) / "Blender Foundation" / "Blender"] if WINDOWS else [CONFIG_HOME / "blender", Path.home() / f".var/app/{FLATPAK}/config/blender"]
STARTER = "jarvis_start_here.py"
OPENS, WORKS = 60.0, 180.0  # seconds Blender may take to open, and to do something
LISTENS = 6.0  # seconds; his part in Blender says that it's there four times a second
PATIENCE = 4.0  # after this long he says that it takes a moment
MODELS = {".glb", ".gltf", ".fbx", ".obj", ".stl", ".ply"}


tell: Callable[[str], None] = print  # says something later on
_one_at_a_time = threading.Lock()


class NoBlender(Exception):
    """Blender can't be reached."""


# ---- understanding

_A = r"(?:a |an |the |some )?"
_HIM = r"(?:it|him|her|this|that|them|this one|(?:the|my|this|that|a) (?:character|model|guy|person|player|mesh|figure|mannequin|body|dude|man|girl|boy|robot|avatar|skin|thing|object|selection|selected (?:object|character|model|mesh)))"
_RIG = r"(?:rig|skeleton|armature|bones|rigging)"
# These say what they are about, so they work everywhere.
CLEAR = [
    (re.compile(rf"^(?:auto ?rig|rig|re ?rig) {_HIM}(?: up)?(?: again)?$"), "make_rig", {}),
    (re.compile(rf"^(?:make|create|build|add|give|put|generate|do)(?: me)? (?:{_HIM} )?{_A}(?:new |full |good |working )*{_RIG}(?: (?:for|to|on|in|into|onto) {_HIM})(?: again)?$"), "make_rig", {}),
    (re.compile(rf"^(?:make|create|build|add|give|put|generate|do) {_HIM} {_A}(?:new |full |good |working )*{_RIG}$"), "make_rig", {}),
    (re.compile(rf"^(?:make|create|build|add|give me|generate|i need|i want)(?: me)? {_A}(?:new |full |good |basic |human |humanoid |person |empty )*{_RIG}(?: (?:for|of) (?:a |an )?(?:person|human|humanoid))?$"), "make_rig_or_person", {}),
    (re.compile(r"^(?:make|create|build|add|give me)(?: me)? (?:a |an )?(?:simple |basic |new |test )*(?:mannequin|dummy|test character|character to (?:test|try|practice)(?: (?:on|with|rigs? on))?)$"), "figure", {}),
    (re.compile(rf"^(?:remove|delete|take off|get rid of|undo) (?:the |his |her |my |its |that |this )?{_RIG}(?: (?:from|of|on|off) {_HIM})?$"), "remove_rig", {}),
    (re.compile(rf"^(?P<shown>show|hide)(?: me)? (?:the |his |her |my |its )?{_RIG}$"), "bones", {}),
]  # fmt: skip
# "Make him walk" can only be about a character, but he may be in a game, so then Blender has to be open.
MOVES = re.compile(rf"^(?:make|let|have) {_HIM} (?P<move>walk|run|wave|jump)(?:ing)?(?: around| again| please)*$|^(?:play |show me |add |give {_HIM} )?(?:a |the )?(?P<cycle>walk|run|walking|running|wave|waving|jump|jumping) (?:cycle|animation)(?: (?:on|to|for) {_HIM})?$|^test (?:the |his |her |my )?rig$")
REST = re.compile(rf"^(?:(?:go |put {_HIM} )?(?:back )?(?:to |in(?:to)? )?(?:the |his |her )?(?:rest|normal|t|a|default) ?pose|stop (?:the |his |her )?(?:walk(?:ing)?|run(?:ning)?|wav(?:e|ing)|jump(?:ing)?|animation|moving)(?: animation| cycle)?|make {_HIM} (?:stand still|stop(?: moving| walking| running| waving| jumping)?))$")
CONTROLS = re.compile(r"^(?:turn |switch )?(?:(?P<on>on|off) )?(?:the |his |her )?(?P<which>arm|hand|leg|foot) (?:controls?|i ?k)(?: (?P<after>on|off))?$")

COLORS = {
    "red": (0.8, 0.05, 0.05), "green": (0.1, 0.6, 0.15), "blue": (0.1, 0.25, 0.85), "yellow": (0.95, 0.8, 0.1), "orange": (0.95, 0.45, 0.05), "purple": (0.45, 0.15, 0.7), "pink": (0.95, 0.45, 0.65),
    "white": (0.95, 0.95, 0.95), "black": (0.02, 0.02, 0.02), "gray": (0.45, 0.45, 0.45), "grey": (0.45, 0.45, 0.45), "brown": (0.35, 0.2, 0.1), "cyan": (0.1, 0.8, 0.85), "gold": (0.9, 0.65, 0.2),
}  # fmt: skip
SHAPES = {
    "cube": "cube", "box": "cube", "block": "cube", "sphere": "sphere", "ball": "sphere", "cylinder": "cylinder", "tube": "cylinder", "cone": "cone", "plane": "plane", "floor": "plane", "torus": "torus", "donut": "torus", "doughnut": "torus", "ring": "torus",
    "monkey": "monkey", "monkey head": "monkey", "suzanne": "monkey", "circle": "circle", "text": "text", "camera": "camera", "light": "light", "lamp": "light", "sun": "light",
}  # fmt: skip
NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())} | {"fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "sixty": 60, "ninety": 90, "half": 0.5, "a": 1, "an": 1, "a half": 0.5, "a hundred and eighty": 180, "one eighty": 180}
_N = rf"(?P<n>\d+(?: point \d+|\.\d+)?|{'|'.join(sorted(NUMBERS, key=len, reverse=True))})"
_IT = rf"(?:{_HIM}|everything|them)"
# The rest are everyday words. They only count while Blender is in front, or with "in Blender".
BUILD = [
    (re.compile(rf"^(?:add|make|create|insert|put in|give me)(?: me)? (?:a |an |some |the |new )*(?P<shape>{'|'.join(sorted(SHAPES, key=len, reverse=True))})$"), "add"),
    (re.compile(rf"^(?:delete|remove|get rid of) {_IT}$"), "delete"),
    (re.compile(rf"^(?:duplicate|copy|clone) {_IT}$|^make a (?:copy|duplicate)(?: of {_IT})?$|^duplicate$"), "duplicate"),
    (re.compile(rf"^(?:rename|call|name) {_IT}(?: to| as)? (?P<name>.{{1,40}})$"), "rename"),
    (re.compile(r"^select (?:the |my )?(?P<name>.{1,40})$"), "select"),
    (re.compile(rf"^(?:make {_IT} |scale {_IT} )?(?:(?P<much>a lot|much|way|a bit|a little|slightly|twice as|{_N} times) )?(?P<way>bigger|larger|smaller|big|up|down)$"), "scale"),
    (re.compile(rf"^(?:turn|rotate|spin) {_IT}(?: (?:by )?{_N}(?: degrees?)?)?(?: (?P<way>left|right|around|forward|back(?:ward)?s?))?(?: (?:by )?(?P<m>\d+)(?: degrees?)?)?$"), "turn"),
    (re.compile(rf"^(?:move|push|put|slide) {_IT} (?:(?P<much>a bit|a little|a lot) )?(?:(?:by )?{_N}(?: (?P<unit>meters?|centimeters?|units?))? )?(?:to the )?(?P<way>up|down|left|right|forwards?|backwards?|back)(?: (?P<much2>a bit|a little|a lot)| (?:by )?{_N.replace('?P<n>', '?P<n2>')}(?: (?P<unit2>meters?|centimeters?|units?))?)?$"), "shift"),
    (re.compile(rf"^(?:center|put|move|stand) {_IT}(?: (?:in|to|into|on) the (?:center|middle|floor|ground))?$"), "center"),
    (re.compile(rf"^(?:make|color|colour|paint|turn) {_IT} (?P<color>{'|'.join(COLORS)})$"), "color"),
    (re.compile(rf"^(?:make {_IT} |smooth )(?:smoother|smooth|{_IT}(?: out)?|round(?:er)?)$|^(?:subdivide|smooth out) {_IT}$"), "smooth"),
    (re.compile(rf"^mirror {_IT}$|^(?:make {_IT} )?(?:symmetric(?:al)?|mirrored)$|^add a mirror(?: modifier)?$"), "mirror"),
    (re.compile(r"^(?:show me |go to |look (?:from|at) |view )?(?:the |it from the |him from the )?(?P<view>front|back|left|right|top|bottom|camera|side)(?: side)?(?: view)?$"), "look"),
    (re.compile(rf"^(?:zoom (?:in )?(?:on|to)|focus(?: on)?|look at|go to|frame) {_IT}$"), "close"),
    (re.compile(r"^(?:play|start|run)(?: the| my)? animation$"), "play"),
    (re.compile(r"^(?:stop|pause)(?: the| my)? animation$"), "stop"),
    (re.compile(r"^undo(?: (?:it|that|this))?$"), "undo"),
    (re.compile(r"^redo(?: (?:it|that|this))?$"), "redo"),
    (re.compile(rf"^save(?: (?:{_IT}|(?:my |the )?(?:file|project|work|scene)))?$"), "save"),
    (re.compile(r"^render(?: (?:it|this|that|him|a (?:picture|image|frame)|the (?:scene|picture|image)))?$"), "render"),
    (re.compile(rf"^export(?: {_IT})?(?: (?:as|to) (?:an? )?(?P<kind>fbx|f b x|glb|g l b|gltf|g l t f))?(?: for (?P<engine>unity|unreal|godot|roblox|a game|my game))?$"), "export"),
]  # fmt: skip
IMPORT = re.compile(r"^(?:import|bring in|load)(?: (?:my|the|a|that))?(?: (?P<newest>newest|latest|last|new))?(?: (?:downloaded|3 ?d))?(?: (?:model|character|mesh|file))?(?: (?:i (?:just )?downloaded|from (?:my |the )?downloads(?: folder)?))?(?: (?:called |named )(?P<name>.{2,60}))?$")
IN_BLENDER = re.compile(r"^(?:(?:in|on|with|use|using|open) blender(?: (?:and|to))? )(?P<first>.+)$|^(?P<last>.+?) (?:in|on|with|using|into) blender$")
TITLE = re.compile(r"(?:^\W*|- )blender(?: \d[\d.]*(?: \w+)?)?$|^\W*blender \[", re.IGNORECASE)  # not a video about Blender in the browser


def _number(words: str | None, usual: float) -> float:
    if not words:
        return usual
    words = words.replace(" point ", ".")
    return float(NUMBERS[words]) if words in NUMBERS else float(words)


def in_front() -> bool:
    from ..focus import active_title

    return bool(TITLE.search(active_title()))


def understand(command: str, front=in_front) -> tuple[str, dict] | None:
    """The action and its values, or None if this isn't for Blender."""
    command = re.sub(r"^(?:(?:please|can you|could you|now|ok|okay|and|jarvis) )+|(?: (?:please|now|for me))+$", "", command)
    named = IN_BLENDER.match(command)
    if named:
        command = named["first"] or named["last"]
    for pattern, action, values in CLEAR:
        if found := pattern.match(command):
            return action, values | ({"shown": found["shown"] == "show"} if action == "bones" else {})
    near = lambda: bool(named) or (listening() or is_open()) and front()  # noqa: E731
    if found := MOVES.match(command):
        name = found["move"] or {"wal": "walk", "run": "run", "wav": "wave", "jum": "jump"}.get((found["cycle"] or "walk")[:3])
        return ("move", {"name": name}) if named or listening() else None
    if REST.match(command):
        return ("rest", {}) if named or listening() and ("pose" in command or front()) else None
    if (found := CONTROLS.match(command)) and near():
        return "controls", {"which": {"hand": "arm", "foot": "leg"}.get(found["which"], found["which"]), "on": (found["on"] or found["after"]) != "off"}
    if (found := IMPORT.match(command)) and near():
        return "bring", {"name": found["name"] or ""}
    for pattern, action in BUILD:
        if (found := pattern.match(command)) and near():
            return _filled(action, found)
    return None


def _filled(action: str, found: re.Match) -> tuple[str, dict]:
    if action == "add":
        return action, {"shape": SHAPES[found["shape"]]}
    if action in ("rename", "select"):
        return action, {"name": found["name"]}
    if action == "scale":
        much = found["much"] or ""
        times = 2.0 if much == "twice as" else _number(found["n"], 2.0) if "times" in much else 2.0 if much in ("a lot", "much", "way") else 1.1 if much in ("a bit", "a little", "slightly") else 1.4
        return action, {"times": 1 / max(times, 0.01) if found["way"] in ("smaller", "down") else times}
    if action == "turn":
        degrees = _number(found["n"] or found["m"], 180.0 if found["way"] == "around" else 45.0)
        way = (found["way"] or "")[:4]
        return action, {"degrees": -degrees if way in ("righ", "back") else degrees, "axis": "X" if way in ("forw", "back") else "Z"}
    if action == "shift":
        much = found["much"] or found["much2"]
        far = {"a bit": 0.2, "a little": 0.2, "a lot": 3.0}.get(much, _number(found["n"] or found["n2"], 1.0)) * (0.01 if (found["unit"] or found["unit2"] or "").startswith("cent") else 1)
        way = found["way"]
        return action, {"way": "forward" if way.startswith("forw") else "back" if way.startswith("back") else way, "far": far}
    if action == "color":
        name = found["color"]
        return action, dict(zip(("name", "red", "green", "blue"), (name, *COLORS[name])))
    if action == "look":
        return action, {"way": "right" if found["view"] == "side" else found["view"]}
    if action == "close":
        return "look", {"way": "close"}
    if action in ("play", "stop"):
        return "play", {"on": action == "play"}
    if action in ("save", "render"):
        return action, {"folder": _home()}
    if action == "export":
        kind = (found["kind"] or "").replace(" ", "")
        return action, {"folder": _home(), "kind": "glb" if kind in ("glb", "gltf") or not kind and found["engine"] == "godot" else "fbx"}
    return action, {}


def _home() -> str:
    return str((special("documents") or Path.home() / "Documents") / "Blender")


# ---- reaching Blender


def listening() -> bool:
    """Whether a Blender with his part in it is open."""
    try:
        return time.time() - (FOLDER / "here").stat().st_mtime < LISTENS
    except OSError:
        return False


def _was_here() -> bool:
    """While Blender renders or loads, his part in it can't say anything."""
    try:
        return time.time() - (FOLDER / "here").stat().st_mtime < WORKS
    except OSError:
        return False


def is_open() -> bool:
    if WINDOWS:
        from ..windows import api

        return any(name.lower().startswith("blender") for name in api.programs().values())
    for process in Path("/proc").iterdir():
        try:
            if process.name.isdigit() and (process / "comm").read_text().strip() in ("blender", "blender-bin", "Blender"):
                return True
        except OSError:
            continue
    return False


def prepare() -> Path:
    """Put his part where Blender finds it. Returns the starter."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    FOLDER.chmod(0o700)
    for name in ("rig.py", "inside.py"):
        _put(FOLDER / name, (HERE / name).read_text(encoding="utf-8"))
    words = (HERE / "start_here.py").read_text(encoding="utf-8").replace('"@FOLDER@"', json.dumps(str(FOLDER)))
    _put(FOLDER / STARTER, words)
    for home in HOMES:
        if home.is_dir():
            for version in home.iterdir():
                if re.fullmatch(r"\d+\.\d+", version.name) and version.is_dir():
                    _put(version / "scripts" / "startup" / STARTER, words)
    return FOLDER / STARTER


def _put(file: Path, words: str) -> None:
    if file.exists() and file.read_text(encoding="utf-8") == words:
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    new = file.with_suffix(".new")
    new.write_text(words, encoding="utf-8")
    replace(new, file)


def _program() -> list[str] | None:
    if found := shutil.which("blender"):
        return [found]
    if not WINDOWS and shutil.which("flatpak") and any((home / f"flatpak/app/{FLATPAK}").exists() for home in (Path("/var/lib"), Path.home() / ".local/share")):
        return ["flatpak", "run", FLATPAK]
    if WINDOWS:
        base = Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Blender Foundation"
        if found := sorted(base.glob("Blender */blender.exe")):
            return [str(found[-1])]
    steam = [Path.home() / f"{top}/steamapps/common/Blender/blender" for top in (".local/share/Steam", ".steam/steam")]
    return next(([str(p)] for p in steam if p.exists()), None)


def _open() -> None:
    starter = prepare()
    if listening():
        return
    if is_open() and _was_here():
        raise NoBlender("Blender is busy, or it just closed. Ask me again in a moment.")
    if is_open():
        raise NoBlender("I just moved in to your Blender, but it has to start once more for that. Save your work, close Blender, and ask me again.")
    if not (program := _program()):
        raise NoBlender("I can't find Blender on this PC. It's free: sudo pacman -S blender" if not WINDOWS else "I can't find Blender on this PC. It's free, from blender.org.")
    open_detached([*program, "--python", str(starter)])
    until = time.monotonic() + OPENS
    while not listening():
        if time.monotonic() > until:
            raise NoBlender("Blender opened, but it doesn't answer me. Close it, open it again, and ask me once more.")
        time.sleep(0.2)
    time.sleep(1.0)  # until its window is there


def ask(action: str, values: dict) -> str:
    """Have Blender do one of its actions. Returns what it says about it."""
    _open()
    number = uuid.uuid4().hex
    (FOLDER / "answer.json").unlink(missing_ok=True)
    new = FOLDER / "request.new"
    new.write_text(json.dumps({"id": number, "when": time.time(), "do": action, "with": values}), encoding="utf-8")
    replace(new, FOLDER / "request.json")
    began = time.monotonic()
    while time.monotonic() - began < WORKS:
        try:
            answer = json.loads((FOLDER / "answer.json").read_text(encoding="utf-8"))
            if answer.get("id") == number:
                if "problem" in answer:
                    raise NoBlender(str(answer["problem"]))
                return str(answer.get("text", "Done."))
        except (OSError, ValueError):
            pass
        if time.monotonic() - began > 8 and (FOLDER / "request.json").exists():
            (FOLDER / "request.json").unlink(missing_ok=True)
            raise NoBlender("Blender doesn't answer. It may be busy, or waiting for you in one of its menus.")
        time.sleep(0.05)
    raise NoBlender("Blender is still working on that. Have a look there in a moment.")


# ---- what he answers


def _model(name: str) -> Path | None:
    """The model with this name, or the newest one in the downloads."""
    if name:
        from .. import finder

        words = re.sub(r" (?:dot )?(?:glb|gltf|fbx|obj|stl|ply)$", "", name)
        found = [f for f in finder.search(words) if f.suffix.lower() in MODELS]
        return found[0] if found else None
    top = special("downloads") or Path.home() / "Downloads"
    found = [f for level in ("*", "*/*") for f in top.glob(level) if f.suffix.lower() in MODELS and f.is_file()]
    return max(found, key=lambda f: f.stat().st_mtime, default=None)


def handle(command: str, said: str = "") -> Reply | None:
    if not (found := understand(command)):
        return None
    action, values = found
    if action == "bring":
        if not (file := _model(values["name"])):
            return Reply(f"I found no 3D model {'called ' + values['name'] if values['name'] else 'in your downloads'}. I can open glb, fbx, obj, stl and ply files.")
        values = {"file": str(file)}
    if action == "rename" and said and (exact := re.search(rf"{re.escape(values['name'])}(?=\W*(?:in blender\W*)?$)", said, re.IGNORECASE)):
        values = {"name": exact[0].strip(" .!?")}
    opens = not listening() and not is_open()
    answers: list[str] = []
    waited = threading.Event()

    def work() -> None:
        with _one_at_a_time:
            answers.append(_do(action, values))
        if waited.is_set():
            tell(answers[0])

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(1.0 if opens else PATIENCE)
    waited.set()  # from here on, the answer comes by itself
    if answers:
        return Reply(answers[0], important=action in ("make_rig", "make_rig_or_person", "person_rig", "save", "export", "render", "figure"))
    return Reply("Opening Blender. One moment." if opens else "Blender is on it. I'll tell you when it's done.")


def _do(action: str, values: dict) -> str:
    try:
        if action != "make_rig_or_person":
            return ask(action, values)
        try:
            return ask("make_rig", {})
        except NoBlender as error:
            if not str(error).startswith("I see no character"):
                raise
            return ask("person_rig", {})
    except NoBlender as error:
        return str(error)
    except OSError as error:
        print(f"Blender didn't work: {error}", flush=True)
        return "I couldn't reach Blender."


def is_about(command: str) -> bool:
    return understand(command) is not None



