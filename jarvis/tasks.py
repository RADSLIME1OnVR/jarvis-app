"""Bigger jobs. He looks first, shows the plan, and only starts after a "yes".

Tidying a folder is plain Python: it moves files into folders, never deletes or overwrites, and can be undone.
For other jobs the brain makes the plan, but only out of commands from a fixed list, which the user could have said too.
"""

import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import ask, routines
from .apps import App, load_aliases, match_app, normalize
from .commands import WAKE, Reply, strip_wake_word
from .folders import find_folder, special
from .pc import STATE_HOME
from .process import open_path

JOURNAL = STATE_HOME / "jarvis" / "last-tidy.json"
PLAN = STATE_HOME / "jarvis" / "plan.txt"
UNDO_FOR = 7 * 86_400  # seconds
THINK = 90.0  # seconds to read the plan and answer
STILL_WARM = 60  # a file that changed a moment ago may still be downloading or open
MOST_STEPS = 8

KINDS = {
    "Pictures": "jpg jpeg png gif webp bmp svg heic avif tif tiff ico xcf psd kra",
    "Videos": "mp4 mkv webm mov avi wmv flv m4v",
    "Music": "mp3 wav ogg flac m4a opus aac wma mid",
    "Documents": "pdf doc docx odt rtf txt md tex epub xls xlsx ods csv ppt pptx odp",
    "Archives": "zip rar 7z tar gz xz bz2 zst tgz",
}
FOLDER_OF = {ending: folder for folder, endings in KINDS.items() for ending in endings.split()}

_PLACE = r"(?:my |the |this )?(?P<place>desktop|downloads?|documents|pictures|videos|music|.+? folder)"
TIDY = re.compile(rf"^(?:please |can you |could you )?(?:organi[sz]e|tidy(?: up)?|clean(?: up)?|sort(?: out)?|declutter)(?: the files (?:on|in))? {_PLACE}(?: up)?(?: (?:by|into) (?:type|kind|folders?|file type)s?)?(?: for me)?(?: please)?$")
UNDO = re.compile(r"^(?:undo (?:the |my )?(?:tidying|organi[sz]ing|sorting|cleaning|clean ?up|last tidy|moving)|(?:put|move) (?:the |my |all (?:the |my )?)?files back|put everything back|undo that)$")
SHOW = re.compile(r"^(?:show(?: me)? (?:the |your )?(?:plan|list|details|files)|(?:what|which)(?: files)? (?:would you|will you|are you going to) (?:move|do|change)|which files)$")
JOB = re.compile(
    r"^(?:please )?(?:(?:make|come up with) a plan (?:to|for)|plan (?:out )?(?:how )?to|(?:do|here is|here s|i have) (?:a|this) (?:task|job)(?: for you)?|take care of|(?:set|get) (?:my (?:pc|computer|desktop)|everything) (?:up |ready )?for|prepare (?:my (?:pc|computer) |everything )?for) (?P<goal>.+)$"
)


@dataclass
class Move:
    file: Path
    to: Path


# ---- tidying a folder


def _changes(folder: Path) -> tuple[list[Move], int]:
    """What would move, and how many loose files would stay. Shortcuts, programs and folders always stay."""
    moves, stay = [], 0
    for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if entry.name.startswith((".", "~$")) or entry.is_symlink() or not entry.is_file():
            continue
        kind = FOLDER_OF.get(entry.suffix.lower().lstrip("."))
        if kind is None or kind == folder.name or time.time() - entry.stat().st_mtime < STILL_WARM or entry.with_name(entry.name + ".part").exists():
            stay += 1
            continue
        moves.append(Move(entry, folder / kind / entry.name))
    return moves, stay


def _free(file: Path) -> Path:
    """This name, or "name (2)" if it is taken."""
    number, place = 2, file
    while os.path.lexists(place):
        place, number = file.with_name(f"{file.stem} ({number}){file.suffix}"), number + 1
    return place


def _counted(moves: list[Move]) -> str:
    counts: dict[str, int] = {}
    for move in moves:
        counts[move.to.parent.name] = counts.get(move.to.parent.name, 0) + 1
    parts = [f"{n} into {folder}" for folder, n in sorted(counts.items(), key=lambda c: -c[1])]
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def _files(number: int) -> str:
    return f"{number} file{'s' * (number != 1)}"


def _write_plan(lines: list[str]) -> None:
    PLAN.parent.mkdir(parents=True, exist_ok=True)
    PLAN.write_text("\n".join(lines) + "\n", encoding="utf-8")


def tidy(folder: Path) -> Reply:
    if folder in (Path.home(), Path(folder.anchor)) or folder.is_relative_to("/usr") or folder.is_relative_to("/etc"):
        return Reply("I only tidy folders inside your home folder.")
    try:
        moves, stay = _changes(folder)
    except OSError:
        return Reply(f"I couldn't look in {folder.name}.")
    if not moves:
        return Reply(f"{folder.name} is already tidy. There is nothing I would move.")
    _write_plan([f"What I would move in {folder}:", "", *(f"{m.file.name}  ->  {m.to.parent.name}/" for m in moves), "", f"{_files(stay)} would stay where they are, and so would shortcuts, programs and folders."])
    print(PLAN.read_text(encoding="utf-8"), flush=True)
    return ask.first(
        f"In {folder.name} I'd move {_files(len(moves))} into folders there: {_counted(moves)}. Shortcuts, programs and folders stay. Say show me the list to see every file. Should I do it?",
        lambda: _move(folder, moves), "OK, I left everything where it was.", THINK,
    )  # fmt: skip


def _move(folder: Path, moves: list[Move]) -> Reply:
    done, made, failed = [], [], 0
    for move in moves:
        try:
            if not move.to.parent.is_dir():
                move.to.parent.mkdir()
                made.append(str(move.to.parent))
            to = _free(move.to)
            move.file.rename(to)
            done.append([str(move.file), str(to)])
        except OSError:
            failed += 1
        if len(done) % 50 == 0:
            _note(done, made)
    _note(done, made)
    problem = f" {_files(failed)} didn't let me move them." if failed else ""
    return Reply(f"Done. I moved {_files(len(done))} in {folder.name}.{problem} Say put the files back to undo it.")


def _note(done: list[list[str]], made: list[str]) -> None:
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    JOURNAL.write_text(json.dumps({"when": time.time(), "moved": done, "made": made}), encoding="utf-8")


def _last() -> dict:
    try:
        found = json.loads(JOURNAL.read_text(encoding="utf-8"))
        return found if found.get("moved") and time.time() - found["when"] < UNDO_FOR else {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def undo() -> Reply:
    if not (last := _last()):
        return Reply("I haven't moved any files lately.")
    back, lost = 0, 0
    for old, new in reversed(last["moved"]):
        try:
            if not Path(new).exists():
                raise FileNotFoundError(new)
            Path(new).rename(_free(Path(old)))
            back += 1
        except OSError:
            lost += 1
    for folder in last["made"]:
        try:
            Path(folder).rmdir()  # only works while it is empty
        except OSError:
            pass
    JOURNAL.unlink(missing_ok=True)
    problem = f" I couldn't find {_files(lost)} any more." if lost else ""
    return Reply(f"I put {_files(back)} back.{problem}")


# ---- jobs that the brain plans

# Every step has to be one of these. Nothing here sends, types, deletes, installs or turns off anything.
_N = r"\d{1,3}"
ALLOWED = [
    re.compile(p)
    for p in (
        r"(?:open|close|minimi[sz]e|maximi[sz]e) (?P<app>[\w .:+&'-]{2,40})",
        rf"set the (?:volume|brightness) to {_N}",
        r"(?:gaming|normal) mode",
        r"(?:pause|resume) the music|next song",
        r"(?:search|look up) (?P<site>youtube|google|spotify|steam|wikipedia|reddit|twitch|github) for [\w .,:+&'-]{2,80}",
        r"go to (?:[\w-]+\.)+(?:com|org|net|io|tv|gg|dev|gov|edu)",
        r"open my (?:downloads|documents|pictures|videos|music|desktop)",
        r"create a folder called [\w -]{1,40} (?:on my|in) (?:desktop|documents|downloads|pictures|videos|music)",
        r"take a screenshot|start recording|stop recording|show the desktop",
        r"switch to my (?:headset|headphones|speakers)",
        r"(?:mute|unmute) (?:me on discord|the sound)",
        r"restore my [\w ]{1,30} workspace",
    )
]
EXAMPLES = (
    'open <app>, close <app>, set the volume to <0-100>, set the brightness to <0-100>, gaming mode, normal mode, pause the music, resume the music, search YouTube for <words>, search Google for <words>, '
    "go to <website.com>, open my downloads, create a folder called <name> in documents, take a screenshot, start recording, show the desktop, switch to my headset, switch to my speakers, mute me on Discord, restore my <name> workspace"
)
FORM = {"type": "object", "properties": {"steps": {"type": "array", "maxItems": MOST_STEPS, "items": {"type": "string"}}}, "required": ["steps"]}


def checked(steps: list[str], apps: list[App], aliases: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    """The steps he may do, and the ones that aren't on the list or are about apps that aren't here."""
    good, bad = [], []
    for step in steps[:MOST_STEPS]:
        plain = re.sub(r"\s+", " ", str(step)).strip(" .!").lower()
        found = next((m for p in ALLOWED if (m := p.fullmatch(plain))), None)
        app = found.groupdict().get("app") if found else None
        if not found or (app and not match_app(app, apps, aliases, exact=True)):
            bad.append(str(step))
        elif plain not in good:
            good.append(plain)
    return good, bad


def _plan(brain, goal: str, apps: list[App], aliases: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    names = ", ".join(a.name for a in apps[:150])
    messages = [
        {"role": "system", "content": f"You plan small jobs on a PC. Use only these commands, one for each step, written exactly like this: {EXAMPLES}.\nApps on this PC: {names}.\nUse as few steps as possible, and only what helps with the job. If these commands can't do the job, give no steps."},
        {"role": "user", "content": f"The job: {goal}"},
    ]  # fmt: skip
    answer = brain._chat(messages, options={"num_predict": 300, "temperature": 0}, format=FORM)
    try:
        steps = json.loads(answer.get("content") or "")["steps"]
    except (ValueError, KeyError, TypeError):
        return [], []
    return checked([s for s in steps if isinstance(s, str)], apps, aliases)


def job(goal: str, brain, apps: list[App], do: Callable[[str], Reply]) -> Reply:
    if brain is None:
        return Reply("I need my brain to plan that. Set it up on the Brain page of my app.")
    from .brain import NoBrain

    try:
        steps, left_out = _plan(brain, goal, apps, load_aliases())
    except NoBrain as error:
        print(f"The brain didn't work: {error}", flush=True)
        return Reply("My brain didn't answer. Ask me how my brain is.")
    if left_out:
        print(f"Left out of the plan, because I may not or can't do it: {'; '.join(left_out)}", flush=True)
    if not steps:
        return Reply("I can't make a good plan for that with what I'm able to do.")
    listed = " ".join(f"{n}: {step}." for n, step in enumerate(steps, 1))
    _write_plan([f"The plan for: {goal}", "", *(f"{n}. {step}" for n, step in enumerate(steps, 1))])
    return ask.first(f"This is my plan. {listed} Should I do it?", lambda: routines.run(steps, do), "OK, I won't do it.", THINK)


def is_about(command: str) -> bool:
    if UNDO.match(command):
        return bool(_last())
    return bool(TIDY.match(command) or JOB.match(command) or (ask.is_waiting() and SHOW.match(command)))


def handle_tasks(text: str, brain, apps: Callable[[], list[App]], do: Callable[[str], Reply]) -> Reply | None:
    command = strip_wake_word(text)
    if not is_about(command):
        return None
    if SHOW.match(command):
        open_path(str(PLAN))
        ask.wait_longer(THINK)
        return Reply("Here is the plan. Should I do it? Say yes or no.", chat=True)
    if UNDO.match(command):
        return undo()
    if found := TIDY.match(command):
        name = found["place"].removesuffix(" folder")
        name = "downloads" if name == "download" else name
        folder = special(name) or find_folder(name)
        return tidy(folder) if folder else Reply(f"I couldn't find a folder called {name}.")
    said = WAKE.sub("", text.strip(), count=1)
    goal = JOB.match(command)["goal"]
    return job(said if len(goal) < 4 else goal, brain, apps(), do)
