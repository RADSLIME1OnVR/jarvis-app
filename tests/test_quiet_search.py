"""While gaming, web searches are answered out loud and the browser stays closed."""

from pathlib import Path

import pytest

from jarvis import main
from jarvis.memory import Memory
from jarvis import search as search_module
from jarvis.apps import App
from jarvis.brain import Brain


class FakeBrain:
    def __init__(self):
        self.asked = []
        self.memory = Memory()

    def heard_command(self, *_):
        pass

    def look_up(self, query):
        self.asked.append(query)
        return "Eight planks."


@pytest.fixture
def opened(monkeypatch):
    links = []
    monkeypatch.setattr(main, "installed", lambda: [App(n, Path(n)) for n in ("Firefox", "Spotify")])
    monkeypatch.setattr(main, "load_aliases", dict)
    monkeypatch.setattr(search_module, "_open_link", links.append)
    monkeypatch.setattr(search_module, "launch", lambda app, link="": links.append(link))
    monkeypatch.setattr(search_module, "switch_to", lambda *names: False)
    monkeypatch.setattr(search_module, "_default_browser", lambda: "")
    return links


@pytest.mark.parametrize(
    "text, asked",
    [
        ("Jarvis, search Google for a chest recipe", "chest recipe"),
        ("Jarvis, google chest recipe", "chest recipe"),
        ("Jarvis, search Firefox for chest recipe", "chest recipe"),
        ("Jarvis, open Firefox and search for chest recipe", "chest recipe"),
        ("Jarvis, search Wikipedia for creepers", "creepers wikipedia"),
    ],
)
def test_looks_it_up_instead_of_opening_the_browser(opened, text, asked):
    brain = FakeBrain()
    reply = main.respond(text, brain, browser=False)
    assert opened == [] and [q.removeprefix("a ") for q in brain.asked] == [asked]
    assert reply.text == "Eight planks." and reply.chat
    main.respond(text, brain)
    assert len(opened) == 1 and len(brain.asked) == 1


def test_video_searches_and_a_missing_brain_explain_themselves(opened):
    assert "normal mode" in main.respond("Jarvis, search YouTube for castles", FakeBrain(), browser=False).text
    assert "jarvis brain" in main.respond("Jarvis, google castles", None, browser=False).text
    assert opened == []


def test_other_things_still_open(opened):
    main.respond("Jarvis, open Firefox and go to YouTube", None, browser=False)
    main.respond("Jarvis, search Spotify for Monika", None, browser=False)
    assert opened == ["https://www.youtube.com", "spotify:search:monika"]


def test_brain_reads_the_results_without_any_tools(monkeypatch):
    from jarvis import brain as brain_module

    sent = []
    monkeypatch.setattr(brain_module.web, "search", lambda query: f"Results for {query}")
    monkeypatch.setattr(brain_module, "call", lambda path, body: sent.append(body) or {"message": {"content": "**Eight** planks."}})
    assert Brain("test").look_up("chest recipe") == "Eight planks."
    assert "tools" not in sent[0] and sent[0]["messages"][-1]["content"] == "Results for chest recipe"
    assert "internet is off" in Brain("test", {"internet": False}).look_up("chest recipe")
