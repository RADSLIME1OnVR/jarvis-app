"""Remember the notifications of the last hours, so he can say who wrote. They stay in memory only, and are gone when he closes."""

import html
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from .apps import load_config
from .commands import Reply
from .history import note_error
from .pc import WINDOWS

CHATS = ("vesktop", "discord", "vencord", "telegram", "signal", "whatsapp", "element", "steam", "messenger", "slack", "teams", "kdeconnect", "kde connect", "thunderbird", "kmail", "betterbird", "webcord", "legcord", "equibop")
NOT = ("jarvis", "notify-send", "spectacle", "plasma", "powerdevil", "volume")
KEPT = 12 * 3600  # seconds

WHO = re.compile(
    r"^(?:who (?:just |was it that )?(?:messaged|texted|wrote|dmed|dm d|pinged|sent)(?: to)? me(?: (?:a message|something))?(?: just now| last)?|who (?:was|is) (?:that|it) from|who was that|who s that from"
    r"|(?:do i have|are there|did i get|have i got|any) (?:any |some )?(?:new |unread )?messages?(?: (?:on|from) (?:discord|steam))?|(?:read|tell|show) me (?:my |the )?(?:last|latest|newest|new) (?:messages?|text|dms?)|(?:read|check) (?:my |the )?(?:(?:last|latest|newest|new) )?(?:messages?|dms?|texts?))$"
)
WHAT = re.compile(r"^(?:what did (?P<who>they|he|she|it|(?!i\b|you\b|we\b).+?) (?:say|write|want|send|text)(?: (?:to )?me)?|what (?:does|did) (?:the|that|it|this)(?: (?:message|text|notification))? say)$")
ALL = re.compile(r"^(?:what did i miss|(?:do i have|are there|any) (?:any |some )?(?:new )?notifications|(?:read|tell|show) (?:me )?(?:my |the |all )?(?:my )?(?:(?:last|latest|recent|new) )?notifications?|what was that(?: notification)?(?: (?:sound|popup|about))?|catch me up)$")
ANNOUNCE = re.compile(r"^(?:(?:tell|let) me(?: know)? when (?:i get|there s|there is|i have) (?:a |any |new )?(?:new )?(?:messages?|dms?|texts?)|(?:tell|let) me(?: know)? when (?:somebody|someone|anybody|anyone) (?:messages|texts|writes|dms)(?: to)? me|(?:read|announce)(?: out)? (?:my )?(?:new |incoming )?messages(?: (?:out loud|aloud|to me))?(?: when they (?:come in|arrive))?)$")
WHEN = re.compile(r"^(?:tell|let) me(?: know)? when (?P<who>.+?) (?:messages|texts|writes|dms|responds|replies|answers)(?: to)?(?: me)?(?: back)?$")
QUIET = re.compile(r"^(?:stop|don t|do not|quit|no more) (?:reading|announcing|telling me about|read|announce)(?: out)? (?:my |the )?(?:new |incoming )?messages(?: (?:out loud|aloud))?$")


@dataclass(frozen=True)
class Notice:
    app: str
    title: str
    text: str
    at: float = field(default_factory=time.time)

    @property
    def is_chat(self) -> bool:
        return any(name in self.app.lower() for name in CHATS)

    def spoken(self, words: bool = True) -> str:
        """ "Robin in general on My Server: hi there"."""
        title = self.title.strip()
        if found := re.fullmatch(r"(?P<who>.+?) \(#(?P<channel>[^,)]+)(?:, (?P<server>.+))?\)", title):
            title = f"{found['who']} in {re.sub(r'[-_]+', ' ', found['channel']).strip()}" + (f" on {found['server']}" if found["server"] else "")
        text = self.text if len(self.text) <= 220 else f"{self.text[:220].rsplit(' ', 1)[0]}, and more"
        if not words or not text:
            return title or text
        return f"{title}: {text}" if title else text


_seen: deque[Notice] = deque(maxlen=60)
_told = 0.0  # up to when he has read them out
_waiting: set[str] = set()  # who the user wants to hear about, once
_listening = threading.Event()
tell: Callable[[str], None] = print


def _clean(text: str) -> str:
    text = re.sub(r"<br\s*/?>", " ", text)
    text = html.unescape(re.sub(r"<[^<>]{1,200}>", "", text))
    text = re.sub(r"https?://\S+", "a link", text)
    return " ".join(text.split())


def arrived(app: str, title: str, text: str) -> Notice | None:
    """Keep one, unless it is his own or a copy of the last one."""
    notice = Notice(app, _clean(title), _clean(text))
    if any(name in app.lower() for name in NOT) or not (notice.title or notice.text):
        return None
    if _seen and (last := _seen[-1]) and (last.title, last.text) == (notice.title, notice.text) and notice.at - last.at < 3:
        return None
    _seen.append(notice)
    if awaited := next((w for w in _waiting if w in notice.title.lower()), None):
        _waiting.discard(awaited)
        tell(f"You got a message from {notice.spoken()}")
    elif notice.is_chat and load_config().get("experimental", {}).get("announce_messages") is True:
        tell(f"Message from {notice.spoken()}")
    return notice


def _watch() -> None:
    """KDE sends every notification over the session bus, where a program of the same user may listen along."""
    from jeepney import DBusAddress, MessageType, new_method_call
    from jeepney.io.blocking import open_dbus_connection

    problems = 0
    while _listening.is_set() and problems < 5:
        try:
            with open_dbus_connection(bus="SESSION") as bus:
                daemon = DBusAddress("/org/freedesktop/DBus", "org.freedesktop.DBus", "org.freedesktop.DBus.Monitoring")
                rule = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
                answer = bus.send_and_get_reply(new_method_call(daemon, "BecomeMonitor", "asu", ([rule], 0)), timeout=5)
                if answer.header.message_type is MessageType.error:
                    return
                while _listening.is_set():
                    try:
                        message = bus.receive(timeout=30)
                    except TimeoutError:
                        continue
                    if message.header.message_type is MessageType.method_call and len(message.body) >= 5:
                        app, _, _, title, text = message.body[:5]
                        arrived(str(app), str(title), str(text))
                        problems = 0
        except Exception as error:  # the desktop may be restarting
            problems += 1
            if problems == 5:
                note_error("listening for notifications", error)
            time.sleep(2 * problems)
    _listening.clear()


def start() -> None:
    """Listen along from now on, if the user didn't turn it off."""
    wanted = load_config().get("experimental", {}).get("notifications") is not False
    if not wanted:
        _listening.clear()
        _seen.clear()
    elif not WINDOWS and not _listening.is_set():
        _listening.set()
        threading.Thread(target=_watch, daemon=True).start()


def _ago(at: float) -> str:
    minutes = int((time.time() - at) / 60)
    return "just now" if minutes < 1 else f"{minutes} minute{'s' * (minutes != 1)} ago" if minutes < 60 else f"{minutes // 60} hour{'s' * (minutes >= 120)} ago"


def handle(command: str, said: str) -> Reply | None:
    global _told
    if ANNOUNCE.match(command) or QUIET.match(command):
        if WINDOWS:
            return Reply("Windows doesn't let me see notifications.")
        from .apps import set_setting

        on = not QUIET.match(command)
        set_setting("announce_messages", "true" if on else "false")
        return Reply("OK, I'll read new messages out loud. Say stop reading my messages when you've had enough." if on else "OK, I'll keep your messages to myself.")
    if (found := WHEN.match(command)) and found["who"] not in ("i", "it", "you"):
        if WINDOWS:
            return Reply("Windows doesn't let me see notifications.")
        _waiting.add(found["who"])
        return Reply(f"I'll tell you when {found['who'].title()} writes.")
    what = WHAT.match(command)
    if not (WHO.match(command) or what or ALL.match(command)):
        return None
    recent = [n for n in _seen if time.time() - n.at < KEPT]
    if what and not recent:
        return None  # "what did he say" can be about anything
    if WINDOWS:
        return Reply("Windows doesn't let me see notifications.")
    if what:
        name = what.groupdict().get("who") or ""
        from_them = [n for n in recent if name in ("", "they", "he", "she", "it") or name in n.title.lower()]
        if not from_them:
            return None
        last = from_them[-1]
        return Reply(f"{last.spoken()}", chat=True, private=True)
    if WHO.match(command):
        chats = [n for n in recent if n.is_chat]
        if not chats:
            return Reply("I haven't seen any messages. I only know the ones that came in while I was on.", chat=True)
        last = chats[-1]
        others = list(dict.fromkeys(n.spoken(words=False) for n in reversed(chats[:-1]) if n.at > _told and n.spoken(words=False) != last.spoken(words=False)))[:3]
        _told = time.time()
        also = f" Before that: {', '.join(others)}." if others else ""
        return Reply(f"{last.spoken()}. That was {_ago(last.at)}.{also}".replace("..", ".").replace("?.", "?").replace("!.", "!"), chat=True, private=True)
    new = [n for n in recent if n.at > _told] or recent[-1:]
    if not new:
        return Reply("Nothing came in while I was on.", chat=True)
    _told = time.time()
    shown = new[-5:]
    more = f"There are {len(new)}, here are the last five. " if len(new) > 5 else ""
    return Reply(more + " ".join(f"{n.app.split('.')[-1].title()}: {n.spoken()}".rstrip(".") + "." for n in shown), chat=True, private=True)
