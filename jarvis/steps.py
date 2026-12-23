"""Several instructions in one sentence.

"Open Discord, go to the group chat Zorchard and type W Oscar and send it" becomes a list of steps.
"""

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from .apps import App, normalize
from .commands import WAKE, Reply, clean, find_named, search_request
from .followup import is_result
from .folders import handle_folder
from .search import BROWSERS, SITES, site_address
from .typing import CannotType

VERB = r"(?:open(?: up)?|launch|start|go (?:to|on|in|into)|switch to|search|look up|play|type|write|say|(?:press|hit) enter|send(?: it)?|create|make)\b"
CHAT = r"(?:group ?chats?|group|chat|server|channel|dms?)"
SPLIT = re.compile(
    rf"[\s,.]*\b(?:and then|then|and)\s+(?={VERB})|[,.]\s*(?={VERB})|\s+(?=go to (?:the |my )?{CHAT}\b)", re.IGNORECASE
)
TYPING = re.compile(r"^(?:type|write|say)\b[\s,:]+", re.IGNORECASE)
# Dictated words may contain "and open", so only these end them.
END_TYPING = re.compile(
    rf"[\s,.]*\b(?:and then|then)\s+(?={VERB})|[\s,.]*(?:\band\s+)?(?=\b(?:(?:press|hit) enter|send it)\b)|[\s,.]*\band\s+(?=send[\s.!]*$)",
    re.IGNORECASE,
)
ENTER = re.compile(r"^(?:(?:press|hit) enter|send(?: it)?)$")
GO_CHAT = [
    re.compile(rf"^(?:go (?:to|on|in|into)|open|switch to|search for) (?:the |my )?{CHAT}(?: (?:called|named|with))? (?P<name>.+)$"),
    re.compile(rf"^(?:go (?:to|on|in|into)|open|switch to|search for) (?:the |my )?(?P<name>.+?) {CHAT}$"),
]
ON_DISCORD = re.compile(r"^(?P<go>(?:go (?:to|on|in|into)|open|switch to) .+?) (?:in|on) (?:discord|vesktop)$")
GO = re.compile(r"^(?:open(?: up)?|launch|start|go (?:to|on|in|into)|switch to) (?P<name>.+)$")
SEARCH = re.compile(r"^(?:search|look up)(?: up)?(?: for)? (?P<query>.+)$")
PLAY = re.compile(r"^play (?P<query>.+)$")
WEB = {*BROWSERS, "browser", "internet", "web", "chrome", "zen"}
POLITE = re.compile(r"^(?:please|(?:can|could|would) you(?: please)?)\s+", re.IGNORECASE)

# "Say goodbye to Robin" and other ways to message someone. The speech model writes names with a capital, which keeps
# "say welcome to the club" out of here.
_NAME = r"[A-Z0-9][\w.'-]*"
_NAMES = rf"(?P<name>{_NAME}(?: {_NAME}){{0,4}})"
_START = r"^(?i:(?:(?:go to|go on|open|switch to) (?:discord|vesktop)[,.]? (?:and )?(?:then )?)?)"
_WHERE = r"(?i: (?:on|in) (?:discord|vesktop))?"
_SEND = r"(?i:[,.]? (?:and )?send it)?"
MESSAGE = [
    re.compile(rf"{_START}(?i:say|send)[,:]? (?P<words>.+) (?i:to) {_NAMES}{_WHERE}{_SEND}[.!?]*$"),
    re.compile(rf"{_START}(?i:tell|message|text|dm) {_NAMES}{_WHERE}(?i:,? (?:that|saying|and say)),? (?P<words>.+?){_SEND}$"),
    re.compile(rf"{_START}(?i:tell|message|text|dm) (?P<name>{_NAME}?){_WHERE},? (?i:to )?(?P<words>.+?){_SEND}$"),
    re.compile(rf"{_START}(?i:send (?:a )?(?:message|text|dm) to) {_NAMES}{_WHERE}(?i:,? (?:that says|that|saying|and say)),? (?P<words>.+?){_SEND}$"),
]
NOT_PEOPLE = set("i i'm me us him her them it everyone everybody god discord vesktop spotify steam youtube google jarvis".split())
# "Say something nice to Robin" needs someone to think of the words, and "send this to Robin" has none.
NOT_WORDS = re.compile(r"^(?:something|anything|some|it|this|that|these|those|an? (?:message|text|dm|joke|picture|file|link)|my|the)\b", re.IGNORECASE)


@dataclass
class Step:
    kind: str  # open, chat, site, type, enter, search, play, result or folder
    value: str = ""
    enter: bool = False
    guessed: bool = False  # nobody said "send it", so more words may still come
    place: str = ""
    browser: str = ""
    maybe_chat: bool = False  # "go to Zorchard": a chat, unless there is an app with that name


@dataclass
class Hands:
    """What a step can do. Each returns False or None when it didn't work."""

    open_ready: Callable[[App, bool], bool]
    go_to_chat: Callable[[App, str], None]
    in_chat: Callable[[str], bool]
    type_text: Callable[[str, bool], None]
    search: Callable[[str, str, bool], str | None]
    open_site: Callable[[str, App | None], str]
    open_nth: Callable[[str], Reply] = lambda command: Reply("I can't open results here.")


def _pieces(command: str) -> list[str]:
    pieces, rest = [], command
    while rest:
        cut = (END_TYPING if TYPING.match(rest) else SPLIT).search(rest, 1)
        if cut is None:
            return [*pieces, rest]
        pieces.append(rest[: cut.start()])
        rest = rest[cut.end() :]
    return pieces


def _step(piece: str, place: str) -> Step | None:
    if typed := TYPING.match(piece):
        words = piece[typed.end() :].strip("\"\u201c\u201d ").replace("\u2019", "'")
        return Step("type", words[:-1] if words.endswith(".") and not words.endswith("..") else words)
    words = normalize(piece)
    on_discord = ON_DISCORD.match(words)
    if ENTER.match(words):
        return Step("enter")
    if is_result(words):
        return Step("result", words)
    if re.search(r"\bfolder\b", words):
        return Step("folder", words)
    if on_discord:
        words, place = on_discord["go"], "discord"
    for pattern in GO_CHAT:
        if found := pattern.match(words):
            return Step("chat", found["name"])
    if found := GO.match(words):
        # Once in Discord, "go to Zorchard" means the chat.
        if words.startswith("go ") and (place in WEB or site_address(found["name"])):
            return Step("site", found["name"], browser=place if place in WEB else "")
        going = words.startswith(("go ", "switch "))
        if place in ("discord", "vesktop") and (going or on_discord):
            return Step("chat", clean(found["name"]))
        return Step("open", clean(found["name"]), maybe_chat=going)
    if found := SEARCH.match(words):
        if not place and (named := next(((p, q) for p, q in search_request(words) if p in SITES), None)):  # "search YouTube for castles"
            return Step("search", named[1], place=named[0])
        return Step("search", clean(found["query"]), place=place)
    if found := PLAY.match(words):
        if place == "steam":
            return Step("open", found["query"])
        return Step("play", found["query"], place=place if place in ("spotify", "youtube") else "spotify")
    return None


def _message(command: str) -> list[Step]:
    """The steps for "say goodbye to Robin" or "tell Robin I'm late"."""
    for pattern in MESSAGE:
        if found := pattern.match(command):
            name, words = found["name"].rstrip(".,"), found["words"].strip(" ,\"\u201c\u201d").replace("\u2019", "'")
            if name.lower() in NOT_PEOPLE or NOT_WORDS.match(words):
                return []
            words = words[:-1] if words.endswith(".") and not words.endswith("..") else words
            return [Step("chat", name), Step("type", words, enter=True, guessed=True)]
    return []


def split_steps(text: str) -> list[Step]:
    """The steps in a sentence, or an empty list if it isn't made of two or more clear ones."""
    command = POLITE.sub("", WAKE.sub("", text.strip(), count=1))
    if message := _message(command):
        return message
    steps: list[Step] = []
    place = ""
    merged = False
    for piece in _pieces(command):
        step = _step(piece.strip(), place)
        if step is None:
            return []
        if step.kind == "enter" and steps and steps[-1].kind == "type":
            steps[-1].enter, steps[-1].guessed = True, False
            continue
        if steps and steps[-1].kind in ("open", "site") and (
            step.kind == "site"
            or (step.kind in ("search", "play") and step.place == place)
            or (step.kind == "open" and place == "steam" and piece.strip().lower().startswith("play"))
        ):
            steps.pop()  # the next step opens the app or site by itself
            merged = True
        if step.kind == "search" and not step.place:
            return []
        if step.kind in ("open", "site"):
            place = step.value
        # In a chat, "say hi" means send it. "Type hi" only types.
        if step.kind == "type" and steps and (steps[-1].kind == "chat" or steps[-1].maybe_chat) and re.match(r"say\b", piece.strip(), re.IGNORECASE):
            step.enter = step.guessed = True
        steps.append(step)
    for step, after in zip(steps, steps[1:]):
        step.maybe_chat = step.maybe_chat and after.kind == "type"
    alone = len(steps) == 1 and steps[0].kind == "chat" and normalize(command).startswith(("go ", "switch "))
    return steps if len(steps) > 1 or merged or alone else []


def title_matches(title: str, chat: str) -> bool:
    """Whether a window title such as "Discord | New Purple Penguin" is about this chat."""
    shown, wanted = normalize(title).split(), normalize(chat).split()
    hits = sum(bool(difflib.get_close_matches(word, shown, n=1, cutoff=0.75)) for word in wanted)
    return bool(wanted) and hits / len(wanted) >= 0.6


def run_steps(steps: list[Step], apps: list[App], aliases: dict[str, list[str]], hands: Hands) -> Reply:
    done: list[str] = []
    chat = ""

    def stop(problem: str) -> Reply:
        return Reply(" ".join([*done, problem]))

    try:
        for step in steps:
            if step.maybe_chat and find_named(step.value, apps, aliases, exact=True)[0] is None:
                step = replace(step, kind="chat")
            game = find_named(step.value, apps, aliases, exact=True)[0] if step.kind == "play" else None
            if step.kind == "open" or game:
                app, new = find_named(step.value, apps, aliases)
                if app is None:
                    return stop(f"I couldn't find an app called {step.value}, so I stopped there.")
                if not hands.open_ready(app, new):
                    return stop(f"{app.name} didn't open in time, so I stopped there.")
                done.append(f"Opened {step.value.title()}.")
                chat = ""
            elif step.kind == "chat":
                discord, _ = find_named("discord", apps, aliases)
                if discord is None:
                    return stop("I couldn't find Discord, so I stopped there.")
                if not hands.open_ready(discord, False):
                    return stop("Discord didn't open in time, so I stopped there.")
                hands.go_to_chat(discord, step.value)
                chat = step.value
                done.append(f"Went to {chat}.")
            elif step.kind in ("type", "enter"):
                enter = step.enter or step.kind == "enter"
                # Never send a message to the wrong people because a name was misheard.
                unsure = bool(chat) and enter and not hands.in_chat(chat)
                hands.type_text(step.value, enter and not unsure)
                if unsure:
                    return stop(f"I'm not sure this is the {chat} chat, so I didn't send it. Say press enter if it's right.")
                done.append("Sent." if enter else "Typed it.")
            elif step.kind == "site":
                browser, _ = find_named(step.browser, apps, aliases) if step.browser else (None, False)
                done.append(hands.open_site(step.value, browser))
            elif step.kind == "result":
                done.append(hands.open_nth(step.value).text)
            elif step.kind == "folder":
                done.append(handle_folder(step.value) or f"I didn't understand {step.value}.")
            else:
                result = hands.search(step.place, step.value, step.kind == "play")
                if result is None:
                    return stop(f"I don't know how to search {step.place}, so I stopped there.")
                done.append(result)
    except CannotType as error:
        return stop(str(error))
    return Reply(" ".join(done))
