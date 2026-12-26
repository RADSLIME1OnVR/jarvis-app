"""How people really talk: "crank it up", "hop on Discord", "skip this one". Turned into the words his commands know, or done right here."""

import re
import time
from collections.abc import Callable

from . import ask, clipboard, spotify
from .apps import App, normalize
from .commands import OPEN, QUESTION, WAKE, Reply, find_named, text_to_type
from .focus import ask_kwin
from .pc import WINDOWS
from .search import SITES
from .timers import _clock, _number
from .typing import CannotType, press_shortcut

BEFORE = re.compile(r"^(?:(?:yo|hey|ok|okay|alright|so|um|uh|bro|dude|just|please|(?:can|could|will|would) (?:you|u)|go ahead and|i (?:need|want) you to|now)\s+)+")
AFTER = re.compile(r"(?:\s+(?:real quick|quickly|for me|please|bro|dude|if you can|thanks))+$")

IT = r"(?:it|that|this|things|everything|(?:the |my |this )?(?:music|volume|sound|audio|song|game))"
A_BIT = r"(?: (?:some|a (?:bit|little|little bit|lot|tad)|more|some more|(?:way|even) more))?"
FULL = r"(?:all the way(?: up)?|(?:to |at |on )?(?:max|maximum|full(?: blast| volume)?))"
# What people say -> what the commands know.
REWRITES: list[tuple[re.Pattern, str | Callable[[re.Match], str | None]]] = [
    (re.compile(rf"^(?:turn|crank|bump|blast)(?: {IT})?(?: up)? {FULL}$|^max (?:volume|{IT})$|^full (?:volume|blast)$"), "set the volume to 100"),
    (re.compile(rf"^(?:turn|crank|bump)(?: {IT} (?P<a>up|down)| (?P<b>up|down)(?: {IT})?){A_BIT}$"), lambda m: f"turn it {m['a'] or m['b']}"),
    (re.compile(rf"^(?:(?P<up>raise|increase|boost)|lower|decrease|reduce) {IT}{A_BIT}(?: by (?P<by>.+?)(?: percent)?)?$"), lambda m: _by("up" if m["up"] else "down", m["by"])),
    (re.compile(rf"^(?:raise|increase|boost|lower|decrease|reduce) {IT} to (?P<to>.+?)(?: percent)?$"), lambda m: _to(m["to"])),
    (re.compile(r"^(?:(?:set|turn|put|change) )?(?:the |my )?(?:volume|sound|audio|music)(?: (?:up|down))? (?:to |at )?(?P<to>.+?)(?: percent)?$"), lambda m: _to(m["to"])),
    (re.compile(r"^(?:(?:it|that|this|the (?:music|sound|volume|game|song))(?: s| is)?|thats|its) (?:(?:way|a bit|a little|kinda|still|just|much) )*too (?P<how>loud|quiet|low)$"), lambda m: _by("down" if m["how"] == "loud" else "up", "15")),
    (re.compile(r"^(?P<un>un ?)?mute(?: (?:it|that|this|everything|all|the (?:game|music|video)))?$"), lambda m: f"{'un' if m['un'] else ''}mute the sound"),
    (re.compile(r"^(?:(?:turn|shut|switch) off (?:the |my )?(?:music|song|tunes)|(?:turn|shut|switch) (?:the |my )?(?:music|song|tunes) off|stop playing(?: (?:the |my )?(?:music|songs?))?|no more music|(?:kill|cut) the (?:music|song))$"), "pause"),
    (re.compile(r"^(?:play|resume|unpause|press play|hit play)$"), "resume"),
    (re.compile(r"^(?:next(?: one)?|skip (?:(?:this|that|the) )?(?:one|song|track)|(?:play )?(?:the )?next one|(?:play|put on) (?:something|another song|a different song)(?: else)?)$"), "next song"),
    (re.compile(r"^(?:(?:ugh|man|god) )?(?:(?:this|that) song (?:sucks|is (?:bad|trash|terrible|awful|annoying|boring|ass))|i (?:hate|don t like|do not like|m (?:sick|tired) of) (?:this|that) song|not this (?:song|one)(?: again)?)$"), "next song"),
    (re.compile(r"^(?:previous|go back one(?: song)?|(?:go back to|play) the (?:last|previous) (?:one|song|track))$"), "previous song"),
    (re.compile(r"^(?:put on|throw on) (?:some )(?P<what>.+)$"), lambda m: None if re.fullmatch(r"music|tunes|songs", m["what"]) else f"play {m['what']}"),
]
OPENS = re.compile(r"^(?:hop (?:back )?on(?:to)?|get (?:back )?on(?:to)?|go (?:back )?(?:on(?:to)?|to)|(?:pull|bring|fire|boot|load|start) up|take me (?:back )?to|get me on(?:to)?|jump (?:back )?on(?:to)?) (?P<name>.+)$")
CLOSES = re.compile(r"^(?:quit|exit|kill|end|shut down|shut|get rid of|get off(?: of)?|close out(?: of)?|get out of|force (?:quit|close)|close down) (?P<name>.+)$")
MAY_GO_ON = re.compile(r"^(?:play|next|mute|unmute|previous|pause|resume|copy|undo|redo|(?:go )?(?:back|forward)|time|what (?:time|day|date) .*|.*\bthe time|what s (?:on|playing)|copy .+|say (?:that|it))$")  # "what time is it" may go on with "in Tokyo"


def _by(way: str, much: str | None) -> str | None:
    number = _number(much) if much else 10
    return None if number is None else f"turn it {way} by {int(number)}"


def _to(level: str) -> str | None:
    number = _number(level)
    return None if number is None else f"set the volume to {int(number)}"


def plain(text: str, apps: list[App], aliases: dict[str, list[str]], bare: bool = True) -> str:
    """The same request in words his commands know. Anything else comes back exactly as it was.

    With bare=False, only the name of an app doesn't open it: "Terraria" can be the answer to a question.
    """
    if text_to_type(text):
        return text
    whole = normalize(WAKE.sub("", text.strip(), count=1))
    command = AFTER.sub("", BEFORE.sub("", whole))
    for pattern, words in REWRITES:
        if found := pattern.match(command):
            new = words if isinstance(words, str) else words(found)
            if new:
                return new

    def known(name: str) -> bool:
        return bool(find_named(name, apps, aliases, exact=True)[0])

    if (found := CLOSES.match(command)) and known(found["name"]):
        return f"close {found['name']}"
    if (found := OPENS.match(command)) and (known(found["name"]) or found["name"] in SITES):
        return f"open {found['name']}"
    if bare and (known(command) or command in SITES):
        return f"open {command}"
    if command != whole and (is_about(command) or (not QUESTION.match(command) and (opened := OPEN.match(command)) and known(opened[1]))):
        return command
    return text


JOIN = re.compile(r"\s*(?:,\s*(?:and\s+)?(?:then\s+)?|\band then\b|\band\b|\bthen\b)\s*", re.IGNORECASE)
LEAVE_WHOLE = re.compile(r"\b(?:type|write|say|send|tell|message|search|look|google|remember|remind|click|tap|if|when|because|but|everything|restart|reboot|shut ?down|pc|computer)\b", re.IGNORECASE)


def in_parts(text: str, apps: list[App], aliases: dict[str, list[str]], instant: Callable[[str], bool]) -> list[str]:
    """ "Pause the music and close Discord" as two requests. Empty unless every part is one he can do right away."""
    said = WAKE.sub("", text.strip(), count=1).strip(" .!?")
    if LEAVE_WHOLE.search(said) or text_to_type(text) or find_named(OPEN.sub(r"\1", normalize(said)), apps, aliases, exact=True)[0]:
        return []
    parts, closing = [], False
    for piece in filter(None, JOIN.split(said)):
        name = normalize(piece)
        if name.startswith("go ") and parts and (opened := OPEN.match(parts[-1])) and find_named(opened[1], apps, aliases)[0]:
            return []  # "open Firefox and go to YouTube" is one thing
        if parts and find_named(name, apps, aliases, exact=True)[0]:  # "close Discord and Steam"
            piece = f"{'close' if closing else 'open'} {name}"
        piece = normalize(plain(piece, apps, aliases))
        closing = piece.startswith("close ")
        parts.append(piece)
    return parts if len(parts) > 1 and all(map(instant, parts)) else []


# ---- the keys everybody knows

PAGE = r"(?: (?:the|this|that|my|a) (?:page|tab|site|website|browser))?"
SHORTCUTS = [
    (re.compile(r"^(?:open |make )?(?:a |another )?new tab$"), "ctrl+t", "New tab."),
    (re.compile(r"^close (?:this |the |that |my )?(?:current )?tab$"), "ctrl+w", "Closed the tab."),
    (re.compile(r"^(?:re ?open|restore|bring back|undo closing) (?:the |that |my )?(?:last |closed )*tab$"), "ctrl+shift+t", "There it is again."),
    (re.compile(r"^(?:(?:go to |switch to )?(?:the )?next tab)$"), "ctrl+tab", "Next tab."),
    (re.compile(r"^(?:(?:go to |switch to )?(?:the )?(?:previous|last) tab|go back a tab)$"), "ctrl+shift+tab", "Previous tab."),
    (re.compile(rf"^(?:refresh|reload)(?: it|{PAGE})?$"), "f5", "Refreshed."),
    (re.compile(r"^(?:go )?back(?: (?:a|one) page| to the (?:last|previous) page)?$"), "alt+left", "Back."),
    (re.compile(r"^(?:go )?forward(?: (?:a|one) page)?$"), "alt+right", "Forward."),
    (re.compile(r"^undo(?: (?:it|that|this))?$"), "ctrl+z", "Undone."),
    (re.compile(r"^redo(?: (?:it|that|this))?$"), "ctrl+y" if WINDOWS else "ctrl+shift+z", "Done again."),
    (re.compile(r"^select (?:all|everything|all of (?:it|this))$"), "ctrl+a", "Selected everything."),
    (re.compile(r"^copy (?:this|it|the selection|what i selected)$"), "ctrl+c", "Copied."),
    (re.compile(r"^save (?:the|this|my) (?:file|document|work|project)$"), "ctrl+s", "Pressed save."),
    (re.compile(r"^zoom in(?: a (?:bit|little))?$"), "ctrl+=", "Zoomed in."),
    (re.compile(r"^zoom out(?: a (?:bit|little))?$"), "ctrl+-", "Zoomed out."),
    (re.compile(r"^(?:alt tab|(?:switch|go) back to (?:the )?(?:last|previous|other) (?:window|app)|(?:switch|swap) (?:the )?windows?)$"), "alt+tab", "Switched."),
]  # fmt: skip


# ---- little questions that need no brain

TIME = re.compile(r"^(?:what time is it|what(?: is| s|s) (?:the )?time|what(?: is| s|s) the time|(?:do you |you )?(?:know|got) (?:what time it is|the time)|tell me (?:the time|what time it is)|time)(?: right now| now)?$|^time check$")
DATE = re.compile(r"^(?:what(?: is| s|s) (?:the (?:date|day)|today)(?: today)?|what(?: is| s|s) today s date|what (?:day|date) is it(?: today)?|what day is today|what(?: is| s|s) today s day)$")
AGAIN = re.compile(r"^(?:(?:can you )?(?:say|repeat) (?:that|it)(?: again)?|say again|repeat(?: yourself)?|what did you (?:just )?say|come again|i did(?: not|n t|nt) (?:hear|catch|get) (?:that|you)|one more time)$")
SONG = re.compile(
    r"^(?:what|which)(?: is| s|s)?(?: the name of)?(?: (?:this|that|the))? (?:song|music|track)(?: (?:is )?(?:this|that|it|playing|on|called|name))*(?: right now| now)?$"
    r"|^what(?: is| s|s) (?:playing|this song|this track|on(?: spotify)?)(?: right now| now| on spotify)?$|^who(?: is singing| sings| s singing|s singing| made| plays) (?:this|that)(?: song| one)?$|^name (?:of )?(?:this|that) song$"
)
FROM_THE_TOP = re.compile(r"^(?:play (?:this|that|it)(?: song| one)? again|(?:restart|replay) (?:this|that|the|it)(?: song| track| one)?|start (?:this|that|the) song (?:over|again)|play (?:this|that|it|the song) from the (?:top|start|beginning)|run it back)$")
MUSIC = re.compile(r"^(?:play|put on|throw on|start|turn on|i (?:want|wanna|would like|d like)(?: to)? (?:listen to|hear))(?: (?:some|my|the|any|a bit of))? (?:music|tunes|songs)$")
ALL_APPS = re.compile(r"^(?:close|quit|exit) (?:everything|all|(?:all )?(?:of )?(?:my |the )?(?:apps|windows|programs|open (?:apps|windows))|all of them)$")


def is_about(command: str) -> bool:
    """Whether this is one of the requests done right here."""
    return bool(
        any(pattern.match(command) for pattern, *_ in SHORTCUTS)
        or any(p.match(command) for p in (TIME, DATE, AGAIN, SONG, FROM_THE_TOP, MUSIC, ALL_APPS))
    )  # fmt: skip


def is_finished(command: str) -> bool:
    """Whether he can act without waiting for more words."""
    return is_about(command) and not MAY_GO_ON.match(command)


def _press(shortcut: str, words: str) -> Reply:
    try:
        press_shortcut(shortcut)
    except CannotType as error:
        return Reply(str(error))
    return Reply(words, important=False)


def _close_all() -> Reply:
    if WINDOWS:
        from .windows.controls import close_all

        count = close_all()
    else:
        # Asks each window to close, so an app with unsaved work still asks about it. Not Jarvis' own window.
        answer = ask_kwin(
            "(() => { let n = 0; for (const w of Array.from(workspace.stackingOrder)) { if (w.normalWindow && w.closeable && !w.skipTaskbar "
            "&& !/jarvis/i.test(String(w.desktopFileName) + String(w.resourceClass))) { n++; w.closeWindow(); } } return n; })()"
        )
        count = int(answer) if answer.isdigit() else -1
    if count < 0:
        return Reply("I couldn't reach the desktop to do that.")
    return Reply(f"Closed {count} window{'' if count == 1 else 's'}. An app with unsaved work may still ask you about it." if count else "Nothing was open.")


def play_music(start_spotify: Callable[[], str]) -> Reply:
    from .controls import media

    reply = media("Play", "Playing.")
    if reply.text != "Nothing is playing.":
        return reply
    answer = start_spotify()
    return Reply(answer, important=answer != "Playing.")  # the music says enough


def handle_casual(command: str, start_spotify: Callable[[], str]) -> Reply | None:
    now = time.localtime()
    if TIME.match(command):
        from datetime import datetime

        return Reply(f"It's {_clock(datetime.now())}.", chat=True)
    if DATE.match(command):
        return Reply(f"It's {time.strftime('%A, %B', now)} {now.tm_mday}.", chat=True)
    if AGAIN.match(command):
        return Reply(clipboard.last_answer or "I haven't said anything yet.", chat=True)
    if SONG.match(command):
        song = spotify.song_now()
        return Reply(f"That's {song}." if song else "I don't see any music playing.", chat=True)
    if FROM_THE_TOP.match(command):
        from .controls import media

        return media("Previous", "From the top.")
    if MUSIC.match(command):
        return play_music(start_spotify)
    if ALL_APPS.match(command):
        return ask.first("Should I close every window?", _close_all, "OK, everything stays open.")
    for pattern, shortcut, words in SHORTCUTS:
        if pattern.match(command):
            return _press(shortcut, words)
    return None


# ---- for the brain, when somebody says it in a way nobody thought of

# Only then he is told to act instead of talk, because otherwise he says "I'll pause it" and does nothing.
HINT = re.compile(
    r"\bcan(?: ?not|'?t) (?:even |really |barely )?hear (?:the |my |this |it|any|a )|\b(?:music|song|sound|game|video|volume|it|this)\b.*\b(?:too|so|super|really) (?:loud|quiet)\b|\bhurt(?:s|ing)? my ears\b"
    r"|\b(?:screen|monitor|it|this)\b.*\b(?:(?:too|so|super|really) (?:bright|dark)|(?:burn|hurt|blind)\w* (?:my eyes|me))\b|\bcan(?: ?not|'?t) see (?:my |the )?screen\b"
    r"|\b(?:make|get) (?:the |this |my )?(?:music|song|sound|volume|screen|window|app)\b|\b(?:music|song|volume|sound)\b.*\b(?:stop|pause|off|sucks?|down|up)\b"
    r"|\b(?:hate|sick of|tired of|don'?t like) this song\b|\bget (?:it |that |this )?(?:rid of|out of (?:my|the) way)|\b(?:window|app) (?:out of|away)\b",
    re.IGNORECASE,
)


def is_hint(text: str) -> bool:
    """ "I can't hear the game" is a wish for more volume."""
    return bool(HINT.search(text)) and not re.match(r"\W*(?:what|why|who|when|where|which|how|is|are|do|does|did|should)\b", text, re.IGNORECASE)


ACTIONS = {
    "volume_up": "turn it up by 15", "volume_down": "turn it down by 15", "mute": "mute the sound", "unmute": "unmute the sound",
    "pause_music": "pause", "resume_music": "resume", "next_song": "next song", "previous_song": "previous song",
    "minimize_window": "minimize this", "maximize_window": "maximize this", "full_screen": "full screen this window", "show_desktop": "show desktop",
    "screenshot": "take a screenshot", "screen_brighter": "make the screen brighter", "screen_darker": "make the screen darker",
}  # fmt: skip
