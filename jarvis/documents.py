"""Find a document the user talks about, and summarize it or answer questions about it."""

import difflib
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import texts
from .apps import normalize
from .commands import WAKE, Reply, strip_wake_word
from .focus import active_title
from .folders import find_folder, special
from .process import open_path

AT_ONCE = 12_000  # letters the brain reads at once
PARTS = 6  # and how many times, for a summary of a long one
REMEMBERED = 1800  # seconds in which "what does it say about ..." is about the last one
PLACES = ("downloads", "documents", "desktop")
MOST_FILES = 20_000

TYPE = r"(?P<type>documents?|files?|pdfs?|pdf files?|word (?:documents?|files?)|text files?|essays?|papers?|reports?|letters?|articles?|presentations?|power ?points?|slides|spreadsheets?|manuals?|guides?|readmes?|docs?)"
ENDINGS = {"pdf": (".pdf",), "word": (".docx", ".odt"), "text": (".txt", ".md"), "presentation": (".pptx", ".odp"), "power": (".pptx", ".odp"), "slides": (".pptx", ".odp"), "spreadsheet": (".csv", ".tsv")}
# Text files that programs write for themselves only count when the user says their name.
FOR_PEOPLE = {".pdf", ".docx", ".odt", ".pptx", ".odp", ".txt", ".md", ".html", ".htm", ".tex", ".csv"}
_WHERE = r"(?: (?:in|on|from|inside) (?:my |the )?(?P<where>(?:downloads?|documents|desktop|pictures|videos|home)|.+?(?= folder))(?: folder)?)?"
_DO = r"^(?:please |can you |could you )?(?P<do>summari[sz]e|sum up|give me a summary of|read(?: me| out)?|explain|proofread|check|translate|go through|look at|open and (?:read|summari[sz]e))"
_LATEST = r"(?:(?P<latest>latest|newest|last|most recent|recent|new) )?"
_CALLED = r"(?: (?:called|named|about) (?P<called>.+?))?"
_REST = r"(?P<rest> (?:to|into|for|as|in (?:one|two|three|a few|simple|short|spanish|french|german|detail|bullet)|like|and|with)\b.*)?$"
_NAMED = r"(?: (?:called |named |about |(?:(?<=document )|(?<=file )|(?<=pdf ))(?!(?:for|in|on|from|and|to|into|as|like|with|please|again)\b))(?P<called>.+?))?"  # also "summarize the file homework"
WORK = re.compile(rf"{_DO} (?:the |my |this |that |a |an )?{_LATEST}(?:(?P<name>.+?) )??{TYPE}{_NAMED}{_WHERE}{_REST}")
SAYS = [
    re.compile(rf"^what (?:does|do|did) (?:the |my |this |that ){_LATEST}(?:(?P<name>.+?) )??{TYPE}{_CALLED}{_WHERE} (?:say|says|mention)(?: about (?P<about>.+))?$"),
    re.compile(rf"^(?:what is|whats|what s) in (?:the |my |this |that ){_LATEST}(?:(?P<name>.+?) )??{TYPE}{_CALLED}{_WHERE}(?P<about>)$"),
    re.compile(rf"^(?:according to|based on|look in|ask|check|search|in) (?:the |my |this |that ){_LATEST}(?:(?P<name>.+?) )??{TYPE}{_CALLED}{_WHERE}(?: and tell me| for| if|,)? (?P<about>(?:who|what|when|where|why|how|which|is|are|does|do|did|was|were|whether|if|the|a|an)\b.+)$"),
]
AGAIN = re.compile(r"^(?:and )?(?:what (?:does|did) (?:it|the (?:document|file|pdf|essay|paper|text)) say about (?P<about>.+)|(?:does|did) (?:it|the (?:document|file|pdf|essay|paper|text)) (?:say|mention) (?P<mention>.+)|(?P<question>.+) (?:according to|in) (?:it|that|the|this) (?:document|file|pdf|essay|paper|text))$")
OPEN_IT = re.compile(r"^open (?:the |that |this )(?:document|file|pdf|essay|paper)$")


@dataclass
class Last:
    file: Path | None = None
    text: str = ""
    when: float = float("-inf")


last = Last()


def _readable(top: Path, deep: int) -> list[Path]:
    found, level, seen = [], [top], 0
    for _ in range(deep + 1):
        below = []
        for folder in level:
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            seen += len(entries)
            for entry in entries:
                if entry.name.startswith((".", "~$")) or entry.name in ("node_modules", "__pycache__", "venv"):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        below.append(Path(entry.path))
                    elif entry.is_file() and Path(entry.name).suffix.lower() in texts.READABLE:
                        found.append(Path(entry.path))
                except OSError:
                    continue
            if seen > MOST_FILES:
                return found
        level = below
    return found


def _on_screen(files: list[Path]) -> Path | None:
    """The document in the window in use, which has its name in the title."""
    title = active_title().lower()
    return max((f for f in files if len(f.stem) > 3 and (f.name.lower() in title or f.stem.lower() in title)), key=lambda f: len(f.name), default=None)


def _closest(name: str, files: list[Path]) -> list[Path]:
    """The files that this name fits best, newest first."""
    said = normalize(name).split()
    scores: dict[Path, float] = {}
    for file in files:
        words = normalize(re.sub(r"[_\-.]+|(?<=[a-z])(?=[A-Z])", " ", file.stem)).split()
        hits = sum(bool(difflib.get_close_matches(word, words, n=1, cutoff=0.8)) for word in said)
        together = "".join(said) == "".join(words)
        if words and (together or hits / len(said) >= 0.6):
            scores[file] = 2 if together else hits / len(said) + 0.5 * hits / len(words)
    top = max(scores.values(), default=0)
    return sorted((f for f, s in scores.items() if s >= top - 0.01), key=lambda f: -f.stat().st_mtime)


def find(name: str = "", where: str = "", kind: str = "", this: bool = False) -> Path | str:
    """The document, or what to tell the user if there is none."""
    if where:
        folder = find_folder(where)
        if folder is None or not folder.is_dir():
            return f"I couldn't find a folder called {where}."
        folders = [folder]
    else:
        folders = [f for f in (special(p) for p in PLACES) if f and f.is_dir()]
    files = list(dict.fromkeys(f for folder in folders for f in _readable(folder, 3)))
    ending = next((e for k, e in ENDINGS.items() if kind.startswith(k)), None)
    if this and not name and (shown := _on_screen(files)):
        return shown
    if ending:
        files = [f for f in files if f.suffix.lower() in ending]
    if name:
        close = _closest(name, files)
        return close[0] if close else f"I couldn't find a document called {name}{' in ' + where if where else ' in your Downloads, Documents or Desktop'}."
    files = [f for f in files if f.suffix.lower() in FOR_PEOPLE and (not where or f.parent == folders[0])] or [f for f in files if f.suffix.lower() in FOR_PEOPLE]
    if not files:
        return f"There is no document I can read{' in ' + where if where else ''}. I know PDF, Word, LibreOffice, PowerPoint and text files."
    return max(files, key=lambda f: f.stat().st_mtime)


def _summary(brain, task: str, text: str) -> str:
    if len(text) <= AT_ONCE:
        return brain.work_on(task, text, "This is a document of mine.")
    parts = texts.pieces(text, AT_ONCE)
    step = max(1, len(parts) / PARTS)
    chosen = [parts[int(i * step)] for i in range(min(PARTS, len(parts)))]
    notes = []
    for number, part in enumerate(chosen, 1):
        print(f"Reading part {number} of {len(chosen)}...", flush=True)
        notes.append(brain.work_on("Write down the most important facts of this part in at most four short sentences.", part, "This is one part of a long document of mine.", plain=True))
    answer = brain.work_on(task, "\n\n".join(notes), "These are notes about each part of a long document of mine. Talk about the document, not about the notes.")
    return answer + (f" It is very long, so I read {len(chosen)} parts of it and not all of it." if len(parts) > len(chosen) else "")


def _answer(brain, question: str, text: str) -> str:
    if len(text) > AT_ONCE:
        text = "\n[...]\n".join(texts.best(texts.pieces(text), question, 7))
    return brain.work_on(f"{question} Answer only from this text. If it isn't in there, say that you can't find it in the document.", text, "This is from a document of mine.")


def is_about(command: str) -> bool:
    return bool(WORK.match(command) or any(p.match(command) for p in SAYS) or (last.file and time.monotonic() - last.when < REMEMBERED and (AGAIN.match(command) or OPEN_IT.match(command))))


def handle_documents(text: str, brain) -> Reply | None:
    command = strip_wake_word(text)
    if not is_about(command):
        return None
    spoken = WAKE.sub("", text.strip(), count=1)
    known = last.file and time.monotonic() - last.when < REMEMBERED
    if known and OPEN_IT.match(command):
        open_path(str(last.file))
        return Reply(f"Opening {last.file.name}.")
    again = AGAIN.match(command) if known else None
    work = None if again else WORK.match(command)
    says = None if again or work else next((f for p in SAYS if (f := p.match(command))), None)
    found = work or says
    if found:
        name = " ".join(w for w in (found["name"], found["called"]) if w)
        # "This file" is the one on the screen, or else the one they just talked about.
        this = bool(re.match(r"^\D*?\b(?:this|that) ", command)) and not name
        file = find(name, found["where"] or "", found["type"], this)
        if this and known and not found["where"] and (isinstance(file, str) or file.name.lower() not in active_title().lower()):
            file = last.file
        if isinstance(file, str):
            return Reply(file)
        if brain is None:
            return Reply(f"I found {file.name}, but I need my brain to read it. Set it up on the Brain page of my app.")
        print(f"Reading {file}...", flush=True)
        try:
            last.text = texts.read(file)
        except texts.CannotRead as error:
            return Reply(f"I found {file.name}, but {error}.")
        last.file = file
    elif brain is None:
        return Reply("I need my brain for that. Set it up on the Brain page of my app.")
    last.when = time.monotonic()
    from .brain import NoBrain

    try:
        if again:
            question = again["question"] or (f"What does it say about {again['about']}?" if again["about"] else f"Does it mention {again['mention']}?")
            answer = _answer(brain, question, last.text)
        elif says and says["about"]:
            answer = _answer(brain, says["about"] if re.match(r"(?:who|what|when|where|why|how|which|is|are|does|do|did|was|were)\b", says["about"]) else f"What does it say about {says['about']}?", last.text)
        elif work and re.match(r"(?:read|proofread|check|translate)", work["do"]):
            if work["do"].startswith("read") and len(last.text) <= 500:
                return Reply(last.text, chat=True, private=True)
            if work["do"] in ("proofread", "check"):
                answer = brain.work_on("List the three most important spelling or grammar mistakes, each with the right words. If there are none, say so.", last.text[:AT_ONCE], "This is a document of mine.")
            elif work["do"] == "translate":
                answer = brain.work_on(spoken, last.text[:4000], "This is a document of mine.")
            else:
                answer = _summary(brain, "Summarize this document.", last.text)
        else:
            answer = _summary(brain, spoken if work else "Summarize this document.", last.text)
    except NoBrain as error:
        print(f"The brain didn't work: {error}", flush=True)
        return Reply("My brain didn't answer. Ask me how my brain is.")
    return Reply(f"{file.stem}: {answer}" if found else answer, chat=True, private=True)
