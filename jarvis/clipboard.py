"""What the user copied: read it, work on it, or paste it. Only when they ask for something that needs it."""

import re
import subprocess
import time
from collections.abc import Callable

from jeepney import DBusAddress, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection

from .apps import App, normalize
from .commands import WAKE, Reply, find_named, strip_wake_word
from .pc import WINDOWS
from .typing import CannotType, press_with_control

KLIPPER = DBusAddress("/klipper", "org.kde.klipper", "org.kde.klipper.klipper")
LONGEST = 12_000  # letters, which is about what fits in the brain at once
READ_OUT = 300  # nobody wants to hear more than this
NOTHING = "You haven't copied any text. Select it, press Ctrl and C, and ask me again."
last_answer = ""  # for "copy that"

COPIED = r"(?:(?:what|the (?:text|thing|part|link)|everything) (?:that )?i(?: ve| have)?(?: just)? copied|(?:what(?: s| is) (?:on|in) )?(?:my|the) clipboard(?: text)?|(?:the|that|this) copied text)"
ASK = re.compile(
    rf"^(?:please )?(?:(?:what s|whats|what is|read(?: me)?|show(?: me)?|tell me(?: what s| whats| what is)?|check)(?: (?:on|in))? {COPIED}"
    r"|what (?:did|have) i(?: just)? (?:copy|copied))(?: please| right now)?$"
)
_POLITE = r"^(?:please |can you |could you |now )?"
_WORK = r"(?:summari[sz]e|sum up|translate|proofread|rewrite|rephrase|reword|shorten|simplify|explain)"
WORK = re.compile(rf"{_POLITE}{_WORK} this(?: (?:text|article|paragraph|message|email))?(?: (?:to|into|in|for|like|as|so|and|please|with|without)\b.*)?$")
ABOUT = re.compile(rf"\b{COPIED}\b")
PASTE = re.compile(rf"{_POLITE}(?:(?:paste|copy)(?: (?:this|that|it|{COPIED}))? (?:in|into|to|on) (?P<a>.+)|paste(?: (?:this|that|it|{COPIED}))?(?: here)?|(?:put|type|send|write) {COPIED}(?: (?:in|into|to|on) (?P<b>.+))?)$")
HERE = re.compile(r"^(?:here|there|(?:the |this |my )?(?:chat|window|box|text ?box|document))$")
COPY = re.compile(r"^(?:please )?copy (?:that|(?:that|your)(?: last)? (?:answer|reply)|what you(?: just)? said)(?: please)?(?: (?:to|on|in) (?:my|the) clipboard)?$")


def clipboard() -> str:
    """The copied text, or nothing."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            answer = bus.send_and_get_reply(new_method_call(KLIPPER, "getClipboardContents"), timeout=2)
            if answer.header.message_type is not MessageType.error:
                return str(answer.body[0])
    except (OSError, KeyError, ValueError, RuntimeError, IndexError):
        pass
    try:  # without KDE's clipboard
        return subprocess.run(["wl-paste", "--no-newline"], capture_output=True, timeout=2).stdout.decode(errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def copy(text: str) -> bool:
    """Put text on the clipboard."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            answer = bus.send_and_get_reply(new_method_call(KLIPPER, "setClipboardContents", "s", (text,)), timeout=2)
            return answer.header.message_type is not MessageType.error
    except (OSError, KeyError, ValueError, RuntimeError):
        return False


if WINDOWS:
    from .windows.api import clipboard, copy  # noqa: F811


def is_short(command: str) -> bool:
    """Whether this is about what was copied and needs no more words."""
    return bool(ASK.match(command) or COPY.match(command) or re.fullmatch(r"paste(?: (?:this|that|it))?(?: here)?", command))


def is_about(command: str) -> bool:
    return bool(is_short(command) or WORK.match(command) or PASTE.match(command) or ABOUT.search(command))


def tell() -> str:
    """What was copied, in a way that can be said out loud."""
    text = " ".join(clipboard().split())
    if not text:
        return NOTHING
    if link := re.fullmatch(r"https?://(?:www\.)?([^/\s?#]+)\S*", text):
        return f"You copied a link to {link[1]}."
    if len(text) <= READ_OUT:
        return f"You copied: {text}"
    return f"You copied {len(text):,} letters. It starts with: {text[:READ_OUT].rsplit(' ', 1)[0]}..."


def _paste(where: str, apps: list[App], aliases: dict[str, list[str]], open_ready: Callable[[App, bool], bool], go_to_chat: Callable[[App, str], None]) -> Reply:
    """Paste it, but never send it: the user should see it first."""
    if not clipboard().strip():
        return Reply(NOTHING)
    place = ""
    if where and not HERE.match(where):
        app, _ = find_named(where, apps, aliases, exact=True)
        chat = "" if app else re.sub(r"^(?:the |my )|(?: chat| on discord| in discord)$", "", where)
        app = app or find_named("discord", apps, aliases)[0]
        if app is None:
            return Reply(f"I don't know where {where} is.")
        if not open_ready(app, False):
            return Reply(f"{app.name} didn't open in time, so I didn't paste it.")
        if chat:
            go_to_chat(app, chat)
        place = f" in {chat or app.name}"
    press_with_control("v")
    time.sleep(0.1)
    return Reply(f"Pasted it{place}." + (" Say press enter to send it." if place else ""), important=bool(place))


def handle_clipboard(text: str, brain, apps: list[App], aliases: dict[str, list[str]], open_ready: Callable, go_to_chat: Callable) -> Reply | None:
    command = strip_wake_word(text)
    if COPY.match(command):
        if not last_answer:
            return Reply("I haven't said anything to copy yet.")
        return Reply("Copied." if copy(last_answer) else "I couldn't reach the clipboard.", important=False)
    if found := PASTE.match(command):
        try:
            return _paste(found["a"] or found["b"] or "", apps, aliases, open_ready, go_to_chat)
        except CannotType as error:
            return Reply(str(error))
    if ASK.match(command):
        return Reply(tell(), chat=True, private=True)
    if not WORK.match(command) and not ABOUT.search(command):
        return None
    copied = clipboard().strip()
    if not copied:
        # "Explain this" can also be about what he just said.
        return None if re.search(r"\bexplain this\b", command) else Reply(NOTHING)
    if brain is None:
        return Reply("I need my brain for that. Set it up on the Brain page of my app.")
    from .brain import NoBrain

    print("Reading what you copied...", flush=True)
    try:
        answer = brain.work_on(WAKE.sub("", text.strip(), count=1), copied[:LONGEST])
    except NoBrain as error:
        print(f"The brain didn't work: {error}", flush=True)
        return Reply("My brain didn't answer. Ask me how my brain is.")
    more = " That is only about the first part, because the text is very long." if len(copied) > LONGEST else ""
    return Reply(answer + more, chat=True, private=True)
