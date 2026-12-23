"""Volume, music and windows. Each request becomes an action, or None if it is about something else."""

import re
import subprocess
from collections.abc import Callable

from jeepney import DBusAddress, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection

from . import ask
from .apps import App
from .commands import Reply, find_named, normalize
from .captures import capture
from .discord import button
from .hardware import hardware
from .focus import NO_KDE, ask_kwin, switch_to, window_names
from .pc import WINDOWS

TENS = {w: str(10 * n) for n, w in enumerate("zero ten twenty thirty forty fifty sixty seventy eighty ninety".split())} | {
    "a hundred": "100", "one hundred": "100", "hundred": "100", "max": "100", "maximum": "100", "full": "100", "half": "50", "five": "5",
}  # fmt: skip
LEVEL = rf"(?P<level>\d+|{'|'.join(TENS)})(?: percent)?"
SOUND = r"(?:the |my )?(?:volume|sound|audio|music)"
SET = re.compile(rf"^(?:(?:set|turn|put|change) )?{SOUND}(?: (?:up|down))? (?:to |at )?{LEVEL}$")
CHANGE = re.compile(
    rf"^(?:turn |make )?(?:(?:{SOUND}|it) (?P<a>up|down|louder|quieter|lower|higher)|(?P<b>up|down) {SOUND}|(?P<c>louder|quieter))"
    rf"(?: (?:by )?{LEVEL})?(?: a (?:little|bit|little bit|lot))?$"
)
MUTE = re.compile(r"^(?P<un>un ?)?mute (?:the |my )?(?:sound|volume|audio|pc|computer|speakers?|desktop audio)$")
SONG = r"(?: (?:the |my |this )?(?:music|songs?|tracks?|video|spotify|youtube|playback|it|this))"
MEDIA = [
    (re.compile(rf"^(?:pause{SONG}?|stop (?:the |my )?(?:music|song|video|spotify|playback))$"), "Pause", "Paused."),
    (re.compile(rf"^(?:(?:resume|unpause){SONG}?|continue{SONG}|keep playing)$"), "Play", "Playing again."),
    (re.compile(rf"^(?:next (?:song|track|video)|skip{SONG}?|play the next (?:song|track))$"), "Next", "Skipped."),
    (re.compile(r"^(?:(?:play the )?(?:previous|last) (?:song|track)|go back a (?:song|track))$"), "Previous", "Going back a song."),
]
THIS = r"(?:this|it|that|window|(?:this|the|my|current) (?:window|app))"
WINDOW = re.compile(
    r"^(?P<do>close|minimi[sz]e|maximi[sz]e|full ?screen|(?:move|put|snap) (?=.+ (?:left|right)))"
    r" ?(?P<what>.*?)(?: (?:to|on) the)?(?: (?P<side>left|right)(?: (?:half|side))?)?$"
)
DESKTOP = [
    (re.compile(r"^(?:(?:go to |switch to )?(?:the )?next (?:virtual )?desktop)$"), "slotSwitchDesktopNext", "Next desktop."),
    (re.compile(r"^(?:(?:go to |switch to )?(?:the )?(?:previous|last) (?:virtual )?desktop)$"), "slotSwitchDesktopPrevious", "Previous desktop."),
    (re.compile(r"^(?:show (?:me )?(?:the |my )?desktop|minimi[sz]e (?:everything|all(?: windows)?))$"), "slotToggleShowDesktop", "Here is your desktop."),
]


def control(command: str, apps: list[App], aliases: dict[str, list[str]]) -> Callable[[], Reply] | None:
    """The action for this command, not done yet."""
    command = normalize(command)
    if answered := ask.answer(command):
        return answered
    if captured := capture(command):
        return captured
    if pressed := button(command):
        return pressed
    if changed := hardware(command):
        return changed
    if found := SET.match(command):
        return lambda: set_volume(_number(found["level"]))
    if found := CHANGE.match(command):
        up = (found["a"] or found["b"] or found["c"]) in ("up", "louder", "higher")
        step = _number(found["level"]) if found["level"] else 10
        return lambda: change_volume(step if up else -step)
    if found := MUTE.match(command):
        return lambda: mute_sound(not found["un"])
    for pattern, method, words in MEDIA:
        if pattern.match(command):
            return lambda: media(method, words)
    for pattern, slot, words in DESKTOP:
        if pattern.match(command):
            return lambda: desktop(slot, words)
    if found := WINDOW.match(command):
        what, app = found["what"].strip(), None
        if what and not re.fullmatch(THIS, what):
            app, _ = find_named(what, apps, aliases, exact=True)
            if app is None:
                return None
        elif not what and found["do"] == "close":
            return None
        action = found["do"].split()[0].replace("s", "z") if found["do"].startswith(("mini", "maxi")) else found["do"].split()[0]
        return lambda: window(action, found["side"] or "", app, what if app else "this window")
    return None


def _number(level: str) -> int:
    return int(TENS.get(level, level))


def _done(answer: str, words: str) -> Reply:
    return Reply(words, important=False) if answer == "ok" else Reply("I couldn't reach the desktop to do that.")


def desktop(slot: str, words: str) -> Reply:
    return _done(ask_kwin(f"(workspace.{slot}(), 'ok')"), words)


def _pactl(*words: str) -> str:
    return subprocess.run(["pactl", *words], capture_output=True, text=True, check=True, timeout=5, env=None).stdout


def set_volume(level: int) -> Reply:
    level = max(0, min(100, level))
    try:
        _pactl("set-sink-volume", "@DEFAULT_SINK@", f"{level}%")
    except (OSError, subprocess.SubprocessError):
        return Reply("I couldn't change the volume.")
    return Reply(f"Volume {level} percent.", important=False)


def change_volume(step: int) -> Reply:
    try:
        now = re.search(r"(\d+)%", _pactl("get-sink-volume", "@DEFAULT_SINK@"))
    except (OSError, subprocess.SubprocessError):
        now = None
    return set_volume(int(now[1]) + step) if now else Reply("I couldn't change the volume.")


def mute_sound(mute: bool) -> Reply:
    try:
        _pactl("set-sink-mute", "@DEFAULT_SINK@", str(int(mute)))
    except (OSError, subprocess.SubprocessError):
        return Reply("I couldn't mute the sound.")
    return Reply("Sound is off." if mute else "Sound is back on.", important=False)


def media(method: str, words: str) -> Reply:
    """Control the player that is playing, or else the one that is paused. Spotify wins a tie."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            daemon = DBusAddress("/org/freedesktop/DBus", "org.freedesktop.DBus", "org.freedesktop.DBus")
            names = bus.send_and_get_reply(new_method_call(daemon, "ListNames"), timeout=2).body[0]
            players = []
            for name in names:
                if not name.startswith("org.mpris.MediaPlayer2."):
                    continue
                properties = DBusAddress("/org/mpris/MediaPlayer2", name, "org.freedesktop.DBus.Properties")
                question = new_method_call(properties, "Get", "ss", ("org.mpris.MediaPlayer2.Player", "PlaybackStatus"))
                answer = bus.send_and_get_reply(question, timeout=2)
                if answer.header.message_type is not MessageType.error:
                    players.append((answer.body[0][1] == "Playing", answer.body[0][1] == "Paused", "spotify" in name, name))
            if not players:
                return Reply("Nothing is playing.")
            player = DBusAddress("/org/mpris/MediaPlayer2", max(players)[-1], "org.mpris.MediaPlayer2.Player")
            if bus.send_and_get_reply(new_method_call(player, method), timeout=3).header.message_type is MessageType.error:
                return Reply("The player didn't let me do that.")
    except NO_KDE:
        return Reply("I couldn't reach the music player.")
    return Reply(words, important=False)


WINDOW_ACTIONS = {
    "close": ("w.closeWindow()", "Closed {}."),
    "minimize": ("w.minimized = true", "Minimized {}."),
    "maximize": ("w.setMaximize(true, true)", "Maximized {}."),
    "fullscreen": ("w.fullScreen = !w.fullScreen", "Changed full screen for {}."),
    "left": ("workspace.slotWindowQuickTileLeft()", "Moved {} to the left."),
    "right": ("workspace.slotWindowQuickTileRight()", "Moved {} to the right."),
}


def window(action: str, side: str, app: App | None, name: str) -> Reply:
    if side:
        action = side
    elif action == "full":
        action = "fullscreen"
    # Tiling only works on the window in use, so go to the app first.
    if app and not switch_to(app.path.stem, app.wm_class):
        return Reply(f"{name.capitalize()} has no open window.")
    code, words = WINDOW_ACTIONS[action]
    check = "true"
    if app:  # never act on another window that took over in the meantime
        names = window_names(app.path.stem, app.wm_class)
        check = f"[w.desktopFileName, w.resourceClass].some(n => {names}.includes(String(n).toLowerCase()))"
    answer = ask_kwin(f"(() => {{ const w = workspace.activeWindow; if (!w || !w.normalWindow || !({check})) return 'none'; {code}; return 'ok'; }})()")
    if answer == "none":
        return Reply("There is no window to do that with.")
    return _done(answer, words.format(name))


if WINDOWS:
    from .windows.controls import change_volume, desktop, media, mute_sound, set_volume, window  # noqa: F811
