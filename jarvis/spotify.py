"""Play songs, playlists and albums in the Spotify app. No Spotify login or API key is needed here."""

import re
import time

from jeepney import DBusAddress, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection

from . import web
from .pc import WINDOWS
from .playlists import to_link

PLAYER = DBusAddress(
    "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.spotify", "org.mpris.MediaPlayer2.Player"
)
PROPERTIES = DBusAddress("/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.spotify", "org.freedesktop.DBus.Properties")


def find(name: str, kind: str = "track") -> str | None:
    """Look a song, playlist or album up online and return its Spotify link."""
    try:
        results = web.results(f"{name} site:open.spotify.com/{kind}")
    except web.Offline:
        return None
    for result in results:
        if (link := to_link(result.get("href", ""))) and link.startswith(f"spotify:{kind}:"):
            return link
    return None


def running() -> bool:
    """Whether the app is there and answers, also without a window."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            answer = bus.send_and_get_reply(new_method_call(PROPERTIES, "Get", "ss", ("org.mpris.MediaPlayer2.Player", "PlaybackStatus")), timeout=2)
            return answer.header.message_type is not MessageType.error
    except (OSError, KeyError, ValueError, RuntimeError):
        return False


def go_on(seconds: float) -> bool:
    """Play what was on last, waiting for the app to start up. False if it stays quiet."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if now_playing():
            return True
        try:
            with open_dbus_connection(bus="SESSION") as bus:
                bus.send_and_get_reply(new_method_call(PLAYER, "Play"), timeout=2)
        except (OSError, KeyError, ValueError, RuntimeError):
            return False
        time.sleep(1)
    return False


def play(link: str, seconds: float) -> bool:
    """Ask the running Spotify app to play this link, waiting for it to start up if needed."""
    deadline = time.monotonic() + seconds
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            while True:
                reply = bus.send_and_get_reply(new_method_call(PLAYER, "OpenUri", "s", (link,)), timeout=5)
                if reply.header.message_type is not MessageType.error:
                    return True
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.5)
    except (OSError, KeyError, ValueError, RuntimeError):
        return False


def now_playing() -> str:
    """The song that Spotify is playing, or nothing when it is quiet or closed."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            answer = bus.send_and_get_reply(new_method_call(PROPERTIES, "GetAll", "s", ("org.mpris.MediaPlayer2.Player",)), timeout=2)
            if answer.header.message_type is MessageType.error:
                return ""
            player = answer.body[0]
            song = player["Metadata"][1]["mpris:trackid"][1]
            return str(song) if player["PlaybackStatus"][1] == "Playing" else ""
    except (OSError, KeyError, ValueError, RuntimeError, IndexError):
        return ""


def song_now() -> str:
    """What is playing in any player, as "Song by Artist". Empty if nothing is."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            daemon = DBusAddress("/org/freedesktop/DBus", "org.freedesktop.DBus", "org.freedesktop.DBus")
            names = bus.send_and_get_reply(new_method_call(daemon, "ListNames"), timeout=2).body[0]
            for name in sorted((n for n in names if n.startswith("org.mpris.MediaPlayer2.")), key=lambda n: "spotify" not in n):
                about = DBusAddress("/org/mpris/MediaPlayer2", name, "org.freedesktop.DBus.Properties")
                answer = bus.send_and_get_reply(new_method_call(about, "GetAll", "s", ("org.mpris.MediaPlayer2.Player",)), timeout=2)
                if answer.header.message_type is MessageType.error or answer.body[0]["PlaybackStatus"][1] != "Playing":
                    continue
                song = answer.body[0]["Metadata"][1]
                title, artists = (song.get(key, ("", ""))[1] for key in ("xesam:title", "xesam:artist"))
                if title:
                    by = ", ".join(a for a in artists if a) if isinstance(artists, list) else artists
                    return f"{title} by {by}" if by else str(title)
    except (OSError, KeyError, ValueError, RuntimeError, IndexError):
        pass
    return ""


def play_all(link: str, seconds: float) -> bool | None:
    """Open a playlist or album. True once a new song plays, None if it only opened, False if Spotify didn't answer.

    Some versions of Spotify only show the page. Pressing play then would go on with the old music, so that is left to the user.
    """
    before = now_playing()
    if not play(link, seconds):
        return False
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if (song := now_playing()) and song != before:
            return True
        time.sleep(0.25)
    return None


if WINDOWS:
    from .windows.controls import now_playing, play_last as go_on, play_track as play, running, song_now  # noqa: F811
