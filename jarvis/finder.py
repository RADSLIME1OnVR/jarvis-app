"""Find a file by its name, in the folders people keep things in."""

import difflib
import os
import re
import time
from pathlib import Path

from . import ask
from .apps import normalize
from .commands import Reply
from .folders import find_folder
from .process import open_path

KINDS = {
    "picture": ".png .jpg .jpeg .gif .webp .bmp .svg", "photo": ".jpg .jpeg .png .webp .heic", "image": ".png .jpg .jpeg .gif .webp .bmp .svg", "screenshot": ".png .jpg",
    "video": ".mp4 .mkv .webm .mov .avi", "clip": ".mp4 .mkv .webm", "song": ".mp3 .flac .ogg .opus .wav .m4a", "document": ".pdf .docx .doc .odt .txt .md .rtf", "pdf": ".pdf",
    "spreadsheet": ".xlsx .xls .ods .csv", "presentation": ".pptx .ppt .odp", "file": "",
}  # fmt: skip
# Anything else could be a program, so then he only shows the folder.
SAFE = set(" ".join(KINDS.values()).split())
_KIND = "|".join(KINDS)
_IN = r"(?: (?:in|on|from) (?:the |my )?(?P<where>[a-z0-9 ]+?)(?: folder)?)?"
FIND = [
    re.compile(rf"^(?:please |can you |could you |help me )*(?:find|locate|look for|search for|where is|where s|wheres) (?:the |my |a )?(?P<kind>{_KIND})s? (?:called |named |with the name |titled |that is called |that s called |i called |of (?:the |my |a )?)(?P<name>.+?){_IN}$"),
    re.compile(rf"^(?:please |can you |could you |help me )*(?:find|locate|where is|where s|wheres) (?:the |my |a )(?P<name>.+?) (?P<kind>{_KIND}){_IN}$"),
]
ANY = re.compile(r"^(?:please |can you |could you |help me )*(?:find|locate|where is|where s|wheres|where did i (?:put|save)) (?:my |the file |a file |file )(?P<name>[a-z0-9 ]+?)(?: file)?$")
NAMELESS = re.compile(r"^(?:please |can you |could you |help me )*(?:find|locate|look for|search for) (?:a|my|the|some) files?$")
SECONDS = 4.0
DEEPEST = 8
SKIP = {"node_modules", "__pycache__", "venv", "site-packages", "steamapps", "AppData"}


def search(name: str, kind: str = "file", top: Path | None = None) -> list[Path]:
    """The files that fit best, the newest first."""
    endings = set(KINDS[kind].split())
    wanted, end = re.sub(r"\b(?:dot|point) (?=\w+$)", "", normalize(name)).split(), time.monotonic() + SECONDS
    exact, holding, close = [], [], []
    level = [top or Path.home()]
    for _ in range(DEEPEST):
        below = []
        for folder in level:
            if time.monotonic() > end:
                break
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                if entry.name.startswith(".") or entry.name in SKIP:
                    continue
                if entry.is_dir(follow_symlinks=False):
                    below.append(Path(entry.path))
                    continue
                file = Path(entry.path)
                if endings and file.suffix.lower() not in endings:
                    continue
                title = normalize(file.stem.replace("_", " "))
                if title == " ".join(wanted) or normalize(file.name) == " ".join(wanted):
                    exact.append(file)
                elif all(re.search(rf"\b{re.escape(w)}", title) for w in wanted):
                    holding.append(file)
                elif difflib.SequenceMatcher(None, title, " ".join(wanted)).ratio() >= 0.85:
                    close.append(file)
        level = below

    def when(file: Path) -> float:
        try:
            return file.stat().st_mtime
        except OSError:
            return 0

    return sorted(exact or holding or close, key=when, reverse=True)


def handle(command: str, said: str) -> Reply | None:
    if NAMELESS.match(command):
        return Reply("What's it called? Say: find my file called, and the name.", chat=True)
    if not (found := next((m for p in FIND if (m := p.match(command))), None)):
        # "Find my homework" can mean a file. If there is none, somebody else answers.
        if not (loose := ANY.match(command)) or loose["name"] in ("phone", "keys", "location") or not search(loose["name"]):
            return None
        found = {"kind": "file", "name": loose["name"], "where": None}
    top = None
    if found["where"] and not (top := find_folder(found["where"])):
        return Reply(f"I couldn't find a folder called {found['where']}.")
    files = search(found["name"], found["kind"], top)
    if not files:
        return Reply(f"I couldn't find a {found['kind']} called {found['name']}{' in ' + found['where'] if found['where'] else ''}.", chat=True)
    file = files[0]
    more = f" and {len(files) - 1} more like it. This one is the newest" if len(files) > 1 else ""
    safe = file.suffix.lower() in SAFE

    def show() -> Reply:
        open_path(str(file if safe else file.parent))
        return Reply(f"Opening {file.name if safe else file.parent.name}.")

    place = "your home folder" if file.parent == Path.home() else file.parent.name
    question = ask.first(f"I found {file.name} in {place}{more}. Should I open {'it' if safe else 'its folder'}?", show, "OK.")
    return Reply(question.text, chat=True, private=True)
