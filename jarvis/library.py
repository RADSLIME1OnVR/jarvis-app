"""Search the folders the user picked, such as notes for school. The list of words stays on this PC."""

import re
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

from . import texts
from .apps import load_config, normalize, set_setting
from .commands import WAKE, Reply, strip_wake_word
from .folders import find_folder, special
from .history import note_error
from .pc import DATA_HOME

FILE = DATA_HOME / "jarvis" / "library.sqlite"
MOST_FILES = 5000
DEEPEST = 8
SKIP = ("node_modules", "__pycache__", "venv", "site-packages")
AT_ONCE = 8  # parts the brain gets to see
WAIT = 20  # seconds for looking at new files before answering with what is there

_MINE = r"(?:my |the |your )(?P<which>notes|library|knowledge(?: base)?|files|documents)"
_QUESTION = r"(?:who|what|when|where|why|how|which|is|are|does|do|did|was|were|can|should)\b.+"
ASK = [
    re.compile(rf"^(?:please )?(?:search|look (?:in|through)|check|go through) {_MINE} (?:for|about) (?P<about>.+)$"),
    re.compile(rf"^(?:please )?(?:look for|find|search for|look up) (?P<about>.+) in {_MINE}$"),
    re.compile(rf"^what (?:do|does|did) {_MINE} (?:say|mention) about (?P<about>.+)$"),
    re.compile(rf"^(?:do|does|did) {_MINE} (?:say anything about|mention) (?P<about>.+)$"),
    re.compile(rf"^(?:according to|based on|from|in|use|using|ask|check) {_MINE}(?: and tell me| to (?:answer|tell me))? (?P<question>{_QUESTION})$"),
    re.compile(rf"^(?P<question>{_QUESTION}) (?:according to|based on|in|from) {_MINE}$"),
]
ADD = re.compile(r"^(?:please )?(?:add|put) (?:my |the |this )?(?P<name>.+?)(?: folder)? (?:to|in|into) (?:your|my|the) (?:library|knowledge(?: base)?|notes)$")
REMOVE = re.compile(r"^(?:please )?(?:remove|take|delete) (?:my |the )?(?P<name>.+?)(?: folder)? (?:from|out of) (?:your|my|the) (?:library|knowledge(?: base)?|notes)$")
LIST = re.compile(r"^(?:what(?: is|s| s)? in (?:your|my|the) (?:library|knowledge base)|(?:which|what) folders (?:do you know|can you search|are in (?:your|my|the) library)|(?:show|list) (?:your|my|the) library)$")

_one_at_a_time = threading.Lock()


def folders() -> list[Path]:
    found = load_config().get("extras", {}).get("library", [])
    return [Path(str(f)).expanduser() for f in ([found] if isinstance(found, str) else found)]


def _open() -> sqlite3.Connection:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    book = sqlite3.connect(FILE, timeout=30)
    FILE.chmod(0o600)  # it holds the words of the user's own files
    book.executescript(
        "CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, path TEXT UNIQUE, changed INTEGER, size INTEGER);"
        "CREATE VIRTUAL TABLE IF NOT EXISTS parts USING fts5(name, words, file UNINDEXED, tokenize='porter unicode61');"
    )
    return book


def _files(tops: list[Path]) -> dict[str, tuple[int, int]]:
    """Every file he can read in these folders, with when it changed and its size."""
    found: dict[str, tuple[int, int]] = {}
    waiting = [(top, 0) for top in tops]
    while waiting and len(found) < MOST_FILES:
        folder, deep = waiting.pop()
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith((".", "~$")) or entry.name in SKIP:
                continue
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if deep < DEEPEST:
                        waiting.append((entry, deep + 1))
                elif entry.suffix.lower() in texts.READABLE:
                    facts = entry.stat()
                    found[str(entry)] = (facts.st_mtime_ns, facts.st_size)
            except OSError:
                continue
    return found


def refresh(seconds: float = float("inf")) -> tuple[int, int]:
    """Read what is new or changed, and forget what is gone. Returns how many files he knows, and how many he hasn't got to yet."""
    end = time.monotonic() + seconds
    with _one_at_a_time, closing(_open()) as book:
        there = _files(folders())
        known = {path: (number, changed, size) for number, path, changed, size in book.execute("SELECT id, path, changed, size FROM files")}
        new = [p for p, facts in there.items() if known.get(p, (0, 0, 0))[1:] != facts]
        for path in [*(known.keys() - there.keys()), *(p for p in new if p in known)]:
            book.execute("DELETE FROM parts WHERE file = ?", (known[path][0],))
            book.execute("DELETE FROM files WHERE id = ?", (known[path][0],))
        book.commit()
        left = len(new)
        for path in sorted(new, key=lambda p: -there[p][0]):  # the newest first
            if time.monotonic() > end:
                break
            try:
                words = texts.pieces(texts.read(Path(path)))
            except texts.CannotRead:
                words = []  # still written down, so he doesn't try again each time
            number = book.execute("INSERT INTO files(path, changed, size) VALUES (?, ?, ?)", (path, *there[path])).lastrowid
            book.executemany("INSERT INTO parts(name, words, file) VALUES (?, ?, ?)", [(Path(path).stem, w, number) for w in words])
            book.commit()
            left -= 1
        return len(there), left


def search(question: str, count: int = AT_ONCE) -> list[tuple[Path, str]]:
    """The parts that fit the question best, with the file each is from."""
    if not (wanted := texts.search_words(question)):
        return []
    with closing(_open()) as book:
        found = book.execute(
            "SELECT files.path, parts.words FROM parts JOIN files ON files.id = parts.file WHERE parts MATCH ? ORDER BY bm25(parts, 4.0, 1.0) LIMIT ?", (wanted, count)
        ).fetchall()  # fmt: skip
    return [(Path(path), words) for path, words in found]


def _asked(command: str) -> re.Match | None:
    found = next((m for p in ASK if (m := p.match(command))), None)
    if found and found["which"] in ("files", "documents") and not folders():
        return None  # these are also words for one document
    return found


def is_about(command: str) -> bool:
    return bool(LIST.match(command) or ADD.match(command) or REMOVE.match(command) or _asked(command))


def _change(all_of_them: list[Path]) -> None:
    home = str(Path.home())
    set_setting("library", ",".join("~" + str(f).removeprefix(home) if str(f).startswith(home) else str(f) for f in all_of_them) or ",")


def _read_all() -> None:
    try:
        refresh()
    except Exception as error:  # nobody would see it fail in the background
        note_error("reading the library", error)


def handle_library(text: str, brain: object) -> Reply | None:
    command = strip_wake_word(text)
    if LIST.match(command):
        if not (known := folders()):
            return Reply("My library is empty. Say, for example: add my school folder to your library.", chat=True)
        count, _ = refresh(WAIT)
        names = [f.name or str(f) for f in known]
        return Reply(f"I can search {', '.join(names)}. That's {count} file{'s' * (count != 1)}.", chat=True)
    if found := ADD.match(command):
        folder = special(found["name"]) or find_folder(found["name"])
        if folder is None:
            return Reply(f"I couldn't find a folder called {found['name']}.")
        if folder == Path.home() or folder in Path.home().parents:
            return Reply("That's everything on your PC. Pick a smaller folder.")
        if "," in str(folder):
            return Reply("I can't add a folder with a comma in its name.")
        if folder in (known := folders()):
            return Reply(f"{folder.name} is already in my library.")
        _change([*known, folder])
        threading.Thread(target=_read_all, daemon=True).start()
        return Reply(f"I added {folder.name} to my library, and I'm reading it now. Ask me something like: what do my notes say about castles?")
    if found := REMOVE.match(command):
        known = folders()
        gone = next((f for f in known if normalize(f.name) == found["name"]), None)
        if gone is None:
            return Reply(f"{found['name'].capitalize()} isn't in my library.")
        _change([f for f in known if f != gone])
        refresh()  # which also forgets its words
        return Reply(f"I took {gone.name} out of my library. Your files are still there.")
    if not (found := _asked(command)):
        return None
    if not folders():
        return Reply("My library is empty. Say, for example: add my school folder to your library.", chat=True)
    _, left = refresh(WAIT)
    asked = found.groupdict()
    question = asked.get("question") or f"What do my notes say about {asked['about']}?"
    parts = search(asked.get("question") or asked["about"])
    later = f" I still have {left} files to read, so ask again in a moment." if left else ""
    if not parts:
        return Reply(f"I found nothing about that in your files.{later}", chat=True)
    first = parts[0][0]
    if brain is None:
        words = parts[0][1]
        return Reply(f"In {first.stem}: {words[:300]}{'...' if len(words) > 300 else ''}{later}", chat=True, private=True)
    from .brain import NoBrain

    shown = "\n\n".join(f"[File: {file.name}]\n{words}" for file, words in parts)
    task = WAKE.sub("", question.strip(), count=1)
    try:
        answer = brain.work_on(f"{task} Use only this text. If the answer isn't in it, say you couldn't find it.", shown, "These are parts of my own notes.")
    except NoBrain as error:
        print(f"The brain didn't work: {error}", flush=True)
        return Reply(f"My brain didn't answer, but it's probably in {first.name}.", private=True)
    return Reply(f"{answer} I looked in {_names(parts)}.{later}", chat=True, private=True)


def _names(parts: list[tuple[Path, str]]) -> str:
    names = list(dict.fromkeys(file.stem for file, _ in parts))
    if len(names) > 3:
        return f"{', '.join(names[:3])} and {len(names) - 3} more"
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
