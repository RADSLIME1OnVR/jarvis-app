import json
import os
from pathlib import Path

import pytest

from jarvis import brain as brain_module, context
from jarvis import memory as module
from jarvis.apps import App
from jarvis.brain import Brain
from jarvis.memory import ChatMemory, Memory, handle_memory, to_user, worth_learning_from
from jarvis.modes import GAMING, NORMAL


@pytest.fixture
def memory(tmp_path):
    return Memory(tmp_path / "memory.json")


def said(text, memory):
    reply = handle_memory(text, memory)
    return reply and reply.text


def test_remembers_after_a_restart_and_forgets(memory):
    assert said("Jarvis, remember that my favorite game is Geometry Dash.", memory) == "I will remember that your favorite game is Geometry Dash."
    said("Jarvis, remember I play guitar", memory)
    again = Memory(memory.file)
    assert said("Jarvis, what do you remember about me?", again) == "Your favorite game is Geometry Dash. You play guitar."
    assert memory.file.stat().st_mode & 0o077 == 0
    assert "guitar" in said("Jarvis, forget that", again)
    assert "Geometry Dash" in said("Jarvis, forget my favorite game", again) and Memory(memory.file).facts == []


def test_a_new_favorite_replaces_the_old_one(memory):
    said("Jarvis, remember my favorite game is Terraria", memory)
    said("Jarvis, remember that my favorite game is Celeste", memory)
    assert [f["fact"] for f in memory.facts] == ["my favorite game is Celeste"]


def test_forgetting_everything_can_be_undone(memory):
    said("Jarvis, remember that I play guitar", memory)
    assert "forgot everything" in said("Jarvis, forget everything", memory) and Memory(memory.file).facts == []
    said("Jarvis, remember everything again", memory)
    assert [f["fact"] for f in memory.facts] == ["I play guitar"]


@pytest.mark.parametrize("text", ["Jarvis, remember when we met?", "Jarvis, forget it, open Steam", "Jarvis, open Steam", "Jarvis, do you know what time it is?"])
def test_other_sentences_are_left_alone(memory, text):
    assert said(text, memory) is None


def test_a_broken_file_does_not_stop_him(memory):
    memory.file.write_text("{oops")
    assert Memory(memory.file).facts == []


def test_only_learns_what_the_user_really_said(memory):
    heard = ["I play guitar in a band called Rust Belt.", "My password is hunter two."]
    found = ["I play guitar in a band called Rust Belt", "I live in Paris", "My password is hunter two", "Guitar band"]
    assert memory.learn(found, heard) == ["I play guitar in a band called Rust Belt"]


def test_questions_and_requests_teach_nothing():
    text = "What game do I like? I like Terraria. Can you open my folder. My address is 12 Oak Street. That is cool."
    assert worth_learning_from(text) == ["I like Terraria."]


def test_what_he_was_told_outlasts_what_was_mentioned(memory, monkeypatch):
    monkeypatch.setattr(module, "MOST", 2)
    memory.add("I play guitar", told=True)
    memory.add("I like pizza", told=False)
    memory.add("I like rain", told=False)
    assert [f["fact"] for f in memory.facts] == ["I play guitar", "I like rain"]


def test_brain_learns_from_a_chat_but_not_while_gaming(memory, monkeypatch):
    sent, shown = [], []

    def call(path, body):
        sent.append(body)
        return {"message": {"content": json.dumps({"important": ["My dog is called Biscuit"], "now": ["I am walking my dog"], "outdated": []}) if body.get("format") else "Nice."}}

    monkeypatch.setattr(brain_module, "call", call)
    monkeypatch.setattr(brain_module, "LEARN_AFTER", 999)
    brain = Brain("test")
    brain.memory, brain.chat, brain.told = memory, ChatMemory(memory.file.with_name("chat.json")), shown.append
    nothing = lambda *a: None  # noqa: E731
    brain.ask("My dog is called Biscuit. I am walking my dog.", [], {}, nothing, nothing, nothing)
    brain.follow(GAMING)
    assert brain.learn_now() == []
    brain.follow(NORMAL)
    assert brain.learn_now() == ["My dog is called Biscuit"] and "Biscuit" in shown[0]
    brain.ask("Hi.", [], {}, nothing, nothing, nothing)
    rules = sent[-1]["messages"][0]["content"]
    assert "Biscuit" in rules and rules.index("earlier in this chat") < rules.index("I am walking my dog")
    brain.learning and brain.learning.cancel()


def test_the_chat_memory_ends_with_the_chat(memory, monkeypatch):
    chat = ChatMemory(memory.file.with_name("chat.json"))
    assert chat.learn(["I'm building a castle"], ["I'm building a castle tonight."])
    memory.add("I like rain", told=False)
    assert handle_memory("Jarvis, what have we talked about?", memory, chat).text == "In this chat you said: You're building a castle."
    assert "castle" in chat.for_brain() and "castle" not in memory.for_brain()
    old = module.time.time() - module.CHAT_LASTS + 60
    os.utime(chat.file, (old, old))
    chat.keep_going()
    assert module.time.time() - chat.file.stat().st_mtime < 60 and chat.all()
    old -= 120
    os.utime(chat.file, (old, old))
    assert chat.all() == [] and not chat.file.exists() and memory.all()
    chat.add("I'm tired", told=False)
    handle_memory("Jarvis, forget this chat", memory, chat)
    assert chat.all() == [] and memory.all()


def test_new_facts_replace_old_ones(memory):
    for fact in ("I play Geometry Dash the most", "I like pizza", "My dog is Biscuit"):
        memory.add(fact, told=False)
    memory.learn(["I play Terraria the most"], ["I play Terraria the most now."], ["I play Geometry Dash the most", "I like pizza"])
    assert [f["fact"] for f in memory.all()] == ["I like pizza", "My dog is Biscuit", "I play Terraria the most"]  # pizza has nothing to do with it


def test_speaks_about_the_user():
    assert to_user("I'm 6 feet tall and my cat loves me") == "you're 6 feet tall and your cat loves you"
    assert to_user("I like when you keep your answers short") == "you like when I keep my answers short"


def test_context_shows_everything_he_knows(memory, monkeypatch):
    monkeypatch.setattr(context, "load_config", lambda: {"voice": {"name": "Tony"}, "brain": {"city": "Seattle", "state": "Washington"}})
    running = Memory(memory.file)  # the Jarvis that is listening while the user types in a terminal
    memory.add("my favorite game is Terraria", told=True)
    memory.add("I play guitar", told=False)
    shown = context.report(memory)
    assert "Your name: Tony" in shown and "Seattle, Washington" in shown and "2 of 80 important" in shown
    told, learned = shown.split("he picked up from your chats")
    assert "1. Your favorite game is Terraria" in told and "2. You play guitar" in learned
    assert "guitar" in running.for_brain()
    assert context.forget(memory, 2) == "Forgot: You play guitar"
    assert "guitar" not in running.for_brain()
    assert "no number 9" in context.forget(memory, 9)
    assert "Terraria" in said("Jarvis, show me your context", running)


def test_as_well_is_not_part_of_an_app_name():
    from jarvis.commands import FILLER

    assert FILLER.sub("", "spotify as well") == FILLER.sub("", "spotify too") == "spotify"


def test_actions_stay_actions_in_the_conversation(memory, monkeypatch):
    sent = []
    calls = [{"function": {"name": "open_apps", "arguments": {"names": ["Kate"]}}}]

    def call(path, body):
        if body.get("format"):  # a brain from an earlier test, which learns a few seconds later
            return {"message": {"content": "{}"}}
        sent.append(body["messages"])
        return {"message": {"content": "", "tool_calls": calls}}

    monkeypatch.setattr(brain_module, "call", call)
    brain = Brain("test")
    brain.memory = memory
    ask = lambda text: brain.ask(text, [App("Kate", Path("kate"), "")], {}, lambda *a: True, print, print)  # noqa: E731
    brain.heard_command("open Spotify", "Opening Spotify.")
    ask("and my text editor")
    assert "open Spotify" in sent[0][-1]["content"]
    ask("again")
    kept = sent[1][-5:-1]
    assert [m["role"] for m in kept] == ["user", "assistant", "tool", "assistant"] and kept[1]["tool_calls"] == calls
    for _ in range(9):
        ask("again")
    assert brain.history[0]["role"] == "user" and len(brain.history) <= brain_module.REMEMBER


def test_saying_it_is_done_without_doing_it_gets_a_second_try(memory, monkeypatch):
    answers = [{"content": "I've opened Kate for you."}, {"content": "", "tool_calls": [{"function": {"name": "open_apps", "arguments": {"names": ["Kate"]}}}]}]
    monkeypatch.setattr(brain_module, "call", lambda path, body: {"message": answers.pop(0)})
    brain = Brain("test")
    brain.memory = memory
    opened = []
    brain.ask("same with my editor", [App("Kate", Path("kate"), "")], {}, lambda app, new: opened.append(app.name) or True, print, print)
    assert opened == ["Kate"]


def test_explains_a_slow_answer(memory, monkeypatch):
    from jarvis import usage

    monkeypatch.setattr(usage, "brain_on_card", lambda: False)
    monkeypatch.setattr(brain_module, "call", lambda path, body: {"message": {"content": "Hi."}, "load_duration": 20e9, "eval_duration": 5e9})
    brain = Brain("test")
    brain.memory = memory
    brain.ask("Hi", [], {}, print, print, print)
    assert "20 seconds to load" in (why := brain.why_slow()) and usage.WHERE[False] in why
    assert brain.why_slow() == ""


def test_admits_when_it_only_opened_the_chat(memory, monkeypatch):
    calls = [{"function": {"name": "search_in", "arguments": {"place": "Discord", "query": "robin"}}}]
    monkeypatch.setattr(brain_module, "call", lambda path, body: {"message": {"content": "", "tool_calls": calls}})
    brain = Brain("test")
    brain.memory = memory
    reply = brain.ask("say something nice to robin", [], {}, print, print, lambda *a: "Going to robin in Vesktop.")
    assert "didn't type or send anything" in reply.text
