"""Timers, alarms and reminders. They are kept in a file, so they survive a restart."""

import json
import re
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta

import numpy as np

from .apps import normalize
from .commands import WAKE, Reply, strip_wake_word
from .history import note_error
from .pc import STATE_HOME, WINDOWS, replace

FILE = STATE_HOME / "jarvis" / "timers.json"
LOOK_EVERY = 5  # seconds; also notices timers from "jarvis do", and a PC that slept
LATE = 90  # seconds after which he says that he is late
LONGEST = 366 * 86_400
RATE = 22_050
ASKED_FOR = 45  # seconds in which "five minutes" answers "For how long?"
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()

ONES = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: n * 10 for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86_400}
_UNIT = r"(?P<unit>second|sec|minute|min|hour|hr|day)s?"

_POLITE = re.compile(r"^(?:please |can you |could you |will you |would you |i want you to |i need you to |go ahead and )+|(?: please| for me| thanks| thank you)+$")
_NEW = r"(?:set|start|make|create|put on|put|give me|begin|run|add|i need|i want|set up)(?: me)?"
TIMER = [
    re.compile(rf"^(?:{_NEW} )?(?:an? |the |another |my )?(?:new )?(?:(?P<name>.+?) )??timer (?:(?:for|to|of|on|at) |(?=\d|an? (?:hour|minute)))(?P<long>.+?)(?: (?:for|called|named) (?P<called>.+))?$"),
    re.compile(rf"^(?:{_NEW} )?(?:an? |the |another |my )?(?P<long>.+?) (?P<name>)timer(?: (?:for|called|named) (?P<called>.+))?$"),
]
BARE_TIMER = re.compile(rf"^{_NEW} (?:an? |the |another |my )?(?:new )?(?:(?P<name>.+?) )??timer$")
ALARM = re.compile(rf"^(?:(?:{_NEW} )?(?:an? |the |another |my )?(?:new )?alarm(?: clock)?(?: (?:for|to|at))?|wake me(?: up)?) (?P<when>.+)$")
BARE_ALARM = re.compile(rf"^(?:{_NEW} (?:an? |the |another |my )?(?:new )?alarm|wake me up)$")
REMIND = re.compile(r"^(?:(?:set|make|create|add) (?:me )?a reminder|remind me)(?: (?P<rest>.+))?$")
KIND = r"(?P<kind>timer|alarm|reminder)s?"
LEFT = re.compile(rf"^(?:how (?:much time|much longer|long|many (?:minutes|seconds|hours))(?: (?:is|do i have|have i got|are))?(?: (?:left|remaining|still))?(?: (?:on|for|in|until|till|does))?(?: (?:the|my))?(?: (?P<name>.+?))??(?: {KIND})?(?: (?:have |has )?(?:left|remaining|to go|goes off|rings))?)$")
LIST = re.compile(rf"^(?:(?:what|which|how many)(?: is| are| s)?(?: my| the)? {KIND}(?: (?:do i have|have i(?: got| set)?|are (?:running|on|set|there|left)|i have|did i set))?(?: (?:set|running|on))?|(?:list|show|check|read)(?: me)?(?: all)?(?: my| the)? {KIND.replace('kind', 'other')}|do i have (?:any|an|a) {KIND.replace('kind', 'third')}(?: (?:set|running|on))?|when (?:is|does) (?:my|the) {KIND.replace('kind', 'fourth')}(?: (?:ring|go off))?)$")
CANCEL = re.compile(rf"^(?:cancel|stop|delete|remove|clear|turn off|end|forget|kill|dismiss)(?P<all> all| every)?(?: of)?(?: my| the| that| this)?(?: (?P<name>.+?))??(?: {KIND})(?: (?:for|to|at|about|called) (?P<about>.+))?$")
MORE = re.compile(rf"^(?:add|give me) (?P<long>.+?)(?: more)?(?: (?:to|on) (?:my |the )?(?:(?P<name>.+?) )??timer)$")


# ---- understanding how long and when


def _number(words: str) -> float | None:
    if re.fullmatch(r"\d+", words):
        return int(words)
    if found := re.fullmatch(r"(\d+) (\d)", words):  # "1.5" has lost its dot
        return float(f"{found[1]}.{found[2]}")
    if words in ("a", "an"):
        return 1
    total = 0
    for word in words.split():
        if word in ONES:
            total += ONES[word]
        elif word in TENS:
            total += TENS[word]
        else:
            return None
    return total if words else None


def duration(words: str) -> float | None:
    """The seconds in "an hour and a half" or "5 minutes and 30 seconds". None if there is anything else in it."""
    words = re.sub(r"\b(?:about|like|around|exactly|just|another|more)\b ?", "", words.strip()).strip()
    words = re.sub(r"\b(?:a )?half an? (hour|minute)\b", lambda m: "30 " + {"hour": "minutes", "minute": "seconds"}[m[1]], words)
    words = re.sub(r"\ba? ?quarter of an hour\b", "15 minutes", words)
    words = re.sub(r"\bthree quarters of an hour\b", "45 minutes", words)
    total, place = 0.0, 0
    while place < len(words):
        found = re.compile(rf"(?:and )?(?P<number>(?:[\w]+ ?){{1,3}}?)(?P<half> and a half)? ?\b{_UNIT}\b(?P<late> and a half)? ?").match(words, place)
        if not found or (number := _number(found["number"].strip())) is None:
            return None
        total += (number + (0.5 if found["half"] or found["late"] else 0)) * UNITS[found["unit"]]
        place = found.end()
    return total or None


_HOUR = r"(?P<hour>\d{1,2}|" + "|".join(list(ONES)[1:13]) + ")"
_MINUTE = r"(?P<minute>[0-5]\d|(?:oh |o )?(?:" + "|".join(list(ONES)[1:10]) + r")|(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)|(?:twenty|thirty|forty|fifty)(?: (?:" + "|".join(list(ONES)[1:10]) + "))?)"
CLOCK = re.compile(rf"^(?:(?P<past>half|quarter|a quarter|\w+(?: minutes)?) (?P<side>past|after|to|till|before) )?{_HOUR}(?: {_MINUTE})?(?: ?o ?clock)?(?: ?(?P<half>[ap]) ?m)?$")
_DAY = re.compile(rf"\b(?:(?P<soon>today|tonight|tomorrow)|(?:on |next |this )?(?P<day>{'|'.join(DAYS)})|every ?(?P<every>day|weekday|morning|evening|night|{'|'.join(DAYS)})s?)\b")
_PART = re.compile(r"\b(?:in the |at |this )?(?P<part>morning|afternoon|evening|night)\b")


def when(words: str, now: datetime | None = None) -> tuple[datetime, str] | None:
    """The moment in "in ten minutes", "at 7 30 pm" or "tomorrow at 8", and how it repeats. None if there is anything else in it."""
    now, words = now or datetime.now(), words.strip()
    if (after := re.match(r"^(?:in|after) (?P<long>.+?)(?: from now)?$", words)) and (seconds := duration(after["long"])):
        return now + timedelta(seconds=seconds), ""
    if (after := re.match(r"^(?P<long>.+) from now$", words)) and (seconds := duration(after["long"])):
        return now + timedelta(seconds=seconds), ""
    day = _DAY.search(words)
    rest = _DAY.sub(" ", words, count=1) if day else words
    part = _PART.search(rest)
    rest = _PART.sub(" ", rest, count=1) if part else rest
    rest = " ".join(re.sub(r"\b(?:at|for|on|by)\b", " ", rest).split())
    every = (day and day["every"]) or ""
    half = part["part"] if part else {"tonight": "night"}.get((day and day["soon"]) or "", every if every in ("morning", "evening", "night") else "")
    repeat = "day" if every in ("day", "morning", "evening", "night") else every
    if rest in ("noon", "midday", "midnight"):
        hour, minute, sure = 0 if rest == "midnight" else 12, 0, True
    elif not rest and (day or part):  # "remind me tomorrow"
        hour, minute, sure = {"afternoon": 14, "evening": 19, "night": 20}.get(half, 9), 0, True
    elif found := CLOCK.match(rest):
        hour, minute = int(_number(found["hour"])), int(_number(re.sub(r"^o(?:h)? ", "", found["minute"] or "zero")) or 0)
        if found["past"]:
            off = {"half": 30, "quarter": 15, "a quarter": 15}.get(found["past"]) or _number(found["past"].removesuffix(" minutes"))
            if not off or off > 59 or found["minute"] or (found["past"] == "half" and found["side"] not in ("past", "after")):
                return None
            hour, minute = (hour, int(off)) if found["side"] in ("past", "after") else ((hour - 1) or 12, 60 - int(off))
        if hour > 23 or minute > 59:
            return None
        sure = hour > 12 or hour == 0 or bool(found["half"]) or bool(half)
        if found["half"] and hour > 12:
            return None
        late = found["half"] == "p" or (not found["half"] and half in ("afternoon", "evening", "night"))
        if hour <= 12 and sure and (found["half"] or half):
            hour = hour % 12 + (12 if late and not (half == "night" and hour == 12) else 0)
    else:
        return None
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    choices = [start + timedelta(hours=hour, minutes=minute)]
    named = (day and day["day"]) or (every if every in DAYS else "")
    if not sure:  # the user didn't say morning or evening
        if named or (day and day["soon"] == "tomorrow") or every:
            choices = [start + timedelta(hours=hour % 12 + (12 if hour % 12 < 6 else 0), minutes=minute)]
        else:
            choices = [start + timedelta(hours=hour % 12 + more, minutes=minute) for more in (0, 12)]
    if day and day["soon"] == "tomorrow":
        return choices[0] + timedelta(days=1), ""
    if named:
        ahead = (DAYS.index(named) - now.weekday()) % 7
        moment = choices[0] + timedelta(days=ahead)
        return (moment if moment > now else moment + timedelta(days=7)), repeat
    moment = min(c if c > now else c + timedelta(days=1) for c in choices)
    while repeat == "weekday" and moment.weekday() > 4:
        moment += timedelta(days=1)
    return moment, repeat


def _after(moment: datetime, repeat: str) -> datetime:
    """The next time for one that repeats."""
    now = datetime.now()
    while True:
        moment += timedelta(days=7 if repeat in DAYS else 1)
        if moment > now and not (repeat == "weekday" and moment.weekday() > 4):
            return moment


# ---- keeping them

_lock = threading.RLock()
_changed = threading.Event()


def load() -> list[dict]:
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
        return [t for t in found if isinstance(t, dict) and isinstance(t.get("at"), (int, float)) and t.get("kind") in ("timer", "alarm", "reminder")]
    except (OSError, ValueError, TypeError):
        return []


def _save(timers: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    new = FILE.with_suffix(".new")
    new.write_text(json.dumps(sorted(timers, key=lambda t: t["at"]), ensure_ascii=False), encoding="utf-8")
    replace(new, FILE)
    _changed.set()


def _add(kind: str, at: float, name: str = "", seconds: float = 0, repeat: str = "") -> None:
    with _lock:
        _save([*load(), {"kind": kind, "at": at, "name": name, "seconds": seconds, "repeat": repeat}])


# ---- saying them


def spoken(seconds: float) -> str:
    """ "1 hour and 5 minutes"."""
    left, parts = round(seconds), []
    for size, word in ((86_400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        count, left = divmod(left, size)
        if count:
            parts.append(f"{count} {word}{'s' * (count != 1)}")
    parts = parts[:2]
    return " and ".join(parts) or "0 seconds"


def _clock(moment: datetime) -> str:
    return moment.strftime("%I:%M %p").lstrip("0")


def _moment(moment: datetime, repeat: str = "") -> str:
    if repeat:
        return f"every {repeat.capitalize() if repeat in DAYS else repeat} at {_clock(moment)}"
    days = (moment.date() - datetime.now().date()).days
    if days > 6:
        return f"on {moment.strftime('%B')} {moment.day} at {_clock(moment)}"
    return {0: "", 1: "tomorrow "}.get(days, f"on {moment.strftime('%A')} ") + f"at {_clock(moment)}"


def _title(timer: dict) -> str:
    if timer["kind"] == "timer":
        return f"{timer['name'] or _short(timer['seconds'])} timer"
    return "alarm" if timer["kind"] == "alarm" else f"reminder: {timer['name'] or 'the one without words'}"


def _short(seconds: float) -> str:
    """ "5 minute", as in a 5 minute timer."""
    return re.sub(r"\b(second|minute|hour|day)s\b", r"\1", spoken(seconds))


def _status(timer: dict) -> str:
    if timer["kind"] == "timer":
        return f"{spoken(max(0, timer['at'] - time.time()))} left on your {_title(timer)}"
    moment = _moment(datetime.fromtimestamp(timer["at"]), timer.get("repeat", ""))
    return f"an alarm {moment}" if timer["kind"] == "alarm" else f"a reminder {moment}: {timer['name'] or 'without words'}"


# ---- the commands

_waiting: dict = {}  # what "For how long?" was about


def _command(text: str) -> str:
    return _POLITE.sub("", _POLITE.sub("", strip_wake_word(text)))


def _timer(command: str) -> tuple[float, str] | None:
    """Seconds and name, if this asks for a timer."""
    for pattern in TIMER:
        if (found := pattern.match(command)) and (seconds := duration(found["long"]) or duration(f"an {found['long']}")):  # "an hour timer"
            return seconds, re.sub(r"^(?:the|my|a|an) ", "", found["name"] or found["called"] or "").strip()
    return None


def _reminder(command: str) -> tuple[str, tuple[datetime, str] | None] | None:
    """The words of a reminder, and when. The time can come first or last."""
    if not (found := REMIND.match(command)):
        return None
    words = (found["rest"] or "").split()
    for end in range(len(words), 0, -1):
        if (end == len(words) or words[end] in ("to", "that", "about", "of")) and (moment := when(" ".join(words[:end]))):
            return " ".join(words[end + 1 :]), moment
    if words and words[0] in ("to", "that", "about", "of", "for"):
        for start in range(2, len(words)):
            if moment := when(" ".join(words[start:])):
                return " ".join(words[1:start]), moment
        return " ".join(words[1:]), None
    return ("", None) if not words else None


def _as_said(words: str, text: str) -> str:
    """The same words with the capitals and marks the user gave them."""
    found = re.search(r"\W+".join(map(re.escape, words.split())), text.replace("’", "'"), re.IGNORECASE) if words else None
    return found[0] if found else words


def is_about(text: str) -> bool:
    command = _command(text)
    if _waiting and time.monotonic() < _waiting["until"] and (duration(command) or when(command)):
        return True
    if _timer(command) or BARE_TIMER.match(command) or BARE_ALARM.match(command) or MORE.match(command) or LIST.match(command) or _reminder(command):
        return True
    if (found := ALARM.match(command)) and _alarm_time(found["when"]):
        return True
    if (found := LEFT.match(command)) and (found["kind"] or (load() and "left" in command and not found["name"])):
        return True
    return bool(CANCEL.match(command))


def is_complete(text: str) -> bool:
    """Whether nothing more is to come. A reminder may go on, and so may "at 7"."""
    command = _command(text)
    return bool(_timer(command) or CANCEL.match(command) or LIST.match(command))


def _alarm_time(words: str) -> tuple[datetime, str] | None:
    return when(words) or ((seconds := duration(words)) and (datetime.now() + timedelta(seconds=seconds), "") or None)


def handle_timers(text: str) -> Reply | None:
    if not is_about(text):
        return None
    command = _command(text)
    waiting = dict(_waiting) if _waiting and time.monotonic() < _waiting["until"] else {}
    _waiting.clear()
    if waiting and (duration(command) or when(command)):
        moment = when(command) or (datetime.now() + timedelta(seconds=duration(command)), "")
        if waiting["kind"] == "timer" and duration(command):
            return _set_timer(duration(command), waiting["name"])
        return _set(waiting["kind"] if waiting["kind"] != "timer" else "alarm", moment, waiting["name"])
    if found := MORE.match(command):
        return _more(duration(found["long"]), found["name"] or "")
    if found := _timer(command):
        return _set_timer(*found)
    if found := BARE_TIMER.match(command):
        return _ask("timer", "For how long?", found["name"] or "")
    if BARE_ALARM.match(command):
        return _ask("alarm", "For what time?")
    if (found := ALARM.match(command)) and (moment := _alarm_time(found["when"])):
        return _set("alarm", moment)
    if (found := _reminder(command)) is not None:
        name = _as_said(found[0], WAKE.sub("", text.strip(), count=1))
        return _set("reminder", found[1], name) if found[1] else _ask("reminder", "When?", name)
    if (found := CANCEL.match(command)) and not LIST.match(command):
        return _cancel(found["kind"], " ".join(filter(None, (found["name"], found["about"]))), bool(found["all"]) or re.search(r"(?:timer|alarm|reminder)s\b", command) is not None)
    return _tell(command)


def _ask(kind: str, question: str, name: str = "") -> Reply:
    _waiting.update(kind=kind, name=name, until=time.monotonic() + ASKED_FOR)
    return Reply(question, chat=True)


def _set_timer(seconds: float, name: str) -> Reply:
    if not 1 <= seconds <= LONGEST:
        return Reply("That's too long for a timer.")
    _add("timer", time.time() + seconds, name, seconds)
    return Reply(f"{name.capitalize() + ' timer' if name else 'Timer'} set for {spoken(seconds)}.")


def _set(kind: str, moment: tuple[datetime, str], name: str = "") -> Reply:
    at, repeat = moment
    if at.timestamp() - time.time() > LONGEST:
        return Reply("That's too far away for me.")
    _add(kind, at.timestamp(), name, repeat=repeat)
    # Always with the time, so a wrong guess about morning or evening is noticed.
    return Reply(f"Alarm set {_moment(at, repeat)}." if kind == "alarm" else f"I'll remind you {_moment(at, repeat)}{f': {name}' if name else ''}.")


def _fits(timer: dict, name: str) -> bool:
    if not name:
        return True
    if (seconds := duration(name) or duration(f"{name}s")) and timer["seconds"] == seconds:
        return True
    if timer["kind"] != "timer" and (moment := when(name)) and _clock(moment[0]) == _clock(datetime.fromtimestamp(timer["at"])):
        return True
    return bool(timer["name"]) and f" {normalize(name)} " in f" {normalize(timer['name'])} "


def _cancel(kind: str, name: str, everything: bool) -> Reply:
    ringing = bell.stop()
    with _lock:
        known = load()
        fits = [t for t in known if t["kind"] == kind and _fits(t, name)]
        if not fits:
            if ringing:
                return Reply("OK.", important=False)
            return Reply(f"You have no {name + ' ' if name else ''}{kind}{'s' if everything else ''}.")
        if len(fits) > 1 and not everything:
            return Reply(f"You have {len(fits)} {kind}s: {_and([_title(t) if kind == 'timer' else _status(t) for t in fits])}. Say which one, or say cancel all {kind}s.", chat=True)
        _save([t for t in known if t not in fits])
    return Reply(f"I cancelled {'your ' + _title(fits[0]) if len(fits) == 1 else f'all {len(fits)} {kind}s'}.")


def _more(seconds: float | None, name: str) -> Reply:
    if not seconds:
        return Reply("I didn't catch how much to add.")
    with _lock:
        known = load()
        fits = [t for t in known if t["kind"] == "timer" and _fits(t, name)]
        if len(fits) != 1:
            return Reply(f"You have {len(fits)} timers, so say which one." if fits else "No timer is running.", chat=bool(fits))
        fits[0]["at"] += seconds
        fits[0]["seconds"] += seconds
        _save(known)
    return Reply(f"Added {spoken(seconds)}. {spoken(fits[0]['at'] - time.time()).capitalize()} left.")


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def _tell(command: str) -> Reply:
    kind = next((k for k in ("timer", "alarm", "reminder") if k in command), "timer")
    found = LEFT.match(command)
    name = (found["name"] or "") if found else ""
    fits = [t for t in load() if t["kind"] == kind and _fits(t, name)]
    if not fits:
        return Reply(f"You have no {name + ' ' if name else ''}{kind}s.", chat=True)
    told = "; ".join(_status(t) for t in fits[:5]) + (f"; and {len(fits) - 5} more" if len(fits) > 5 else "")
    return Reply(f"{told[0].upper()}{told[1:]}." if kind == "timer" else f"You have {told}.", chat=True)


# ---- when it is time


def chime(volume: float, rounds: int = 1) -> bytes:
    """Three soft notes, as 16-bit mono audio."""
    track = np.zeros(int(RATE * 1.6 * rounds))
    for turn in range(rounds):
        for number, tone in enumerate((659.3, 830.6, 987.8)):
            places = np.arange(int(RATE * 0.7)) / RATE
            note = (np.sin(2 * np.pi * tone * places) + 0.3 * np.sin(4 * np.pi * tone * places)) * np.exp(-6 * places) * np.minimum(1, places * 200)
            start = int(RATE * (1.6 * turn + 0.22 * number))
            track[start : start + len(note)] += note
    return (np.clip(track * min(1, max(0.1, volume)) * 0.6, -1, 1) * 32767).astype(np.int16).tobytes()


class Bell:
    """Rings until it is done, or until somebody says his name."""

    def __init__(self) -> None:
        self.player = None
        self.stopped = False  # by the user, before it was done

    def ring(self, volume: float, rounds: int) -> None:
        self.stop()
        self.stopped = False
        sound = chime(volume, rounds)
        if WINDOWS:
            from .windows.sound import Player

            self.player = Player(sound, RATE)
            return
        player = self.player = subprocess.Popen(["pacat", "--playback", "--format=s16le", f"--rate={RATE}", "--channels=1"], stdin=subprocess.PIPE)

        def feed() -> None:
            try:
                player.communicate(sound)
            except (OSError, ValueError):
                pass  # it was stopped

        threading.Thread(target=feed, daemon=True).start()

    def ringing(self) -> bool:
        return self.player is not None and self.player.poll() is None

    def stop(self) -> bool:
        """Whether it was ringing."""
        if not self.ringing():
            return False
        self.stopped = True
        self.player.terminate()
        return True


bell = Bell()


def _words(timer: dict, late: float) -> str:
    name, was = timer["name"], ""
    if late > LATE:
        was = f" This was for {_clock(datetime.fromtimestamp(timer['at']))}, but I was off then."
    if timer["kind"] == "reminder":
        return f"Reminder: {name or 'you asked me to remind you now'}.{was}"
    if timer["kind"] == "alarm":
        return f"It's {_clock(datetime.now())}. Your alarm.{was}"
    return f"Your {_title(timer)} is done.{was}"


def due() -> list[tuple[dict, float]]:
    """The ones whose time has come, with how late it is. They are gone afterwards, or set to their next time."""
    with _lock:
        known, now = load(), time.time()
        over = [t for t in known if t["at"] <= now]
        if over:
            left = [t for t in known if t["at"] > now]
            left += [t | {"at": _after(datetime.fromtimestamp(t["at"]), t["repeat"]).timestamp()} for t in over if t.get("repeat")]
            _save(left)
    return [(t, now - t["at"]) for t in over]


def watch(tell: Callable[[str, str], None], going: Callable[[], bool] = lambda: True) -> None:
    """Call tell with the kind and the words when it is time for one."""

    def loop() -> None:
        while going():
            try:
                for timer, late in due():
                    tell(timer["kind"], _words(timer, late))
                soonest = min((t["at"] for t in load()), default=float("inf")) - time.time()
            except Exception as error:  # one bad moment must not stop all later timers
                note_error("looking at the timers", error)
                soonest = LOOK_EVERY
            _changed.wait(max(0.05, min(LOOK_EVERY, soonest)))
            _changed.clear()

    threading.Thread(target=loop, daemon=True).start()
