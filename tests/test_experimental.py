import pytest

from jarvis import ask, experimental, lists, picks


@pytest.fixture(autouse=True)
def apart(monkeypatch, tmp_path):
    monkeypatch.setattr(lists, "FILE", tmp_path / "lists.json")
    monkeypatch.setattr(experimental, "load_config", dict)
    yield
    ask.forget()


def say(text):
    reply = experimental.handle_experimental(text)
    return reply and reply.text


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Jarvis, what's 15 percent of 80?", "That's 12."), ("what is 12 times 7", "That's 84."), ("How much is 100 divided by 8?", "That's 12.5."), ("what's twelve times seven?", "That's 84."),
        ("what's 2 plus 3 times 4", "That's 14."), ("What's 12x7?", "That's 84."), ("calculate 1,200 minus 350", "That's 850."), ("what is the square root of 144", "That's 12."),
        ("What's fifteen per cent of eighty", "That's 12."), ("how much is a hundred divided by four", "That's 25."), ("how many ounces are in two pounds", "2 pounds are 32 ounces."), ("20% off 50", "That's 40."), ("what's 9 squared?", "That's 81."), ("What's 5 divided by 0?", "You can't divide by zero."), ("what's 3.5 times 2?", "That's 7."), ("what percent of 80 is 20?", "25 percent."),
        ("What's 5 miles in kilometers?", "5 miles are 8.05 kilometers."), ("how many ounces are in 2 pounds?", "2 pounds are 32 ounces."), ("70 fahrenheit in celsius", "70 degrees Fahrenheit is 21.1 degrees Celsius."),
        ("convert 100 degrees celsius to fahrenheit", "100 degrees Celsius is 212 degrees Fahrenheit."), ("how many minutes in a day?", "1 day is 1,440 minutes."), ("60 miles per hour in kph", "60 miles per hour are 96.56 kph."), ("how many feet are in a mile", "1 mile is 5,280 feet."),
    ],
)
def test_math(text, answer):
    assert say(text) == answer


@pytest.mark.parametrize("text", ["What's 24/7 support?", "open Discord", "what's 2024", "what is over there", "what's the plus side", "how many people live in Japan", "set a timer for 5 minutes", "what is minus", "what happened in 1912", "9 ** 9 ** 9 ** 9", "how many days in a row", "type 2 plus 2", "add 5 minutes to the timer"])
def test_not_math(text):
    assert say(text) is None


def test_lists():
    assert say("Jarvis, add milk, eggs and Oreo cookies to my shopping list") == "Added milk, eggs and Oreo cookies to your shopping list."
    assert say("put clean my room and the desk on my to-do list") == "Added clean my room and the desk to your to-do list."
    assert say("add talk to mom to my to do list") == "Added talk to mom to your to-do list." and say("remove talk to mom from my to do list")
    assert "already" in say("add Milk to the grocery list")
    assert say("what's on my shopping list?") == "On your shopping list: milk, eggs, Oreo cookies."
    assert say("what do I have to do") == "On your to-do list: clean my room and the desk."
    assert say("cross off the milk from my shopping list") == "Milk is off your shopping list."
    assert say("I bought eggs") == "Nice. Eggs is off your shopping list." and say("I got a new game") is None
    assert "don't see" in say("remove bread from my shopping list")
    assert "Oreo cookies" in say("what's on my shopping list")


def test_clearing_a_list_asks_first():
    say("add milk to my shopping list")
    assert say("clear my shopping list").endswith("Say yes or no.") and lists.load()["shopping"] == ["milk"]
    assert ask.answer("yes")().text == "Your shopping list is empty." and not lists.load()


def test_a_broken_file_is_an_empty_list():
    lists.FILE.write_text("{oops")
    assert "nothing" in say("read my shopping list")


def test_chance(monkeypatch):
    assert say("flip a coin") in ("Heads.", "Tails.")
    assert say("roll a die") in [f"{n}." for n in range(1, 7)] and "together" in say("roll two dice") and say("roll a d20")
    assert 5 <= int(say("pick a number between 5 and ten").rstrip(".")) <= 10
    assert say("pick pizza or tacos") in ("Pizza.", "Tacos.") and say("choose between red, green and blue") in ("Red.", "Green.", "Blue.")
    assert say("pick up the phone") is None and say("play this song, please") is None and say("what should I do") is None


def test_picks_a_game_left_alone(monkeypatch):
    from jarvis import playtime, steam

    monkeypatch.setattr(steam, "installed_games", lambda: {"Terraria": "1", "Portal": "2", "Bongo Cat": "3"})
    monkeypatch.setattr(playtime, "minutes_played", lambda: {"1": (500, 100), "2": (300, 0)})
    assert say("what should I play?").startswith("How about Portal?")


def test_each_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(experimental, "load_config", lambda: {"experimental": {"math": False}})
    assert say("what's 2 plus 2") is None and say("flip a coin")


def test_screen_time(monkeypatch, tmp_path):
    from datetime import date, timedelta

    from jarvis import screentime

    monkeypatch.setattr(screentime, "FILE", tmp_path / "time.json")
    monkeypatch.setattr(screentime, "load_config", dict)
    assert "is off" in say("what's my screen time today?") and say("how long did I use Discord today") is None
    monkeypatch.setattr(screentime, "load_config", lambda: {"experimental": {"screen_time": True}})
    assert "haven't counted" in say("what's my screen time?")
    for app, minutes in (("Vesktop", 30), ("Firefox", 90), ("Vesktop", 15)):
        screentime.add(app, minutes * 60)
    assert say("what's my screen time today?") == "2 hours and 15 minutes today. Most of it: Firefox 1 hour and 30 minutes, Vesktop 45 minutes."
    assert say("how long did I use Discord today?") == "45 minutes today."
    screentime.add("Old", 60, date.today() + timedelta(days=screentime.KEEP + 1))
    assert len(screentime.load()) == 1  # older days are gone


def test_which_app_is_in_use(monkeypatch):
    from pathlib import Path

    from jarvis import focus, screentime
    from jarvis.apps import App

    apps = [App("Files", Path("org.kde.dolphin.desktop"))]
    monkeypatch.setattr(screentime, "WINDOWS", False)
    monkeypatch.setattr(screentime, "_locked", lambda: False)
    monkeypatch.setattr(screentime.games, "now", lambda: None)
    for program, name in (("org.kde.dolphin", "Files"), ("dolphin", "Files"), ("some-tool", "Some tool"), ("", "")):
        monkeypatch.setattr(focus, "ask_kwin", lambda question, called, program=program: program)
        assert screentime.in_use(apps) == name


def test_breaks():
    from jarvis.screentime import break_due

    assert [break_due(m * 60, 3600, told) for m, told in ((59, 0), (60, 0), (61, 1), (125, 1), (300, 0))] == [0, 1, 0, 2, 5]
    assert break_due(9999, 0, 0) == 0


def test_quiz_on_notes(monkeypatch, tmp_path):
    from jarvis import documents, party, quiz

    notes = tmp_path / "history notes.txt"
    notes.write_text("The Titanic sank in 1912. " * 5)
    monkeypatch.setattr(documents, "find", lambda name: notes if "history" in name else "none")
    monkeypatch.setattr(quiz.library, "folders", list)

    class Mind:
        def _chat(self, messages, options=None, format=None):
            if format is quiz.VERDICT:
                return {"content": '{"right": %s}' % ("true" if "iceberg" in messages[-1]["content"].split("said:")[1] else "false")}
            return {"content": '{"questions": [{"question": "When did it sink?", "answer": "1912"}, {"question": "What did it hit", "answer": "a big block of ice"}, {"question": "Who?", "answer": "Smith"}]}'}

    brain = Mind()
    ask_him = lambda t: experimental.handle_experimental(t, brain).text  # noqa: E731
    assert "couldn't find" in ask_him("quiz me on biology") and "need my brain" in say("quiz me on my history notes")
    assert ask_him("Jarvis, quiz me on my history notes") == "A quiz about history notes. Question 1: When did it sink?"
    answer = lambda t: party.handle_party(t, brain).text  # noqa: E731
    assert answer("in 1912") == "Correct. Question 2: What did it hit?"
    assert party.handle_party("open Discord", brain) is None
    assert answer("an iceberg") == "Correct: a big block of ice. Question 3: Who?"
    assert answer("no idea") == "It's Smith. That was the last one. You got 2 out of 3." and not party.is_on()
