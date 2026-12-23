"""Tell which Discord server, channel, group chat or DM is open, and press Discord's mute and deafen buttons."""

import os
import re
import socket
from collections.abc import Callable
from pathlib import Path

from .commands import Reply
from .focus import DISCORD_TITLE, window_titles
from .pc import WINDOWS

PLACE = r"(?:discord|server|channel|group ?chat|group|chat|dms?|direct messages?|call|vc|voice (?:chat|channel))"
QUESTION = re.compile(
    rf"^(?:(?:what|which)(?: discord)? {PLACE}(?: {PLACE})*(?:(?: or| and)? {PLACE})* (?:am i|are we|is this|do i have open|i m|im)\b.*"
    rf"|(?:what|which) {PLACE} is (?:open|this)|where am i (?:in|on) discord.*|where (?:in|on) discord am i"
    r"|(?:who|whos|who s) (?:am i |is this |are we )?(?:talking|chatting|texting|messaging|dming)(?: to| with)?(?: in| on)?(?: discord)?)$"
)


def is_where_question(command: str) -> bool:
    return bool(QUESTION.match(command))


def describe(title: str) -> str | None:
    """What a title such as "(3) Discord | #general | Zorchard" says about where the user is."""
    if not DISCORD_TITLE.search(title.strip()):
        return None
    parts = [p.strip() for p in title.split("|")]
    parts = [p for p in parts if p and not re.fullmatch(r"\W*(?:\d+\W+)?(?:discord|vesktop)", p, re.IGNORECASE)]
    # Some versions end in "- Discord" or "- Vesktop".
    if parts:
        parts[-1] = re.sub(r"\s+-\s+(?:discord|vesktop)$", "", parts[-1], flags=re.IGNORECASE)
    if not parts:
        return "Discord is open, but it doesn't say which chat."
    if len(parts) > 1:
        return f"You're in the {parts[0].lstrip('#')} channel, in the server {parts[-1]}."
    if parts[0].startswith("@"):
        return f"You're in a DM with {parts[0][1:]}."
    if parts[0].startswith("#"):
        return f"You're in the {parts[0][1:]} channel."
    if parts[0].lower() in ("friends", "nitro", "shop", "quests", "message requests", "discover"):
        return f"You're on Discord's {parts[0]} page, not in a chat."
    return f"You're in the group chat {parts[0]}."


def where() -> str:
    found = [place for title in window_titles() if (place := describe(title))]
    return found[0] if found else "I can't see a Discord window. Open Discord first."


ON = r"(?: (?:on|in) (?:discord|vesktop|(?:the |this )?(?:call|vc|voice chat)))"
# Speech recognition doesn't know "deafen" well. The whole command has to match, so the guesses are safe.
DEAFEN = r"(?:deafen|deafened|deafening|defen|defend|deaf ?in|def ?in|deaf and|death in|deaf)"
BUTTONS = [
    # "Mute the sound" is the PC's volume, and "mute yourself" is about Jarvis. Neither may end up here.
    ("toggleMute", re.compile(rf"^(?:(?P<un>un ?)?mute (?:(?:me|my (?:discord )?(?:mic|mike|microphone)|(?:the )?(?:mic|mike|microphone)){ON}?|(?:my )?discord(?: mic)?)|toggle (?:my )?(?:discord )?mute{ON}?)$")),
    ("toggleDeafen", re.compile(rf"^(?:(?P<un>un ?|on )?{DEAFEN} (?:me{ON}?|myself{ON}?|(?:my )?discord|(?:on|in) discord)|(?P<un2>un ?)?deafen|toggle (?:my )?(?:discord )?deafen{ON}?)$")),
]  # fmt: skip


def button(command: str) -> Callable[[], Reply] | None:
    """The action for "mute my mic on Discord" or "deafen me", not done yet."""
    for action, pattern in BUTTONS:
        if found := pattern.match(command):
            undo = any(found.groupdict().values())
            return lambda: press(action, undo)
    return None


def _sockets() -> list[Path]:
    """Where Vesktop takes commands from other programs, since version 1.7."""
    folder = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    return [folder / "vesktop.sock", folder / "app" / "dev.vencord.Vesktop" / "vesktop.sock"]


def press(action: str, undo: bool) -> Reply:
    """Works without going to Discord's window, so also in the middle of a game."""
    for path in _sockets():
        try:
            with socket.socket(socket.AF_UNIX) as vesktop:
                vesktop.settimeout(2)
                vesktop.connect(str(path))
                vesktop.sendall(f"run-shortcut {action}\n".encode())
                worked = vesktop.recv(100).startswith(b"ok")
        except OSError:
            continue
        if not worked:
            return Reply("Discord didn't let me do that.")
        # Vesktop only offers a switch and doesn't tell which way it went, so never claim that the user is muted.
        word = "mute" if action == "toggleMute" else "deafen"
        was, now = (f"{word}d" if word == "mute" else f"{word}ed"), f"un{word}d" if word == "mute" else f"un{word}ed"
        if undo:
            was, now = now, was
        return Reply(f"Pressed {word} on Discord. If you were already {was}, you're {now} now.", important=False)
    return Reply("I can't reach Discord. Vesktop has to be open, and it has to be version 1.7 or newer.")


if WINDOWS:
    from .windows.controls import press_discord as press  # noqa: F811
