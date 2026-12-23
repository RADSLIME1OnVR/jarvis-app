from pathlib import Path

import pytest

from jarvis.apps import DEFAULT_ALIASES, find_appimages, find_apps, load_aliases, nicknames
from jarvis.commands import ABILITIES, greeting, handle, is_complete, is_goodbye, needs_brain
from jarvis.focus import window_names


def desktop(folder, app_id, name, extra=""):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{app_id}.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName={name}\nExec=true %U\n{extra}"
    )


def no_typing(text, enter):
    raise AssertionError("typed by mistake")


def no_search(place, query, play):
    raise AssertionError("searched by mistake")


@pytest.fixture
def apps(tmp_path):
    system, flatpak = tmp_path / "system", tmp_path / "flatpak"
    for app_id, name in [("firefox", "Firefox"), ("chrome", "Google Chrome"), ("steam", "Steam"), ("kitty", "kitty")]:
        desktop(system, app_id, name)
    desktop(system, "secret", "Hidden Helper", "NoDisplay=true\n")
    desktop(flatpak, "dev.vencord.Vesktop", "Vesktop")
    return find_apps([system, flatpak])


@pytest.mark.parametrize(
    "said, opened",
    [
        ("Hey Jarvis, open Vesktop.", ["Vesktop"]),
        ("Hey, Jarvis. Open Discord!", ["Vesktop"]),
        ("hey jarvis open desktop", ["Vesktop"]),
        ("Open up Chrome, please.", ["Google Chrome"]),
        ("launch the terminal", ["kitty"]),
        ("Can you start my Steam app for me?", ["Steam"]),
        ("open Discord and Steam", ["Vesktop", "Steam"]),
        ("open fire fox", ["Firefox"]),
        ("open hidden helper", []),
        ("open photoshop", []),
        ("what time is it", []),
        ("", []),
    ],
)
def test_opens_the_right_app(apps, said, opened):
    launched = []
    handle(said, apps, DEFAULT_ALIASES, lambda a, new=False: launched.append(a.name), no_typing, no_search)
    assert launched == opened


def test_discord_is_used_when_vesktop_is_missing(tmp_path):
    desktop(tmp_path, "discord", "Discord")
    launched = []
    handle("open vesktop", find_apps([tmp_path]), DEFAULT_ALIASES, lambda a, new=False: launched.append(a.name), no_typing, no_search)
    assert launched == ["Discord"]


def test_speaks_when_opening_but_not_after_typing(apps):
    opening = handle("open discord", apps, DEFAULT_ALIASES, lambda a, new: False, no_typing, no_search)
    assert opening.important and opening.text == "Opening Discord."
    typing = handle("type hi", apps, DEFAULT_ALIASES, no_typing, lambda *a: None, no_search)
    assert not typing.important


def test_explains_what_it_can_do(apps):
    assert handle("Hey Jarvis, what can you do?", apps, DEFAULT_ALIASES, lambda a, new: False, no_typing, no_search).text == ABILITIES


def test_window_names_cover_flatpak_ids():
    assert window_names("dev.vencord.Vesktop", "vesktop") == ["dev.vencord.vesktop", "vesktop"]


def test_discord_means_vesktop_even_when_both_are_installed(tmp_path):
    desktop(tmp_path, "discord", "Discord")
    desktop(tmp_path, "vesktop", "Vesktop")
    launched = []
    handle("open discord", find_apps([tmp_path]), DEFAULT_ALIASES, lambda a, new=False: launched.append(a.name), no_typing, no_search)
    assert launched == ["Vesktop"]


@pytest.mark.parametrize("said", ["open minecraft", "Hey Jarvis, I wanna play Minecraft."])
def test_minecraft_means_lunar_client(tmp_path, said):
    desktop(tmp_path, "prism", "Prism Launcher")
    for file, mode in [("Lunar Client-3.4.0-ow.AppImage", 0o755), ("Blocked-1.0.AppImage", 0o644)]:
        (tmp_path / file).touch()
        (tmp_path / file).chmod(mode)
    images = find_appimages([tmp_path])
    assert [a.name for a in images] == ["Lunar Client"]
    apps, launched = find_apps([tmp_path]) + images, []
    handle(said, apps, DEFAULT_ALIASES, lambda a, new=False: launched.append(a.name), no_typing, no_search)
    assert launched == ["Lunar Client"]
    assert nicknames(apps, DEFAULT_ALIASES)["minecraft"] == "Lunar Client"


def test_user_copy_of_an_app_wins(tmp_path):
    desktop(tmp_path / "user", "steam", "Steam", "NoDisplay=true\n")
    desktop(tmp_path / "system", "steam", "Steam")
    assert find_apps([tmp_path / "user", tmp_path / "system"]) == []


def test_config_adds_aliases(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text('[aliases]\n"my game" = "steam"\n')
    assert load_aliases(config)["my game"] == ["steam"]


@pytest.mark.parametrize(
    "said, expected",
    [
        ("Jarvis, search YouTube for castle builds.", ("youtube", "castle builds")),
        ("Hey Jarvis, go on Spotify and search for Daft Punk.", ("spotify", "daft punk")),
        ("look up creeper farm on YouTube", ("youtube", "creeper farm")),
        ("search for games in Steam", ("steam", "games")),
        ("google best gaming mouse", ("google", "best gaming mouse")),
    ],
)
def test_searches_in_the_right_place(apps, said, expected):
    searched = []

    def search(place, query, play):
        searched.append((place, query))
        return "ok"

    handle(said, apps, DEFAULT_ALIASES, no_typing, no_typing, search)
    assert searched == [expected]


@pytest.mark.parametrize(
    "said, app, new",
    [
        ("Jarvis, open Firefox.", "Firefox", False),
        ("Jarvis, open a new Firefox.", "Firefox", True),
        ("open another Firefox window", "Firefox", True),
        ("open a new kitty", "kitty", True),
    ],
)
def test_new_asks_for_another_window(apps, said, app, new):
    launched = []
    handle(said, apps, DEFAULT_ALIASES, lambda a, n: launched.append((a.name, n)), no_typing, no_search)
    assert launched == [(app, new)]


def test_says_when_it_only_switched(apps):
    assert handle("open steam", apps, DEFAULT_ALIASES, lambda a, n: True, no_typing, no_search).text == "Switching to Steam."


@pytest.mark.parametrize(
    "said, done",
    [
        ("Jarvis, open Steam.", True),
        ("Jarvis, press enter.", True),
        ("Jarvis, type hello", False),
        ("Jarvis, search YouTube for", False),
        ("Jarvis, search YouTube for cats", False),
        ("Jarvis, open", False),
        ("Jarvis.", False),
        ("How do I open Steam", False),
    ],
)
def test_acts_early_only_on_complete_commands(apps, said, done):
    assert is_complete(said, apps, DEFAULT_ALIASES) is done


@pytest.mark.parametrize(
    "said, expected",
    [
        ("Jarvis, open Spotify and play Just Monika from Random Encounters.", ("spotify", "just monika from random encounters", True)),
        ("Jarvis, play Just Monika by Random Encounters", ("spotify", "just monika by random encounters", True)),
        ("play lofi beats on YouTube", ("youtube", "lofi beats", True)),
        ("Jarvis, search for the Zorchard group chat on Discord.", ("discord", "zorchard group chat", False)),
    ],
)
def test_plays_songs_and_finds_chats(apps, said, expected):
    asked = []
    handle(said, apps, DEFAULT_ALIASES, no_typing, no_typing, lambda *a: asked.append(a) or "ok")
    assert asked == [expected]


def test_play_still_opens_games(apps):
    launched = []
    handle("play steam", apps, DEFAULT_ALIASES, lambda a, n: launched.append(a.name), no_typing, no_search)
    assert launched == ["Steam"]


def test_discord_search_jumps_to_the_chat(monkeypatch):
    from jarvis import search

    typed = []

    class Open:
        was_open = True
        __init__ = lambda self, *a: None  # noqa: E731
        __enter__ = lambda self: self  # noqa: E731
        __exit__ = lambda self, *a: None  # noqa: E731

    monkeypatch.setattr(search, "Watcher", Open)
    monkeypatch.setattr(search, "find_text", lambda *a: typed.append(a))
    vesktop = search.App("Vesktop", Path("vesktop.desktop"))
    search.search("discord", "zorchard group chat", [vesktop], DEFAULT_ALIASES)
    assert typed == [("zorchard", "k")]


@pytest.mark.parametrize("said", ["That's all.", "Thanks, Jarvis.", "Never mind.", "Jarvis, stop."])
def test_goodbye_ends_the_conversation(said):
    assert is_goodbye(said)


def test_goodbye_is_not_part_of_a_longer_sentence():
    assert not is_goodbye("Stop, what about Steam?") and not is_goodbye("No, the other one")


def test_starter_config_is_valid_and_never_overwritten(tmp_path, monkeypatch):
    from jarvis import apps as apps_module

    monkeypatch.setattr(apps_module, "open_detached", lambda command: None)
    config = tmp_path / "jarvis" / "config.toml"
    apps_module.edit_config(config)
    assert apps_module.load_config(config) == {"voice": {}, "brain": {}, "games": {}, "aliases": {}, "playlists": {}, "routines": {}, "when_playing": {}, "experimental": {}, "extras": {}, "game_commands": {}, "screen": {}}
    config.write_text("[voice]\nvolume = 1\n")
    apps_module.edit_config(config)
    assert apps_module.load_config(config)["voice"] == {"volume": 1}


@pytest.mark.parametrize(
    "said, answer",
    [("Hello, Jarvis.", "Yes, Tony?"), ("Jarvis, hello!", "Hello, Tony."), ("Hey Jarvis.", "Yes, Tony?")],
)
def test_greets_by_name_and_keeps_listening(said, answer):
    reply = handle(said, [], {}, no_typing, no_typing, no_search, "Tony")
    assert reply.text == answer and reply.chat


@pytest.mark.parametrize("hour, words", [(9, "Good morning, Tony."), (13, "Good afternoon, Tony."), (23, "Good evening, Tony.")])
def test_greeting_fits_the_time(hour, words):
    assert greeting("Tony", hour) == words


def test_a_rough_transcript_must_name_the_app_exactly(apps):
    assert is_complete("open discord", apps, DEFAULT_ALIASES, exact=True)
    assert is_complete("open steem", apps, DEFAULT_ALIASES)
    assert not is_complete("open steem", apps, DEFAULT_ALIASES, exact=True)


@pytest.mark.parametrize(
    "said, needed",
    [
        ("Jarvis, what's the weather?", True),
        ("Jarvis, tell me a joke", True),
        ("Jarvis, how do I open a door", True),
        ("Jarvis, open steem", False),
        ("Jarvis, type hello", False),
        ("Jarvis.", False),
    ],
)
def test_loads_the_brain_only_when_it_will_be_used(said, needed):
    assert needs_brain(said) is needed
