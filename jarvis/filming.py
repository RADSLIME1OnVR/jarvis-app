"""Help with videos: start and stop OBS, write down the good moments while it records, and think of titles."""

import re
import time
from pathlib import Path

from . import ask, captures, games, obs
from .commands import Reply
from .history import note_error

MARK = re.compile(r"^(?:(?:mark|remember|bookmark|save) (?:that|this)(?: (?:moment|part|one|spot))?|(?:mark|bookmark) (?:the |a )?(?:moment|spot|part)|(?:lol |haha |ok |okay |oh |man |dude |bro |wow |yo )*(?:that|this|it) (?:was|is) (?:so |really |actually |pretty |super |too |very )*(?:funny|hilarious|insane|crazy|awesome|epic|sick|scary|amazing|cool|clean|good|great|wild|nuts|clutch)(?: (?:lol|haha|man|dude|bro))?|good (?:moment|clip|part))$")
MARK_AS = re.compile(r"^(?:mark|bookmark|remember) (?:that|this)(?: (?:moment|part))? (?:as|for) (?P<what>.{2,80})$")
OBS_START = re.compile(r"^(?:start|begin) recording (?:in|with|on|using) obs$|^(?:open|start) obs and (?:start |begin )?record(?:ing)?$|^(?:tell|make|let|get) obs (?:to )?(?:start )?record(?:ing)?$")
MOMENTS = re.compile(r"^(?:what (?:are|were) (?:my |the )?(?:good |best |marked )?(?:moments|marks)|(?:show|read|list|tell)(?: me)? (?:my |the )?(?:good |best |marked )?(?:moments|marks)(?: (?:of|from) (?:my |the )?(?:last )?(?:recording|video))?|which moments did i mark)$")
TITLES = re.compile(r"^(?:(?:can|could) you )?(?:(?:give me|think of|come up with|suggest|help me with|make|write|i need|got) (?:me )?(?:a |an |some |any |the |my )?(?:few |good |better |funny |youtube |video |clip |catchy )*(?:titles?|title ideas?|names?) for (?:my |this |the |a )?(?:new |last |latest )*(?:video|clip|recording|youtube video|short|stream)|(?:some )?(?:titles?|title ideas?) for (?:my |this |a )?(?:new |last )*(?:video|clip|recording|short|stream)|what should i (?:call|name|title) (?:my |this |the )?(?:new |last )*(?:video|clip|recording|short|stream)|(?:give me |i need )?(?:a |some )?(?:video |youtube )?title ideas?)(?: (?:about|of|where|with) (?P<about>.+))?$")
EARLIER = 4.0  # seconds between something happening and the user saying so
WAITS = 25  # seconds OBS may take to open
FORM = {"type": "object", "properties": {"titles": {"type": "array", "items": {"type": "string", "maxLength": 80}, "minItems": 3, "maxItems": 3}}, "required": ["titles"]}

_now: dict = {}  # the recording that is on, or the last one: started, game, marks, on, file


def running() -> bool:
    return bool(_now.get("on"))


def just_mark(command: str) -> str:
    """The whole command, if somebody says "that was funny" without his name while recording."""
    return "Jarvis, mark that as " + command if running() and MARK.match(command) else ""


def _begin() -> None:
    global _now
    _now = {"on": True, "started": time.monotonic(), "game": games.now() or "", "marks": [], "file": ""}


def _time(seconds: float) -> str:
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes // 60}:{minutes % 60:02}:{seconds:02}" if minutes >= 60 else f"{minutes}:{seconds:02}"


def _finish(file: str) -> str:
    """Write the moments next to the video, and say where."""
    _now["on"], _now["file"] = False, file
    marks = _now["marks"]
    if not marks:
        return ""
    count = f"{len(marks)} moment{'s' * (len(marks) != 1)}"
    if not file or not Path(file).parent.is_dir():
        return f" You marked {count}. Say: what were my moments."
    notes = Path(file).with_name(f"{Path(file).stem} moments.txt")
    notes.write_text("".join(f"{_time(at)} {what}\n" for at, what in marks), encoding="utf-8")
    return f" The {count} you marked {'is' if len(marks) == 1 else 'are'} in {notes.name}, next to the video."


# ---- OBS


def _record(connection: obs.Obs) -> Reply:
    if connection.ask("GetRecordStatus").get("outputActive"):
        if not running():
            _begin()
        return Reply("OBS is already recording. Say that was funny when something good happens, and I mark it.")
    connection.ask("StartRecord")
    time.sleep(0.4)  # it says yes before it has really started
    if not connection.ask("GetRecordStatus").get("outputActive"):
        return Reply("OBS didn't start the recording. Its window shows why.")
    _begin()
    return Reply("OBS is recording. Say that was funny when something good happens, and I mark it.")


def _open_and_record() -> Reply:
    try:
        obs.open_it()
        with obs.reach(WAITS) as connection:
            for _ in range(20):  # it answers a bit before it is ready
                try:
                    return _record(connection)
                except obs.NoObs as error:
                    last = error
                    time.sleep(0.5)
            raise last
    except (obs.NoObs, OSError) as error:
        note_error("starting OBS", error)
        return Reply("I opened OBS, but I can't reach it. Look if its window is asking you something.")


def start_obs() -> Reply:
    try:
        with obs.Obs() as connection:
            return _record(connection)
    except obs.NoObs as error:
        problem = str(error)
    allowed = obs.settings().get("server_enabled")
    if obs.is_open():
        if allowed:
            return Reply(f"OBS is open, but I couldn't get it to record: {problem}.")
        return Reply("OBS is open, but it doesn't listen to other programs. Close OBS and ask me again, or turn on the WebSocket server in its Tools menu.")
    if not obs.was_set_up():
        return Reply("Open OBS once first and answer its questions, then I can start it for you.")
    if allowed:
        return _open_and_record()

    def allow() -> Reply:
        try:
            obs.turn_on_server()
        except OSError:
            return Reply("I couldn't change the OBS settings.")
        return _open_and_record()

    return ask.first("OBS doesn't listen to other programs yet. Should I turn on its WebSocket server, with a password, and start recording?", allow, "OK, I'll leave OBS alone.")


def _stop() -> Reply | None:
    try:
        with obs.Obs(1) as connection:
            if connection.ask("GetRecordStatus").get("outputActive"):
                file = str(connection.ask("StopRecord").get("outputPath", ""))
                if not _now:
                    _begin()
                return Reply("OBS stopped recording." + _finish(file))
    except obs.NoObs:
        pass
    return None


def _start_other(command: str) -> Reply | None:
    """The small recorder that Jarvis always had."""
    if not (action := captures.capture(command)):
        return None
    reply = action()
    if reply.text.startswith("Recording"):
        _begin()
    return reply


def _stop_other() -> Reply | None:
    if not running():
        return None
    file = captures._recording() if not captures.WINDOWS else None
    reply = captures.stop()
    _now["on"] = False
    if reply.text.startswith("Saved"):
        return Reply(reply.text + _finish(str(file[1]) if file else ""))
    return reply


# ---- titles


def titles(command: str, brain) -> Reply:
    if brain is None:
        return Reply("I need my brain for titles. Set it up on the Brain page of my app.")
    about = TITLES.match(command)["about"] or ""
    game = _now.get("game") or games.now() or ""
    marks = "; ".join(what for _, what in _now.get("marks", [])[:12])
    if not (about or game or marks):
        return Reply("Tell me what it's about, like: title ideas for my video about a boss fight.", chat=True)
    known = "\n".join(line for line, there in ((f"Game: {game}", game), (f"About: {about}", about), (f"What the player said at the good moments: {marks}", marks)) if there)
    messages = [
        {"role": "system", "content": "You think of titles for a gaming video on YouTube. Short, fun and honest: only use what you are told, and never promise something that isn't in the video. Family friendly, no hashtags, no emojis, not all in capitals."},
        {"role": "user", "content": f"{known}\n\nWrite three different titles of at most ten words."},
    ]
    answer = brain._chat(messages, options={"temperature": 0.8, "num_predict": 200}, format=FORM).get("content") or ""
    found = [t.strip() for t in re.findall(r'"((?:[^"\\]|\\.){6,90})"', answer.partition("[")[2])][:3]
    if not found:
        return Reply("I couldn't think of a good one. Tell me a bit about the video and ask again.", chat=True)
    return Reply(" ".join(f"{n}: {t.rstrip('.')}." if t[-1] not in "!?" else f"{n}: {t}" for n, t in zip(("One", "Two", "Three"), found)), chat=True)


def handle(command: str, said: str) -> Reply | None:
    if running() and ((named := MARK_AS.match(command)) or MARK.match(command)):
        at = max(0.0, time.monotonic() - _now["started"] - EARLIER)
        what = named["what"] if named else command if not re.match(r"(?:mark|remember|bookmark|save|good)\b", command) else "good moment"
        _now["marks"].append((at, what))
        return Reply(f"Marked at {_time(at)}.", important=False)
    if MOMENTS.match(command):
        if not _now.get("marks"):
            return Reply("You haven't marked any moments. While I record, say that was funny, and I write down when.", chat=True)
        return Reply(" ".join(f"{_time(at)}, {what}." for at, what in _now["marks"][-8:]), chat=True)
    if OBS_START.match(command):
        return start_obs() if obs.installed() else Reply("I couldn't find OBS on this PC.")
    if captures.START.match(command):
        return start_obs() if obs.installed() else _start_other(command)
    if captures.STOP.match(command):
        return _stop() or _stop_other()
    return None
