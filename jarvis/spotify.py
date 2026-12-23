"""Play a song in the Spotify app. No Spotify login or API key is needed here."""

import re
import time

from jeepney import DBusAddress, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection

from . import web
from .pc import WINDOWS

PLAYER = DBusAddress(
    "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.spotify", "org.mpris.MediaPlayer2.Player"
)
TRACK = re.compile(r"open\.spotify\.com/(?:intl-[a-z]+/)?track/([A-Za-z0-9]{22})")


def find_track(song: str) -> str | None:
    """Look the song up online and return its Spotify link."""
    try:
        results = web.results(f"{song} site:open.spotify.com/track")
    except web.Offline:
        return None
    for result in results:
        if found := TRACK.search(result.get("href", "")):
            return f"spotify:track:{found[1]}"
    return None


def play(track: str, seconds: float) -> bool:
    """Ask the running Spotify app to play the track, waiting for it to start up if needed."""
    deadline = time.monotonic() + seconds
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            while True:
                reply = bus.send_and_get_reply(new_method_call(PLAYER, "OpenUri", "s", (track,)), timeout=5)
                if reply.header.message_type is not MessageType.error:
                    return True
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.5)
    except (OSError, KeyError, ValueError, RuntimeError):
        return False


if WINDOWS:
    from .windows.controls import play_track as play  # noqa: F811
