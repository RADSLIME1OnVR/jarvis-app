"""Routines: one sentence that does several things, such as "get me ready to play".

Every step is a command the user could have said. They live in config.toml, and the user can also make them by voice.
[routines] holds what to say, [when_playing] what to do when a game starts.
"""

import difflib
import json
import re
import tomllib
from collections.abc import Callable
from pathlib import Path

from . import games
from .apps import CONFIG, STARTER_CONFIG, initials, load_config, normalize, with_new_settings
from .commands import WAKE, Reply, strip_wake_word
from .history import note_error

READY = "get me ready to play"
# The game comes last, so it ends up in front.
DEFAULTS = {READY: ["gaming mode", "open Spotify", "open Discord", "open Minecraft"]}

VERBS = (
    r"(?:open|launch|start|play|go|switch|turn|set|mute|unmute|deafen|undeafen|type|write|say|tell|message|send|press|hit|pause|resume|skip|close|"
    r"minimi[sz]e|maximi[sz]e|move|create|search|look|clip|take|show|be|use|record|volume|gaming mode|game mode|normal mode|what|how)"
)
STARTS = rf"(?:{VERBS}\b|(?:open|launch|start|play|turn|set|mute|close|pause|take|show|switch)(?:s|es)\b|opened\b)"
BETWEEN = re.compile(rf"[\s,.;]*\b(?:and then|and|then)\s+(?={STARTS})|[,.;]\s*(?={STARTS})", re.IGNORECASE)
# These need the step before them: a message belongs to the chat that was just opened.
NEEDS_CONTEXT = re.compile(r"^(?:type|write|say|press|hit|send|search|look|go to|play)\b", re.IGNORECASE)
THEN = rf"(?:(?:please|then|i want you to|you should|you|i want)\s+)*(?P<steps>(?={STARTS}).+)$"
FLAGS = re.IGNORECASE | re.DOTALL
MAKE = [
    re.compile(rf"^when(?:ever)? i say,?\s+(?P<name>[^,:]+)[,:]\s*{THEN}", FLAGS),
    re.compile(rf"^when(?:ever)? i say,?\s+(?P<name>.+?)(?<!\bto)\s+{THEN}", FLAGS),
    re.compile(rf"^(?:make|create|add|set up)(?: me)? an? (?:new )?routine (?:called|named),?\s+(?P<name>.+?)[,:]?\s+(?:(?:that|which|to|and|where you)\s+){THEN}", FLAGS),
    re.compile(rf"^(?:make|create|add|set up)(?: me)? an? (?:new )?routine (?:called|named),?\s+(?P<name>[^,:]+)[,:]\s*{THEN}", FLAGS),
]  # fmt: skip
MAKE_GAME = [
    re.compile(rf"^when(?:ever)? i (?:(?P<stop>stop playing|close|quit|exit)|play(?:ed)?|start playing|start)\s+(?P<name>[^,:]+)[,:]\s*{THEN}", FLAGS),
    re.compile(rf"^when(?:ever)? i (?:(?P<stop>stop playing|close|quit|exit)|play(?:ed)?|start playing|start)\s+(?P<name>.+?)\s+{THEN}", FLAGS),
]
DELETE = re.compile(r"^(?:forget|delete|remove) (?:(?:the |my )?routine (?:called |named )?(?P<a>.+)|(?:the |my )?(?P<b>.+) routine)$")
DELETE_GAME = re.compile(r"^(?:forget|delete|remove) (?:the |my )?(?P<name>.+?) (?:game )?settings$")
LIST = re.compile(r"^(?:(?:what|which) routines (?:do i have|are there|do you (?:have|know))|what are my routines|(?:list|show)(?: me)?(?: my| the)? routines)$")
RUN = re.compile(r"^(?:please )?(?:(?:run|start|do|begin) (?:the |my )?)?(?P<name>.+?)(?: routine)?(?: please)?$")
CLOSED = " closed"


def _entries(section: str) -> dict[str, list[str]]:
    found = load_config().get(section, {})
    return {str(k): [v] if isinstance(v, str) else [str(s) for s in v] for k, v in found.items() if isinstance(v, (str, list))}


def routines() -> dict[str, list[str]]:
    """What to say, and the steps. An empty list turns a built-in one off."""
    own = _entries("routines")
    known = {normalize(name) for name in own}
    return {n: s for n, s in ({k: v for k, v in DEFAULTS.items() if k not in known} | own).items() if s}


def find_routine(text: str) -> tuple[str, list[str]] | None:
    """The routine this sentence asks for."""
    command = strip_wake_word(text)
    if (game := games.now()) and (own := own_commands(game)):
        near = difflib.get_close_matches(command, own, n=1, cutoff=0.85)
        if near:
            return near[0], own[near[0]]
    names = {normalize(name): (name, steps) for name, steps in routines().items()}
    shorter = found["name"] if (found := RUN.match(command)) else command
    for said in (command, shorter):
        # "Lock in" may come back as "lockin".
        if name := next((n for n in names if n.replace(" ", "") == said.replace(" ", "")), None):
            return names[name]
    # Longer names may be heard slightly wrong. Short ones look too much like other commands.
    close = difflib.get_close_matches(command, [n for n in names if len(n) >= 12], n=1, cutoff=0.88)
    return names[close[0]] if close else None


def own_commands(game: str) -> dict[str, list[str]]:
    """What the user can say in this game, and the steps."""
    wanted, own = normalize(game), {}
    for name, steps in load_config().get("game_commands", {}).items():
        which, _, say = str(name).partition(":")
        which = normalize(which)
        if say and (which == wanted or which in ("", "any game", "every game", "all games") or (len(which) <= 5 and which == initials(game))):
            own[normalize(say)] = [steps] if isinstance(steps, str) else [str(s) for s in steps]
    return own


def for_game(game: str, started: bool) -> list[str]:
    """What the user wants done when this game starts or closes."""
    wanted = normalize(game + ("" if started else CLOSED))
    return next((steps for name, steps in _entries("when_playing").items() if normalize(name) == wanted), [])


def run(steps: list[str], do: Callable[[str], Reply]) -> Reply:
    """Do the steps in order. One that fails doesn't stop the others."""
    replies = []
    for step in steps:
        try:
            reply = do(f"Jarvis, {step}")
            replies.append(reply.text if reply.understood else f"I don't know how to {step}.")
        except Exception as error:
            note_error(f"doing the step {step!r}", error)
            replies.append(f"This didn't work: {step}.")
    return Reply(" ".join(replies))


def split(words: str) -> list[str]:
    """ "Open Spotify, open Discord and turn on gaming mode" as separate commands."""
    pieces: list[str] = []
    for piece in BETWEEN.split(words.strip(" .!")):
        piece = re.sub(r"^opened\b", "open", piece.strip(), flags=re.IGNORECASE)
        piece = re.sub(r"^(open|launch|start|play|turn|set|mute|close|pause|take|show|switch)(?:es|s)\b", r"\1", piece.strip(" ,.;"), flags=re.IGNORECASE)
        if not piece:
            continue
        after_chat = pieces and re.match(r"(?:open|go|type|write|say|press|hit)\b", pieces[-1], re.IGNORECASE)
        if after_chat and NEEDS_CONTEXT.match(piece):
            pieces[-1] += f" and {piece}"
        else:
            pieces.append(piece)
    return pieces


def is_making(text: str) -> bool:
    """These sentences are long, so wait for the rest."""
    return bool(re.match(r"(?:(?:in .+? |while playing .+? )?when(?:ever)? i\b|(?:make|create|add|set up)(?: me)? an? (?:new )?routine)", WAKE.sub("", text.strip(), count=1), re.IGNORECASE))


def handle_routines(text: str) -> Reply | None:
    """Make, list or delete a routine. Running one is up to the caller."""
    spoken, command = WAKE.sub("", text.strip(), count=1), strip_wake_word(text)
    if LIST.match(command):
        known = routines()
        listed = " ".join(f"{name.capitalize()}: {_listed(steps)}." for name, steps in known.items())
        return Reply(listed or "You have no routines yet. Say: when I say lock in, open Spotify and turn on gaming mode.", chat=True)
    from .gamefiles import make  # which needs this file

    if made := make(spoken):
        return made
    if found := DELETE.match(command):
        name = found["a"] or found["b"]
        if known := next((n for n in routines() if normalize(n) == name), None):
            save("routines", known, [] if normalize(known) in DEFAULTS else None)
            return Reply(f"I deleted the routine {known}.")
        return Reply(f"You have no routine called {name}.")
    if (found := DELETE_GAME.match(command)) and (keys := [n for n in _entries("when_playing") if normalize(n).removesuffix(CLOSED) == found["name"]]):
        for key in keys:
            save("when_playing", key, None)
        return Reply(f"I deleted what I did for {keys[0].removesuffix(CLOSED)}.")
    for patterns, section in ((MAKE, "routines"), (MAKE_GAME, "when_playing")):
        for pattern in patterns:
            if (found := pattern.match(spoken)) and (steps := split(found["steps"])):
                name = found["name"].strip(" ,.\"'\u201c\u201d")
                if section == "routines":
                    save(section, name, steps)
                    return Reply(f"Got it. When you say {name}, I'll do this: {_listed(steps)}.")
                stop = bool(found["stop"])
                save(section, name + (CLOSED if stop else ""), steps)
                return Reply(f"Got it. When {name} {'closes' if stop else 'starts'}, I'll do this: {_listed(steps)}. I notice Steam games and Minecraft.")
    return None


def _listed(steps: list[str]) -> str:
    return steps[0] if len(steps) == 1 else f"{', '.join(steps[:-1])}, then {steps[-1]}"


def save(section: str, name: str, steps: list[str] | None, config: Path = CONFIG) -> None:
    """Write one routine to the config and leave the rest of it alone. None removes it."""
    config.parent.mkdir(parents=True, exist_ok=True)
    lines = with_new_settings(config.read_text() if config.exists() else STARTER_CONFIG).splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"[{section}]"))
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"\[\w+\]", lines[i])), len(lines))
    place = start + 1
    for i in range(start + 1, end):
        key = re.match(r"\s*(?:\"([^\"]+)\"|'([^']+)'|([\w-]+))\s*=", lines[i])
        if key and normalize(key[1] or key[2] or key[3]) == normalize(name):
            length = next((n for n in range(1, end - i + 1) if _complete(lines[i : i + n])), 1)  # a list may take several lines
            del lines[i : i + length]
            place = i
            break
    if steps is not None:
        lines.insert(place, f"{json.dumps(name, ensure_ascii=False)} = {json.dumps(steps, ensure_ascii=False)}")
    text = "\n".join(lines) + "\n"
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise RuntimeError(f"There is a mistake in {config}, so I didn't change it: {error}") from error
    config.write_text(text)


def _complete(lines: list[str]) -> bool:
    try:
        return bool(tomllib.loads("\n".join(lines)))
    except tomllib.TOMLDecodeError:
        return False
