"""Find clips, recordings and screenshots by game and by day: "show my Terraria clips from yesterday"."""

import os
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from .apps import initials, load_config, normalize
from .captures import _folder
from .commands import Reply, strip_wake_word
from .followup import COUNT
from .folders import desktop_folder, show
from .pc import WINDOWS
from .process import open_path

VIDEO = (".mp4", ".mkv", ".webm", ".mov", ".avi")
PICTURE = (".png", ".jpg", ".jpeg", ".webp")
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
MOST_FILES = 20_000
REMEMBERED = 600  # seconds in which "the second one" is one of these
KIND = r"(?P<kind>clips?|recordings?|screen ?shots?|gameplay videos?)"
LAST = r"(?P<last>last|latest|newest|most recent)"
WHEN = r"(?P<when>today|yesterday|last night|this week|last week|this month|last month|(?:last |on )?(?:" + "|".join(DAYS) + "))"
MADE = r"(?: (?:from|of|that i (?:made|took|recorded|saved)|i (?:made|took|recorded|saved)))?"
FIND = [
    re.compile(
        rf"^(?:please |can you )?(?:find|show(?: me)?|open(?: up)?|play|watch|pull up|get|where (?:is|are)|look for|search for)(?: me)? (?:all )?(?:of )?(?P<mine>my|the) (?:{LAST} )?(?:(?P<game>.+?) )??{KIND}"
        rf"(?: (?:of|in|for|playing) (?P<other>.+?))?(?:{MADE} {WHEN})?$"
    ),
    re.compile(rf"^(?:please |can you )?(?:find|show(?: me)?|open(?: up)?|pull up|get|look for)(?: me)? (?:all )?(?P<mine>)(?P<last>)(?:(?P<game>.+?) )??{KIND}(?P<other>){MADE} {WHEN}$"),
]
HOW_MANY = re.compile(rf"^how many (?:(?P<game>.+?) )??{KIND} (?:did i|have i|do i have|are there)(?: (?:make|made|take|taken|record|recorded|save|saved|got))?(?: (?:of|in|for) (?P<other>.+?))?(?: {WHEN})?$")
ONE = re.compile(rf"^(?:please )?(?:open|play|show(?: me)?|watch) (?:the )?(?P<nth>{'|'.join(list(COUNT)[:10])}|next|previous)(?: (?:one|clip|recording|screen ?shot|video))?$")


@dataclass
class Found:
    files: list[Path] = field(default_factory=list)
    when: float = float("-inf")
    opened: int = 0


found_last = Found()


def places(kind: str) -> list[Path]:
    """The folders to look in for "clips", "recordings" or "screenshots"."""
    if kind == "screenshots":
        return [_folder("PICTURES", "Screenshots")]
    if kind == "recordings":
        return [_folder("VIDEOS", "Recordings")]
    own = load_config().get("games", {}).get("clip_folder")
    videos = desktop_folder("VIDEOS")
    usual = [videos if videos and videos != Path.home() else Path.home() / "Videos", Path.home() / "Medal"]
    if WINDOWS:
        usual.append(Path("C:/Medal"))
    return [*([Path(str(own)).expanduser()] if own else []), *usual]


def files(kind: str, after: float = 0, before: float = float("inf")) -> list[tuple[float, Path]]:
    """These files from that time, the newest first."""
    endings, seen, found = PICTURE if kind == "screenshots" else VIDEO, 0, {}
    recordings = _folder("VIDEOS", "Recordings") if kind == "clips" else None
    for place in places(kind):
        for folder, below, names in os.walk(place):
            below[:] = [b for b in below if not b.startswith(".") and Path(folder, b) != recordings]
            if len(Path(folder).relative_to(place).parts) >= 4:
                below.clear()
            seen += len(names)
            for name in names:
                if name.lower().endswith(endings) and not name.startswith("."):
                    file = Path(folder, name)
                    try:
                        made = file.stat().st_mtime
                    except OSError:
                        continue
                    if after <= made < before:
                        found[file] = made
            if seen > MOST_FILES:
                break
    return sorted(((made, file) for file, made in found.items()), reverse=True)


def span(when: str | None, today: date | None = None) -> tuple[float, float]:
    """The first moment and the end of "yesterday" and the like."""
    if not when:
        return 0, float("inf")
    today = today or date.today()
    start = datetime.combine(today, datetime.min.time())
    day, end = timedelta(days=1), None
    if when == "yesterday":
        start, end = start - day, start
    elif when == "last night":
        start, end = start - timedelta(hours=6), start + timedelta(hours=6)
    elif when in ("this week", "last week"):
        start -= today.weekday() * day
        if when == "last week":
            start, end = start - 7 * day, start
    elif when in ("this month", "last month"):
        start = start.replace(day=1)
        if when == "last month":
            start, end = (start - day).replace(day=1), start
    elif when != "today":
        back = (today.weekday() - DAYS.index(when.split()[-1])) % 7 or 7
        start -= back * day
        end = start + day
    return start.timestamp(), end.timestamp() if end else float("inf")


def _of_game(found: list[tuple[float, Path]], game: str, kind: str) -> list[tuple[float, Path]]:
    """The ones with the game's name in the file or its folders."""
    from .gamefiles import find_game

    names = {normalize(game)}
    if known := find_game(game):
        names.add(normalize(known.name))
    tight = {n.replace(" ", "") for n in names if n}
    tops = places(kind)

    def fits(file: Path) -> bool:
        top = next((p for p in tops if file.is_relative_to(p)), file.parent)
        parts = [normalize(re.sub(r"[_-]", " ", p)) for p in file.relative_to(top).with_suffix("").parts]
        return any(t in p.replace(" ", "") for t in tight for p in parts) or any(initials(p) in tight for p in parts[:-1])

    return [f for f in found if fits(f[1])]


def _when(made: float) -> str:
    then = datetime.fromtimestamp(made)
    clock = then.strftime("%I:%M %p").lstrip("0")
    days = (date.today() - then.date()).days
    if days < 7:
        return f"{('today', 'yesterday')[days] if days in (0, 1) else then.strftime('%A')} at {clock}"
    return f"{then.strftime('%B')} {then.day}{f', {then.year}' if then.year != date.today().year else ''}"


def _asked(command: str) -> re.Match | None:
    found = next((m for p in FIND if (m := p.match(command))), None)
    if found and "clip" not in found["kind"] and not any(found[part] for part in ("last", "game", "other", "when")):
        return None  # "open my screenshots" opens the folder
    return found


def is_about(command: str) -> bool:
    if ONE.match(command):
        return bool(found_last.files) and time.monotonic() - found_last.when < REMEMBERED
    return bool(HOW_MANY.match(command) or _asked(command))


def handle_clips(text: str) -> Reply | None:
    command = strip_wake_word(text)
    if not is_about(command):
        return None
    if one := ONE.match(command):
        number = {"next": found_last.opened + 1, "previous": found_last.opened - 1}.get(one["nth"]) or COUNT.get(one["nth"], 0)
        if not 1 <= number <= len(found_last.files):
            return Reply(f"I only found {len(found_last.files)}.")
        return _open(number)
    counting = HOW_MANY.match(command)
    asked = counting or _asked(command)
    kind = "screenshots" if asked["kind"].startswith("screen") else "recordings" if asked["kind"].startswith("rec") else "clips"
    game, when = (asked["game"] or asked["other"] or "").strip(), asked["when"]
    found = files(kind, *span(when.removeprefix("on ") if when else None))
    if game and game not in ("game", "gameplay", "gaming"):
        found = _of_game(found, game, kind)
    what = f"{game + ' ' if game else ''}{kind}{' from ' + when.removeprefix('on ') if when else ''}"
    if not found:
        more = " If they are in another folder, set the clip folder on the Games page." if kind == "clips" and not files(kind) else ""
        return Reply(f"I found no {what}.{more}", chat=bool(counting))
    count = f"{len(found)} {what.replace(kind, kind[:-1], 1) if len(found) == 1 else what}"
    if counting:
        return Reply(f"I found {count}. The newest is from {_when(found[0][0])}.", chat=True)
    found_last.files, found_last.when, found_last.opened = [f for _, f in found], time.monotonic(), 0
    if asked["last"] or len(found) == 1:
        return _open(1)
    show(found[0][1].parent)
    return Reply(f"I found {count}. The newest is from {_when(found[0][0])}. I opened the folder. Say play the first one to see it.")


def _open(number: int) -> Reply:
    file = found_last.files[number - 1]
    found_last.opened, found_last.when = number, time.monotonic()
    if not file.exists():
        return Reply("That file is gone.")
    open_path(str(file))
    return Reply(f"Opening {file.stem}, from {_when(file.stat().st_mtime)}.")
