"""The user's own skills: small Python files in the plugins folder, next to the config file.

    from jarvis.plugins import command, do

    @command("roll (?:a|the) dice")
    def roll():
        return f"You rolled a {random.randint(1, 6)}."

A plugin can do everything the user can, so they are off until the user turns them on. Jarvis never writes or downloads one himself.
"""

import importlib.util
import re
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .apps import CONFIG, load_config
from .commands import Reply, strip_wake_word
from .history import note_error

FOLDER = CONFIG.with_name("plugins")
PATIENCE = 20  # seconds; then he goes on without its answer
LIST = re.compile(r"^(?:what|which|list|show)(?: me)?(?: my| the| your)? plugins(?: (?:do i have|do you have|are there|are on|are loaded))?$")
OPEN = re.compile(r"^(?:please )?open (?:my |the |your )?plugins?(?: folder)?$")
EXAMPLE = '''"""An example plugin. Change it, or copy it to make your own. Jarvis notices when you save.

Each @command has the words to listen for, in small letters and without commas or dots.
What the function returns is what Jarvis answers.
"""

import random

from jarvis.plugins import command, do


@command("roll (?:a|the) dice")
def roll():
    return f"You rolled a {random.randint(1, 6)}."


# Part of the sentence can go into the function: (?P<name>...) becomes the argument called name.
@command("flip a coin for (?P<what>.+)")
def flip(what):
    return f"{random.choice(['Heads', 'Tails'])} for {what}."


# do() gives Jarvis any command, as if you had said it.
@command("movie time")
def movie():
    do("set the volume to 60")
    return do("open youtube")
'''


@dataclass(frozen=True)
class Skill:
    words: re.Pattern
    run: Callable[..., object]
    plugin: str


_skills: dict[Path, list[Skill]] = {}
_seen: dict[Path, int] = {}
problems: dict[str, str] = {}
_loading: list[Skill] | None = None
_lock = threading.Lock()
_do: Callable[[str], Reply] | None = None


def command(words: str) -> Callable[[Callable], Callable]:
    """Use this above a function to say which words it is for."""

    def keep(function: Callable) -> Callable:
        if _loading is not None:
            _loading.append(Skill(re.compile(words, re.IGNORECASE), function, ""))
        return function

    return keep


def do(words: str) -> str:
    """Give Jarvis a command from a plugin. Returns his answer."""
    if _do is None:
        raise RuntimeError("do() only works while a command is running")
    return _do(f"Jarvis, {words}").text


def on() -> bool:
    return load_config().get("extras", {}).get("plugins") is True


def _look() -> None:
    """Load new and changed files."""
    global _loading
    files = {f: f.stat().st_mtime_ns for f in sorted(FOLDER.glob("*.py")) if not f.name.startswith("_")} if FOLDER.is_dir() else {}
    for gone in _seen.keys() - files.keys():
        del _seen[gone]
        _skills.pop(gone, None)
        problems.pop(gone.stem, None)
    for file, changed in files.items():
        if _seen.get(file) == changed:
            continue
        _seen[file] = changed
        problems.pop(file.stem, None)
        _loading = []
        try:
            name = f"jarvis_plugin_{file.stem}"
            spec = importlib.util.spec_from_file_location(name, file)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            exec(compile(file.read_bytes(), str(file), "exec"), module.__dict__)  # not the usual way, which can use an old copy
            _skills[file] = [Skill(s.words, s.run, file.stem) for s in _loading]
        except (Exception, SystemExit) as error:  # a mistake in a plugin must not stop Jarvis
            _skills[file] = []
            problems[file.stem] = f"{type(error).__name__}: {error}"
            note_error(f"loading the plugin {file.name}", error)
            print(f"The plugin {file.name} has a mistake: {problems[file.stem]}", flush=True)
        finally:
            _loading = None


def _find(spoken: str) -> tuple[Skill, dict] | None:
    if not on():
        return None
    with _lock:
        _look()
        return next(((s, m.groupdict()) for skills in list(_skills.values()) for s in skills if (m := s.words.fullmatch(spoken))), None)


def is_about(spoken: str) -> bool:
    return bool(LIST.match(spoken) or OPEN.match(spoken) or _find(spoken))


def make_folder() -> Path:
    if not FOLDER.is_dir():
        FOLDER.mkdir(parents=True)
        (FOLDER / "example.py").write_text(EXAMPLE, encoding="utf-8")
    return FOLDER


def handle_plugins(text: str, respond: Callable[[str], Reply]) -> Reply | None:
    global _do
    spoken = strip_wake_word(text)
    if OPEN.match(spoken):
        from .folders import show

        show(make_folder())
        return Reply("Opening your plugins folder." + ("" if on() else " They are off. You can turn them on on the Routines page of my app."))
    if LIST.match(spoken):
        if not on():
            return Reply("Plugins are off. You can turn them on on the Routines page of my app.", chat=True)
        _find("")
        names = [f.stem for f in _skills if f.stem not in problems]
        broken = f" These have a mistake: {', '.join(problems)}. jarvis history shows it." if problems else ""
        return Reply((f"Your plugins: {', '.join(names)}." if names else "You have no working plugins.") + broken, chat=True)
    if not (found := _find(spoken)):
        return None
    skill, parts = found
    result: list[object] = []
    failed: list[BaseException] = []

    def run() -> None:
        try:
            result.append(skill.run(**{k: v for k, v in parts.items() if v is not None}))
        except (Exception, SystemExit) as error:
            failed.append(error)

    before, _do = _do, respond
    try:
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(PATIENCE)
    finally:
        if not worker.is_alive():
            _do = before
    if failed:
        note_error(f"running the plugin {skill.plugin}", failed[0])
        return Reply(f"Your plugin {skill.plugin} made a mistake: {type(failed[0]).__name__}. jarvis history shows it.")
    if not result:
        return Reply(f"Your plugin {skill.plugin} is still busy.")
    return result[0] if isinstance(result[0], Reply) else Reply("" if result[0] is None else str(result[0]))
