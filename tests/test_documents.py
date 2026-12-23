import os
import time
import zipfile
from pathlib import Path

import pytest

from jarvis import documents, texts


class Reader:
    def __init__(self):
        self.asked = []

    def work_on(self, task, text, what="", plain=False):
        self.asked.append((task, text))
        return "An answer."


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in documents.PLACES:
        (tmp_path / name).mkdir()
    monkeypatch.setattr(documents, "special", lambda name: tmp_path / name)
    monkeypatch.setattr(documents, "find_folder", lambda name: tmp_path / name)
    monkeypatch.setattr(documents, "active_title", lambda: "")
    monkeypatch.setattr(documents, "last", documents.Last())
    for age, (name, words) in enumerate({"downloads/castle_report-final.txt": "Castles are old.", "downloads/HistoryEssay.md": "The war ended in 1945.", "documents/shopping list.txt": "Milk.", "downloads/tool.py": "print()"}.items()):
        file = tmp_path / name
        file.write_text(words)
        os.utime(file, (time.time() - 100 * (10 - age),) * 2)
    return tmp_path


@pytest.mark.parametrize(
    "said, text",
    [
        ("summarize the document in my Downloads folder", "The war ended in 1945."),
        ("summarize the newest file", "Milk."),
        ("summarize my castle report file", "Castles are old."),
        ("summarize the file called shopping list", "Milk."),
        ("what does my history essay say about the war?", "The war ended in 1945."),
        ("sum up my history essay in two sentences", "The war ended in 1945."),
        ("explain the castle report document in downloads like I'm five", "Castles are old."),
        ("check my history essay for the date of the war", "The war ended in 1945."),
    ],
)
def test_finds_the_document(home, said, text):
    brain = Reader()
    reply = documents.handle_documents(f"Jarvis, {said}", brain)
    assert reply.private and [t for _, t in brain.asked] == [text], reply


@pytest.mark.parametrize("said", ["summarize this", "read my clipboard", "what's in my inventory", "what does the fox say", "open my documents", "check the weather", "explain black holes", "open file explorer", "what does it say about towers", "check my files", "look at my screen", "read me a story"])
def test_leaves_the_rest_alone(home, said):
    reply = documents.handle_documents(f"Jarvis, {said}", Reader())
    assert reply is None or said == "check my files"


def test_goes_on_about_the_same_document(home):
    brain = Reader()
    documents.handle_documents("Jarvis, summarize my history essay", brain)
    documents.handle_documents("Jarvis, what does it say about the end?", brain)
    assert "about the end" in brain.asked[1][0] and "1945" in brain.asked[1][1]


def test_this_document_is_the_one_on_the_screen(home, monkeypatch):
    monkeypatch.setattr(documents, "active_title", lambda: "castle_report-final.txt — Kate")
    brain = Reader()
    documents.handle_documents("Jarvis, summarize this document", brain)
    assert brain.asked[0][1] == "Castles are old."


def test_says_what_is_wrong(home):
    assert "couldn't find a document called dragon" in documents.handle_documents("Jarvis, summarize my dragon essay", Reader()).text
    assert "need my brain" in documents.handle_documents("Jarvis, summarize my history essay", None).text
    (home / "downloads" / "broken.pdf").write_bytes(b"%PDF-1.4 nothing")
    assert "damaged" in documents.handle_documents("Jarvis, summarize the broken pdf", Reader()).text


def test_long_documents_are_read_in_parts(home):
    (home / "documents" / "long novel.txt").write_text("\n\n".join(f"Chapter {i}. " + "Words go here. " * 60 for i in range(200)))
    brain = Reader()
    assert "not all of it" in documents.handle_documents("Jarvis, summarize the long novel file", brain).text
    assert len(brain.asked) == documents.PARTS + 1 and all(len(t) <= documents.AT_ONCE for _, t in brain.asked)
    documents.handle_documents("Jarvis, what does it say about chapter 137?", brain)
    assert "Chapter 137." in brain.asked[-1][1] and len(brain.asked[-1][1]) < documents.AT_ONCE


def test_reads_word_and_others(tmp_path):
    word = tmp_path / "a.docx"
    with zipfile.ZipFile(word, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="x"><w:body><w:p><w:r><w:t>Hello </w:t></w:r><w:r><w:t>there.</w:t></w:r></w:p><w:p><w:r><w:t>Bye.</w:t></w:r></w:p></w:body></w:document>')
    assert texts.read(word) == "Hello there.\nBye."
    libre = tmp_path / "a.odt"
    with zipfile.ZipFile(libre, "w") as z:
        z.writestr("content.xml", '<o:doc xmlns:o="o" xmlns:text="t"><text:h>Title</text:h><text:p>One <text:span>two</text:span>.</text:p></o:doc>')
    assert texts.read(libre) == "Title\nOne two."
    page = tmp_path / "a.html"
    page.write_text("<html><script>bad()</script><h1>Hi</h1><p>a &amp; b</p></html>")
    assert texts.read(page).split() == ["Hi", "a", "&", "b"]
    for name, data in {"empty.txt": b" ", "no.docx": b"not a zip", "x.exe": b"MZ"}.items():
        (tmp_path / name).write_bytes(data)
        with pytest.raises(texts.CannotRead):
            texts.read(tmp_path / name)


def test_pieces_keep_every_word():
    text = "A sentence here. " * 300 + "x" * 5000 + "\n\nThe end."
    parts = texts.pieces(text)
    assert max(map(len, parts)) <= texts.PIECE and "".join("".join(parts).split()) == "".join(text.split())
    assert "The end." in texts.best(parts, "how does it end?", 1)[0]


@pytest.mark.parametrize(("text", "called"), [
    ("summarize the document homework", "homework"), ("summarize the pdf for me", None), ("summarize the latest file in downloads", None), ("read the file notes in my downloads", "notes"),
])  # fmt: skip
def test_the_name_can_come_last(text, called):
    assert documents.WORK.match(text)["called"] == called
