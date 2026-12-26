"""Volume, music, windows and Discord's buttons."""

import time

from ..commands import Reply
from ..process import open_path
from . import api
from .focus import matches, switch_to
from .modern import ask_windows

PLAYING, PAUSED = 4, 5


def _speakers():
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    return AudioUtilities.GetSpeakers().EndpointVolume


def _with_speakers(do, problem: str) -> str:
    """Empty if it worked."""
    try:
        do(_speakers())
    except Exception as error:  # no speakers, or something else in Windows's sound system
        print(f"{problem} {error}", flush=True)
        return problem
    return ""


def set_volume(level: int) -> Reply:
    level = max(0, min(100, level))
    problem = _with_speakers(lambda s: s.SetMasterVolumeLevelScalar(level / 100, None), "I couldn't change the volume.")
    return Reply(problem) if problem else Reply(f"Volume {level} percent.", important=False)


def change_volume(step: int) -> Reply:
    now: list[int] = []
    if problem := _with_speakers(lambda s: now.append(round(100 * s.GetMasterVolumeLevelScalar())), "I couldn't change the volume."):
        return Reply(problem)
    return set_volume(now[0] + step)


def mute_sound(mute: bool) -> Reply:
    problem = _with_speakers(lambda s: s.SetMute(int(mute), None), "I couldn't mute the sound.")
    return Reply(problem) if problem else Reply("Sound is off." if mute else "Sound is back on.", important=False)


async def _ask_player(method: str) -> str:
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

    players = []
    for session in (await Manager.request_async()).get_sessions():
        status = int(session.get_playback_info().playback_status)
        players.append((status == PLAYING, status == PAUSED, "spotify" in session.source_app_user_model_id.lower(), len(players), session))
    if not players:
        return "Nothing is playing."
    player = max(players)[-1]
    do = {"Pause": player.try_pause_async, "Play": player.try_play_async, "Next": player.try_skip_next_async, "Previous": player.try_skip_previous_async}[method]
    return "" if await do() else "The player didn't let me do that."


def media(method: str, words: str) -> Reply:
    """Control the player that is playing, or else the one that is paused. Spotify wins a tie."""
    try:
        problem = ask_windows(_ask_player(method))
    except Exception as error:  # an old Windows without this; the keyboard's media keys always exist
        print(f"I use the media keys, because Windows said: {error}", flush=True)
        api.press({"Next": "next", "Previous": "previous"}.get(method, "play"))
        problem = ""
    return Reply(problem) if problem else Reply(words, important=False)


async def _spotify_song() -> str:
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

    for session in (await Manager.request_async()).get_sessions():
        if "spotify" in session.source_app_user_model_id.lower() and int(session.get_playback_info().playback_status) == PLAYING:
            song = await session.try_get_media_properties_async()
            return f"{song.artist} - {song.title}"
    return ""


def now_playing() -> str:
    """The song that Spotify is playing, or nothing."""
    try:
        return ask_windows(_spotify_song())
    except Exception as error:
        print(f"I can't see what Spotify is playing: {error}", flush=True)
        return ""


async def _any_song() -> str:
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

    sessions = sorted((await Manager.request_async()).get_sessions(), key=lambda s: "spotify" not in s.source_app_user_model_id.lower())
    for session in sessions:
        if int(session.get_playback_info().playback_status) == PLAYING:
            song = await session.try_get_media_properties_async()
            if song.title:
                return f"{song.title} by {song.artist}" if song.artist else song.title
    return ""


def song_now() -> str:
    """What is playing in any player, as "Song by Artist". Empty if nothing is."""
    try:
        return ask_windows(_any_song())
    except Exception as error:
        print(f"I can't see what is playing: {error}", flush=True)
        return ""


def running() -> bool:
    return any(w.program == "spotify" for w in api.windows())


def play_last(seconds: float) -> bool:
    """Play what was on last, waiting for the app to start up. False if it stays quiet."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if now_playing():
            return True
        media("Play", "")
        time.sleep(1)
    return False


def play_track(track: str, seconds: float) -> bool:
    """Spotify opens the song itself from its link."""
    try:
        open_path(track)
    except OSError:
        return False
    return True


DESKTOP = {"slotSwitchDesktopNext": ("ctrl", "win", "right"), "slotSwitchDesktopPrevious": ("ctrl", "win", "left"), "slotToggleShowDesktop": ("win", "d")}


def desktop(slot: str, words: str) -> Reply:
    api.press(*DESKTOP[slot])
    return Reply(words, important=False)


def close_all() -> int:
    """Ask every window to close, except his own. An app with unsaved work still asks about it."""
    count = 0
    for found in api.windows():
        if not found.title.startswith("Jarvis") and api.user32.PostMessageW(found.handle, api.WM_CLOSE, 0, 0):
            count += 1
    return count


def window(action: str, side: str, app, name: str) -> Reply:
    action = side or ("fullscreen" if action == "full" else action)
    if app and not switch_to(app.path.stem, app.wm_class):
        return Reply(f"{name.capitalize()} has no open window.")
    front = api.active()
    if not front or (app and not matches(front, app.path.stem, app.wm_class)):  # never act on another window
        return Reply("There is no window to do that with.")
    if action == "close":
        worked, words = api.user32.PostMessageW(front.handle, api.WM_CLOSE, 0, 0), "Closed {}."
    elif action in ("minimize", "maximize"):
        api.user32.ShowWindow(front.handle, api.SW_MINIMIZE if action == "minimize" else api.SW_MAXIMIZE)
        worked, words = True, f"{action.capitalize()}d {{}}."
    elif action == "fullscreen":
        api.press("f11")
        worked, words = True, "Pressed the full screen key for {}."
    else:
        worked, words = api.fill_half(front.handle, action == "right"), f"Moved {{}} to the {action}."
    return Reply(words.format(name), important=False) if worked else Reply("Windows didn't let me do that.")


def press_discord(action: str, undo: bool) -> Reply:
    """Discord's own keys only work in its window, so go there for a moment and come back."""
    before = api.active()
    found = next((w for w in api.windows() if w.program in ("discord", "discordptb", "discordcanary", "vesktop")), None)
    if not found:
        return Reply("I can't find Discord's window. Open Discord first.")
    if not api.bring_to_front(found.handle):
        return Reply("Windows didn't let me go to Discord.")
    time.sleep(0.15)
    api.press("ctrl", "shift", "m" if action == "toggleMute" else "d")
    time.sleep(0.1)
    if before and before.handle != found.handle:
        api.bring_to_front(before.handle)
    word, done = ("mute", "muted") if action == "toggleMute" else ("deafen", "deafened")
    was, now = (f"un{done}", done) if undo else (done, f"un{done}")
    return Reply(f"Pressed {word} on Discord. If you were already {was}, you're {now} now.", important=False)
