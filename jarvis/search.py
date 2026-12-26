"""Search inside a website or an app, for example "search YouTube for castle builds"."""

import re
import subprocess
import time
import urllib.parse

from . import playlists, spotify
from .apps import App, launch, load_config, match_app, normalize, open_app
from .focus import Watcher, active_title, keep_away, switch_to
from .pc import WINDOWS
from .process import open_path
from .typing import find_text

GOOGLE = "https://www.google.com/search?q="
SITES = {
    "google": GOOGLE,
    "the web": GOOGLE,
    "the internet": GOOGLE,
    "youtube": "https://www.youtube.com/results?search_query=",
    "twitch": "https://www.twitch.tv/search?term=",
    "reddit": "https://www.reddit.com/search/?q=",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
    "amazon": "https://www.amazon.com/s?k=",
    "github": "https://github.com/search?q=",
    "modrinth": "https://modrinth.com/mods?q=",
    "curseforge": "https://www.curseforge.com/minecraft/search?search=",
}
HOMES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "twitch": "https://www.twitch.tv",
    "reddit": "https://www.reddit.com",
    "wikipedia": "https://www.wikipedia.org",
    "amazon": "https://www.amazon.com",
    "github": "https://github.com",
    "modrinth": "https://modrinth.com",
    "curseforge": "https://www.curseforge.com",
    "gmail": "https://mail.google.com",
    "netflix": "https://www.netflix.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
}
DOMAIN = re.compile(r"^(?:www )?(?P<name>[a-z0-9 ]+?) (?:dot )?(?P<end>com|net|org|gg|tv|io|co|edu|gov|ai|dev)$")
# Apps that open their own search page from a link, which is more reliable than typing.
APP_LINKS = {
    "spotify": "spotify:search:",
    "steam": "steam://openurl/https://store.steampowered.com/search/?term=",
}
# Ctrl+K in Discord jumps to a chat, server or person.
DISCORD = ("discord", "vesktop", "webcord", "legcord")
CHAT = re.compile(r"\s+(?:group chat|group|chat|server|channel|dms?)$")
BROWSERS = ("firefox", "zen browser", "brave", "brave web browser", "chromium", "google chrome", "vivaldi", "librewolf")
WINDOW_TIMEOUT = 20
SETTLE = 2.0  # a new window needs a moment before it accepts keys


def site_address(name: str) -> str | None:
    """The address of a known site, or of a spoken one such as "speedrun dot com"."""
    name = normalize(name).removesuffix(" website")
    if known := HOMES.get(name):
        return known
    found = DOMAIN.match(name)
    return f"https://{found['name'].replace(' ', '')}.{found['end']}" if found else None


def is_browser(app: App) -> bool:
    return normalize(app.name) in BROWSERS


def web_search_site(place: str, apps: list[App], aliases: dict[str, list[str]]) -> str | None:
    """The site a search at this place opens in the browser, or None if it opens an app."""
    name = normalize(place).removesuffix(" app").removeprefix("my ").removeprefix("the ")
    if link := SITES.get(name) or SITES.get(f"the {name}"):
        return "google" if link == GOOGLE else name
    app = match_app(name, apps, aliases)
    return "google" if app and is_browser(app) else None


def open_site(name: str, browser: App | None = None) -> str:
    """Go to a site, in the given browser or the usual one. Unknown names become a web search."""
    address = site_address(name)
    link = address or GOOGLE + urllib.parse.quote_plus(name)
    if browser:
        launch(browser, link)
        switch_to(browser.path.stem, browser.wm_class)
    else:
        _open_link(link)
        if usual := _default_browser():
            switch_to(usual)
    return f"Going to {name}." if address else f"Searching the web for {name}."


def open_result(link: str) -> None:
    """Open a page in the usual browser and bring it to the front."""
    _open_link(link)
    if usual := _default_browser():
        switch_to(usual)


def _open_link(link: str) -> None:
    open_path(link)


def _default_browser() -> str:
    try:
        name = subprocess.run(
            ["xdg-settings", "get", "default-web-browser"], capture_output=True, text=True, timeout=3
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return name.removesuffix(".desktop")


def open_ready(app: App, new: bool = False) -> bool:
    """Switch to the app or open it, and wait until it accepts keys. False if no window shows up."""
    with Watcher(app.path.stem, app.wm_class, new) as window:
        if window.was_open:
            time.sleep(0.3)
            return True
        launch(app)
        if not window.wait_until_open(WINDOW_TIMEOUT):
            return False
        if normalize(app.name) in DISCORD:
            window.wait_until_open(12)  # first comes a loading window, then the real one
            time.sleep(SETTLE)
        time.sleep(SETTLE)
    return True


def go_to_chat(app: App, chat: str) -> None:
    find_text(chat, "k")
    time.sleep(0.8)


def in_chat(chat: str) -> bool:
    """Whether Discord's window title names this chat. It can take a moment to change."""
    from .steps import title_matches

    for _ in range(5):
        if title_matches(active_title(), chat):
            return True
        time.sleep(0.5)
    print(f"I looked for {chat}, but Discord's window is called: {active_title()}", flush=True)
    return False


def _search_app(app: App, query: str) -> str:
    if not open_ready(app):
        return f"I opened {app.name}, but its window didn't show up in time to search."
    if normalize(app.name) in DISCORD:
        chat = CHAT.sub("", query)
        go_to_chat(app, chat)
        return f"Going to {chat} in {app.name}."
    find_text(query)
    return f"Searching {app.name} for {query}."


STARTING = 25.0  # seconds that Spotify takes at most to get its window up


def get_spotify(app: App) -> None:
    """Have it running, for playing something. It stays off the screen, unless the user wants to see it."""
    if load_config().get("extras", {}).get("show_spotify") is True:
        open_app(app)
    elif spotify.running():
        keep_away(app.path.stem, app.wm_class)
    else:
        keep_away(app.path.stem, app.wm_class, STARTING)
        launch(app)


def play_last(app: App) -> str:
    """ "Play some music" while nothing is on."""
    get_spotify(app)
    if spotify.go_on(WINDOW_TIMEOUT):
        return "Playing."
    open_app(app)
    return "I opened Spotify, but nothing was on that I could go on with. Tell me what to play."


def _play_all(app: App, wanted: playlists.Wanted) -> str | None:
    link = wanted.link or spotify.find(wanted.name, wanted.kind)
    if link is None:
        return None  # Spotify's own search is the next best thing
    get_spotify(app)
    if link.startswith("spotify:track:"):
        return f"Playing {wanted.name}." if spotify.play(link, WINDOW_TIMEOUT) else None
    started = spotify.play_all(link, WINDOW_TIMEOUT)
    if started is False:
        return "Spotify didn't answer, so I couldn't play that."
    if not started:
        open_app(app)  # he has to press play there
    return f"Playing {wanted.name}." if started else f"I opened {wanted.name} in Spotify, but it didn't start by itself. Press play there."


def _play_song(app: App, song: str) -> str | None:
    if wanted := playlists.wanted(song):
        return wanted.problem or _play_all(app, wanted)
    track = spotify.find(song)
    if track is None:
        return None
    get_spotify(app)
    return f"Playing {song}." if spotify.play(track, WINDOW_TIMEOUT) else None


def search(
    place: str, query: str, apps: list[App], aliases: dict[str, list[str]], play: bool = False
) -> str | None:
    """Do the search and say so, or return None if there is no such site or app.

    With play=True, Spotify starts the song. Other places only show the results.
    """
    name = normalize(place).removesuffix(" app").removeprefix("my ")
    app = match_app(name, apps, aliases)
    link = SITES.get(name) or SITES.get(name.removeprefix("the "))
    if link is None and app and is_browser(app):
        link = GOOGLE
    if link:
        _open_link(link + urllib.parse.quote_plus(query))
        if browser := _default_browser():
            switch_to(browser)
        return f"Searching {'the web' if link == GOOGLE else place} for {query}."
    if app is None:
        return None
    if play and normalize(app.name) == "spotify" and (playing := _play_song(app, query)):
        return playing
    if app_link := APP_LINKS.get(normalize(app.name)):
        _open_link(app_link + urllib.parse.quote(query))
        switch_to(app.path.stem, app.wm_class)
        return f"Searching {app.name} for {query}."
    return _search_app(app, query)


if WINDOWS:
    from .windows.focus import default_browser as _default_browser  # noqa: F811
