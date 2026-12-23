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
        ("20% off 50", "That's 40."), ("what's 9 squared?", "That's 81."), ("What's 5 divided by 0?", "You can't divide by zero."), ("what's 3.5 times 2?", "That's 7."), ("what percent of 80 is 20?", "25 percent."),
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
