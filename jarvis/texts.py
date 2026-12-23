"""Read the words in a file, and find the parts of it that a question is about. Everything stays on this PC."""

import re
import sqlite3
import sys
import zipfile
from html import unescape
from pathlib import Path
from xml.etree import ElementTree

PLAIN = {".txt", ".md", ".markdown", ".rst", ".org", ".tex", ".log", ".csv", ".tsv", ".json", ".toml", ".ini", ".cfg", ".conf", ".yaml", ".yml", ".srt", ".py", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".cs", ".lua", ".sh", ".css"}  # fmt: skip
PAGES = {".html", ".htm"}
OFFICE = {".docx": r"word/document\.xml", ".odt": r"content\.xml", ".pptx": r"ppt/slides/slide\d+\.xml", ".odp": r"content\.xml"}
READABLE = PLAIN | PAGES | set(OFFICE) | {".pdf"}
BIGGEST = 60_000_000  # bytes
LONGEST = 1_500_000  # letters; more than any essay or manual
PIECE = 1200  # letters in one part


class CannotRead(RuntimeError):
    pass


def _plain(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _office(file: Path, wanted: str) -> str:
    """Word, PowerPoint and LibreOffice files are zip files with the text in XML."""
    lines: list[str] = []
    with zipfile.ZipFile(file) as inside:
        names = [n for n in inside.namelist() if re.fullmatch(wanted, n)]
        for name in sorted(names, key=lambda n: [int(d) for d in re.findall(r"\d+", n)]):
            if inside.getinfo(name).file_size > BIGGEST:
                raise CannotRead("it is too big")
            line: list[str] = []
            for event, part in ElementTree.iterparse(inside.open(name), events=("start", "end")):
                kind = part.tag.rsplit("}", 1)[-1]
                if event == "end" and kind in ("p", "h"):
                    # LibreOffice keeps the words in the paragraph itself, Word and PowerPoint in small parts called t.
                    text = "".join(line) if line else "".join(part.itertext())
                    lines.append(text.strip())
                    line = []
                    part.clear()
                elif event == "end" and kind == "t":
                    line.append(part.text or "")
                elif event == "end" and kind == "tab" and line:
                    line.append(" ")
    return "\n".join(lines)


def _pdf(file: Path) -> str:
    if (library := str(Path(__file__).with_name("pypdf.whl"))) not in sys.path:
        sys.path.append(library)
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    found, letters = [], 0
    try:
        reader = PdfReader(file)
        if reader.is_encrypted and not reader.decrypt(""):
            raise CannotRead("it has a password")
        for page in reader.pages:
            found.append(page.extract_text() or "")
            letters += len(found[-1])
            if letters > LONGEST:
                break
    except CannotRead:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, NotImplementedError, ImportError) as error:
        if not letters:
            raise CannotRead("the file is damaged or of an unusual kind") from error
    text = "\n\n".join(found)
    if len(re.sub(r"\s", "", text)) < 20:
        raise CannotRead("it only has pictures of text, such as a scan")
    return text


def read(file: Path) -> str:
    """The words in the file."""
    kind = file.suffix.lower()
    try:
        if file.stat().st_size > BIGGEST:
            raise CannotRead("it is too big")
        if kind == ".pdf":
            text = _pdf(file)
        elif kind in OFFICE:
            text = _office(file, OFFICE[kind])
        elif kind in READABLE:
            text = _plain(file.read_bytes())
            if kind in PAGES:
                text = re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", " ", text)
                text = unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<(?:br|/p|/div|/h\d|/li|/tr)\b[^>]*>", "\n", text)))
        else:
            raise CannotRead(f"I can't read {kind.lstrip('.') or 'this kind of'} files")
    except (OSError, zipfile.BadZipFile, ElementTree.ParseError, RuntimeError, NotImplementedError) as error:
        if isinstance(error, CannotRead):
            raise
        raise CannotRead("I couldn't open the file") from error
    text = re.sub(r"[ \t\xa0]+", " ", text.replace("\r", "").replace("\0", ""))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()[:LONGEST]
    if not text:
        raise CannotRead("there is no text in it")
    return text


def pieces(text: str, size: int = PIECE) -> list[str]:
    """The text in parts of about this many letters, cut between paragraphs or sentences."""
    found, part = [], ""
    for bit in re.split(r"(?<=\n)\n+|(?<=[.!?])\s+(?=[A-Z0-9\"'\u201c])|\n", text):
        bit = bit.strip()
        while len(bit) > size:  # no sentence is this long, so it is a table or code
            cut = bit.rfind(" ", size // 2, size)
            cut = cut if cut > 0 else size
            found += [p for p in (part, bit[:cut]) if p]
            part, bit = "", bit[cut:].strip()
        if len(part) + len(bit) > size:
            found.append(part)
            part = ""
        part = f"{part} {bit}".strip()
    return [*found, part] if part else found


COMMON = set("a an the and or but of to in on at for from with by about as is are was were be been do does did have has had i you he she it we they me my your his her its our their this that these those what which who whom whose when where why how can could will would should may might must not no yes there here say says said tell give please any some all more most much many jarvis according document file notes".split())  # fmt: skip


def search_words(question: str) -> str:
    """The question for SQLite's own text search: any of its words that mean something."""
    words = [w for w in dict.fromkeys(re.findall(r"\w+", question.lower())) if w not in COMMON and len(w) > 1]
    return " OR ".join(f'"{w}"' for w in words[:20])


def best(parts: list[str], question: str, count: int) -> list[str]:
    """The parts that the question is about, in the order of the text. The first ones if nothing fits."""
    wanted = search_words(question)
    numbers: list[int] = []
    if wanted:
        with sqlite3.connect(":memory:") as search:
            search.execute("CREATE VIRTUAL TABLE parts USING fts5(words, tokenize='porter unicode61')")
            search.executemany("INSERT INTO parts(rowid, words) VALUES (?, ?)", enumerate(parts))
            numbers = [n for (n,) in search.execute("SELECT rowid FROM parts WHERE parts MATCH ? ORDER BY rank LIMIT ?", (wanted, count))]
    return [parts[n] for n in sorted(numbers)] or parts[:count]
