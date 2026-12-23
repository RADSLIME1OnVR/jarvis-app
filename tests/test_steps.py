from pathlib import Path

import pytest

from jarvis import folders
from jarvis.apps import DEFAULT_ALIASES, App
from jarvis.commands import is_shut_down
from jarvis.listen import fix_words
from jarvis.steps import Hands, run_steps, split_steps, title_matches

APPS = [App(n, Path(f"{n}.desktop")) for n in ("Vesktop", "Steam", "Spotify", "Kate")]


def kinds(text):
    return [(s.kind, s.value, s.enter) for s in split_steps(text)]


OSCAR = [("open", "discord", False), ("chat", "new purple penguin unlocked", False), ("type", "W Oscar", True)]


@pytest.mark.parametrize(
    "said",
    [
        "Jarvis, open Discord, go to the group chat new purple penguin unlocked and type W Oscar and send it.",
        "Jarvis open discord go to the groupchat new purple penguin unlocked and type W Oscar and send it",
        "Jarvis, open Discord. Go to the group chat, new Purple Penguin Unlocked, and type W Oscar, and send it.",
        "Jarvis, open Discord and then go to New Purple Penguin Unlocked, then type W Oscar. Send it.",
        "Jarvis, please open Discord, go to the group chat called new purple penguin unlocked, type W Oscar, press enter.",
    ],
)
def test_the_discord_example(said):
    assert kinds(said) == OSCAR


@pytest.mark.parametrize(
    "said, expected",
    [
        ("Jarvis, open Kate and type I want to go and open it", [("open", "kate", False), ("type", "I want to go and open it", False)]),
        ("Jarvis, open Steam and then create a folder called mods", [("open", "steam", False), ("folder", "create a folder called mods", False)]),
        ("Jarvis, open Spotify and play Just Monika and open Steam", [("play", "just monika", False), ("open", "steam", False)]),
        ("Jarvis, open Discord and Steam", []),
        ("Jarvis, type hello and send it", []),
        ("Jarvis, open Steam", []),
        ("Jarvis, tell me a joke and open Steam", []),
    ],
)
def test_splits_only_clear_steps(said, expected):
    assert kinds(said) == expected


def run(said, in_chat=True, ready=True):
    log = []
    hands = Hands(
        open_ready=lambda app, new: log.append(("open", app.name)) or ready,
        go_to_chat=lambda app, chat: log.append(("chat", chat)),
        in_chat=lambda chat: in_chat,
        type_text=lambda text, enter: log.append(("type", text, enter)),
        search=lambda *a: log.append(a) or "ok",
        open_site=lambda site, browser: log.append((site, browser and browser.name)) or "ok",
    )
    return run_steps(split_steps(said), APPS, DEFAULT_ALIASES, hands), log


SAID = "Jarvis, open Discord, go to the group chat Zorchard and type W Oscar and send it"


def test_sends_in_the_right_chat():
    reply, log = run(SAID)
    assert log[-2:] == [("chat", "zorchard"), ("type", "W Oscar", True)] and "Sent" in reply.text


def test_does_not_send_when_the_chat_is_uncertain():
    reply, log = run(SAID, in_chat=False)
    assert log[-1] == ("type", "W Oscar", False) and "didn't send" in reply.text


def test_stops_when_an_app_does_not_open():
    reply, log = run(SAID, ready=False)
    assert log == [("open", "Vesktop")] and "stopped" in reply.text


def test_recognizes_the_chat_from_the_window_title():
    assert title_matches("(2) Discord | New Purple Penguin Unlocked", "new purple penguin unlock")
    assert not title_matches("Discord | Friends", "new purple penguin unlocked")
    assert not title_matches("Vesktop", "zorchard") and not title_matches("", "zorchard")


@pytest.fixture
def home(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(folders.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(folders, "special", lambda n: tmp_path / n.capitalize() if n in folders.SPECIAL else None)
    monkeypatch.setattr(folders, "show", shown.append)
    for name in ("Desktop", "Downloads", "Videos/Best Clips", ".secret/clips", "Documents/school/Math Homework"):
        (tmp_path / name).mkdir(parents=True)
    return tmp_path, shown


@pytest.mark.parametrize(
    "said, opened",
    [
        ("open my downloads", "Downloads"),
        ("open the downloads folder", "Downloads"),
        ("open the best clips folder", "Videos/Best Clips"),
        ("open the folder math homework", "Documents/school/Math Homework"),
        ("open the best clip folder in videos", "Videos/Best Clips"),
    ],
)
def test_opens_folders(home, said, opened):
    assert folders.handle_folder(said).startswith("Opening") and home[1] == [home[0] / opened]


def test_creates_folders(home):
    assert "Created clips in Desktop" in folders.handle_folder("create a folder called clips")
    assert "Created mods in Videos" in folders.handle_folder("make a new folder named mods in my videos folder")
    assert (home[0] / "Desktop/clips").is_dir() and (home[0] / "Videos/mods").is_dir()
    assert "already" in folders.handle_folder("create a folder called clips on my desktop")


def test_leaves_other_commands_alone(home):
    assert folders.handle_folder("open discord") is None and folders.handle_folder("play music") is None
    assert "couldn't find" in folders.handle_folder("open the unicorn folder")


@pytest.mark.parametrize(
    "heard, fixed",
    [
        ("Jarvis, OpenSteam and Spotify.", "Jarvis, Open Steam and Spotify."),
        ("Jarvis opened Steam.", "Jarvis open Steam."),
        ("Jarvis played just Monica.", "Jarvis play just Monica."),
        ("go to the orchard chat", "go to the Zorchard chat"),
        ("I opened the opening door", "I opened the opening door"),
    ],
)
def test_repairs_words(heard, fixed):
    assert fix_words(heard, ["Zorchard"]) == fixed


def test_shut_down_phrases():
    assert all(map(is_shut_down, ("Jarvis, kill yourself.", "Jarvis, shut down.", "Jarvis, turn yourself off")))
    assert not is_shut_down("Jarvis, shut down the computer") and not is_shut_down("Jarvis, turn off the lights")


FIREFOX = App("Firefox", Path("firefox.desktop"))


@pytest.mark.parametrize(
    "said, done",
    [
        ("Jarvis, open Firefox and go to YouTube.", [("youtube", "Firefox")]),
        ("Jarvis, open Firefox and search for castle builds", [("firefox", "castle builds", False)]),
        ("Jarvis, open Firefox, go to YouTube and search castle builds", [("youtube", "castle builds", False)]),
        ("Jarvis, open Steam and play Kate", [("open", "Kate")]),
        ("Jarvis, open Kate and play Steam", [("open", "Kate"), ("open", "Steam")]),
    ],
)
def test_websites_and_games_in_steps(monkeypatch, said, done):
    monkeypatch.setitem(globals(), "APPS", [*APPS, FIREFOX])
    assert run(said)[1] == done


def test_site_addresses():
    from jarvis.search import site_address

    assert site_address("YouTube") == "https://www.youtube.com"
    assert site_address("speedrun dot com") == site_address("speedrun.com") == "https://speedrun.com"
    assert site_address("the kitchen") is None


def test_finds_steam_games_in_every_library(tmp_path):
    from jarvis.apps import match_app
    from jarvis.commands import find_named
    from jarvis.steam import installed_games

    main, second = tmp_path / ".local/share/Steam/steamapps", tmp_path / "games/steamapps"
    main.mkdir(parents=True)
    second.mkdir(parents=True)
    (main / "libraryfolders.vdf").write_text(f'"libraryfolders" {{ "1" {{ "path"\t\t"{tmp_path}/games" }} }}')
    for folder, number, name in [(main, 620, "Portal 2"), (second, 730, "Counter-Strike 2"), (main, 1, "Proton 10.0")]:
        (folder / f"appmanifest_{number}.acf").write_text(f'"AppState"\n{{\n\t"appid"\t\t"{number}"\n\t"name"\t\t"{name}"\n}}')
    games = installed_games(tmp_path)
    assert games == {"Portal 2": "620", "Counter-Strike 2": "730"}
    apps = [App(n, Path(f"steam_app_{i}"), link=f"steam://rungameid/{i}") for n, i in games.items()]
    assert match_app("portal two", apps, DEFAULT_ALIASES).name == "Portal 2"
    assert match_app("cs2", apps, DEFAULT_ALIASES).name == "Counter-Strike 2"
    assert find_named("counter strike 2 on steam", apps, DEFAULT_ALIASES)[0].name == "Counter-Strike 2"


PENGUIN = "new purple penguin unlocked"


@pytest.mark.parametrize(
    "said, log",
    [
        ("Hey Jarvis, go to New Purple Penguin Unlocked and type W Oscar.", [("chat", PENGUIN), ("type", "W Oscar", False)]),
        ("Hey Jarvis, go to New Purple Penguin Unlocked on Discord and type W Oscar and hit enter", [("chat", PENGUIN), ("type", "W Oscar", True)]),
        ("Hey Jarvis, go to the New Purple Penguin Unlocked group chat on Discord and type W Oscar", [("chat", PENGUIN), ("type", "W Oscar", False)]),
        ("Jarvis, go to New Purple Penguin Unlocked on Discord", [("chat", PENGUIN)]),
        ("Jarvis, go to the group chat New Purple Penguin Unlocked", [("chat", PENGUIN)]),
    ],
)
def test_goes_to_a_chat_by_its_name(said, log):
    assert run(said)[1] == [("open", "Vesktop"), *log]


def test_go_to_an_app_still_means_the_app():
    assert run("Jarvis, go to Kate and type hello")[1] == [("open", "Kate"), ("type", "hello", False)]
    assert kinds("Jarvis, go to YouTube on Firefox") == [] and kinds("Jarvis, go to Steam") == []


def message(name, words):
    return [("chat", name, False), ("type", words, True)]


@pytest.mark.parametrize(
    "said, name, words",
    [
        ("Jarvis, say goodbye to Robin.", "Robin", "goodbye"),
        ("Jarvis, say goodbye to Robin on Discord and send it.", "Robin", "goodbye"),
        ("Jarvis, open Discord and say I'm going to bed to Robin.", "Robin", "I'm going to bed"),
        ("Jarvis, tell Robin I'm on my way.", "Robin", "I'm on my way"),
        ("Jarvis, tell Robin on Discord that dinner is ready.", "Robin", "dinner is ready"),
        ("Jarvis, tell New Purple Penguin that I'm late", "New Purple Penguin", "I'm late"),
        ("Jarvis, message Robin saying good game.", "Robin", "good game"),
        ("Jarvis, send a message to Robin saying good game.", "Robin", "good game"),
        ("Jarvis, send good game to Robin.", "Robin", "good game"),
        ("Jarvis, text Robin hello there", "Robin", "hello there"),
    ],
)
def test_messages_someone(said, name, words):
    assert kinds(said) == message(name, words)
    assert split_steps(said)[-1].guessed or "send it" in said


@pytest.mark.parametrize(
    "said",
    [
        "Jarvis, say hello to my little friend.",
        "Jarvis, say something nice to Robin.",
        "Jarvis, tell me a joke.",
        "Jarvis, say hi to everyone.",
        "Jarvis, tell Robin",
        "Jarvis, send it to Robin.",
        "Jarvis, send a message to Robin.",
        "Jarvis, say welcome to Discord.",
    ],
)
def test_other_sentences_send_nothing(said):
    assert not any(s.enter for s in split_steps(said))


def test_say_in_a_chat_sends_and_type_does_not():
    assert kinds("Jarvis, go to Robin and say goodbye")[-1] == ("type", "goodbye", True)
    assert kinds("Jarvis, go to Robin and type goodbye")[-1] == ("type", "goodbye", False)


def test_a_message_goes_only_to_the_right_chat():
    for right in (True, False):
        log = []
        hands = Hands(lambda app, new: True, lambda app, chat: log.append(chat), lambda chat: right, lambda text, enter: log.append((text, enter)), None, None)
        reply = run_steps(split_steps("Jarvis, say goodbye to Robin."), APPS, DEFAULT_ALIASES, hands)
        assert log == ["Robin", ("goodbye", right)]
        assert ("Sent." in reply.text) == right
