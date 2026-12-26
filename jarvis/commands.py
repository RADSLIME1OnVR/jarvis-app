"""Turn a sentence such as "Hey Jarvis, open Vesktop" into apps to open."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from .apps import App, match_app, normalize
from .typing import CannotType

# "search YouTube for castles", "look up castles on YouTube", "go on YouTube and search castles"
SEARCHES = [
    re.compile(r"\b(?:go (?:on|to|in|into)|open(?: up)?) (?P<place>.+?) and (?:search|look)(?: up)?(?: for)? (?P<query>.+)"),
    re.compile(r"\b(?:search|look up|look for|find) (?:for )?(?P<query>.+) (?:on|in|using) (?P<place>[^ ]+(?: [^ ]+){0,2})$"),
    re.compile(r"\bsearch (?:on |in )?(?P<place>.+?) for (?P<query>.+)"),
]
# "open Spotify and play Just Monika", "play Just Monika on Spotify", "play Just Monika"
PLAYS = [
    re.compile(r"\b(?:go (?:on|to|in|into)|open(?: up)?) (?P<place>.+?) and play (?P<query>.+)"),
    re.compile(r"^(?:please |can you |could you )?play (?P<query>.+) (?:on|in) (?P<place>[^ ]+)$"),
]
PLAY = re.compile(r"^(?:please |can you |could you )?play (?P<query>.+)")
VAGUE = re.compile(r"^(?:(?:some|my|a|any|the) )?(?:music|song|songs|something|tunes)$")
GOOGLE = re.compile(r"^(?:please )?(?:google|search(?: up)?(?: for)?) (?P<query>.+)")
GO_TO = re.compile(r"^(?:please |can you )?(?:open(?: up)?|go (?:to|on)|pull up|visit) (?:the )?(?P<name>.+)$")
OPEN = re.compile(r"\b(?:open up|open|switch to|launch|start|run|play)\b\s+(.+)")
# "How do I start a garden" is a question, not a request to open "a garden".
QUESTION = re.compile(r"^(?:how|what|whats|why|who|whos|when|where|which|is|are|should|do|does|did|tell)\b")
HELP = re.compile(r"\bwhat (?:all )?(?:can|do) you do\b|\bwhat are you able to do\b|^help$")
ABILITIES = (
    "I can open your apps or switch to them, search in apps and websites, play songs and playlists in Spotify, type what you say, press Enter, and click buttons by their name. "
    "I can also answer questions if my brain is set up. "
    "For example: open Discord and Steam. Or: search YouTube for castle builds. Or: type hello everyone, and press enter."
)
# These read the sentence as it was heard, so typed text keeps its capitals and punctuation.
WAKE = re.compile(r"^.*?\b(?:jarvis|jervis|charvis|javis)\b[\s,.!?]*", re.IGNORECASE)
POLITE = r"^(?:please\s+|(?:can|could) you\s+(?:please\s+)?)?"
TYPE = re.compile(POLITE + r"(?:type|write)\b[\s,:]+(.+)$", re.IGNORECASE | re.DOTALL)
IN_CHAT = re.compile(
    POLITE + r"(?:say|type|write|put)\s+(.+?)\s+in (?:the |my |game )*chat\b(.*)$", re.IGNORECASE | re.DOTALL
)
PRESS_ENTER = re.compile(POLITE + r"(?:press|hit)\s+enter[\s.!]*$", re.IGNORECASE)
THEN_ENTER = re.compile(r"[\s,.]*\b(?:and|then|and then)\s+(?:(?:press|hit)\s+enter|send(?: it)?)[\s.!]*$", re.IGNORECASE)
NEW = re.compile(r"^(?:(?:a|an|the|my|up)\s+)?(?:new|another|second)\s+(.+?)(?:\s+(?:window|instance))?$")
ON_STEAM = re.compile(r"(?<=\w) (?:on|in|through|from|with|using|via) steam$")
FILLER = re.compile(r"^(?:the|my|up|a|an)\s+|\s+(?:app|please|for me|now|too|as well|also)$")


@dataclass(frozen=True)
class Reply:
    text: str
    important: bool = True  # False when there is no need to say it out loud, such as after typing
    chat: bool = False  # True for an answer the user may want to reply to
    private: bool = False  # True for what the user copied, which is never written down
    understood: bool = True  # False when the brain, if there is one, should have a go
    aloud: bool = False  # True for text that has to be said in words, whatever voice is on


def strip_wake_word(text: str) -> str:
    return re.sub(r"^.*?\b(?:jarvis|jervis|charvis|javis)\b", "", normalize(text), count=1).strip()


def clean(name: str) -> str:
    while (shorter := FILLER.sub("", name)) != name:
        name = shorter
    return name


GOODBYE = re.compile(
    r"^(?:ok(?:ay)? )?(?:stop|stop listening|never ?mind|thats all|that is all|good ?bye|bye|be quiet|shut up|nothing|"
    r"no|nope|no thanks|no thank you|thanks|thank you)$"
)


HELLO = re.compile(
    r"^(?:hello|hi|hey|yo|sup|whats up|what s up|good (?:morning|afternoon|evening)|are you there|you there)(?: there)?$"
)
SAID_AS = {"discord": "Discord", "minecraft": "Minecraft"}  # say these even if another app does the job


def greeting(name: str, hour: int | None = None) -> str:
    hour = time.localtime().tm_hour if hour is None else hour
    part = "morning" if 4 <= hour < 12 else "afternoon" if 12 <= hour < 18 else "evening"
    return f"Good {part}, {name}." if name else f"Good {part}."


SHUT_DOWN = re.compile(
    r"^(?:please |now |just |can you |could you )*(?:kill yourself|(?:shut|turn|power|switch) (?:yourself )?(?:down|off)(?: yourself)?|go to sleep|exit|quit|close yourself)(?: (?:now|please|bro|man|dude|then|already))*$"
)
# These can only be about him, so they count no matter what else is said after them.
YOURSELF = re.compile(r"^(?:please |now |just |can you |could you )*(?:(?:kill|close) yourself|(?:shut|turn|power|switch) (?:yourself (?:down|off)|(?:down|off) yourself))\b(?! (?:is|was|isn t|in|by|with|from|if|when|at|after|before)\b)")


# One short word is easily misheard, so this also takes what the speech model tends to write instead.
CLIP = re.compile(
    r"^(?:please )?(?:(?:[ck]l[ie][pb]{1,2}(?:s|ed|[aei][td]{1,2})?|click|clutch)(?: (?:it|at|that|this|the last (?:part|bit|play)))?|"
    r"(?:save|take|make|get|record) (?:a|the|that|this) clip(?: of (?:that|this|it))?|save that)(?: please| now)?$"
)


def is_clip(text: str) -> bool:
    """A request to save the last moments of the game with a clipping program such as Medal."""
    return bool(CLIP.match(strip_wake_word(text)))


BRAIN_CHECK = re.compile(
    r"^(?:(?:how is|hows|how s|hows|check|test) (?:your|the) brain(?: (?:doing|working|today|feeling))?|"
    r"(?:is|are) (?:your|the) brains? (?:working|on|ok|okay|alive|running|online|there)|"
    r"(?:do you have|have you got) a brain|(?:brain (?:check|status|test)))$"
)


def is_brain_check(text: str) -> bool:
    return bool(BRAIN_CHECK.match(strip_wake_word(text)))


def is_shut_down(text: str) -> bool:
    """A request to close Jarvis itself, never the PC."""
    command = strip_wake_word(text)
    return bool(SHUT_DOWN.match(command) or YOURSELF.match(command))


def says_his_name(text: str) -> bool:
    """Whether it begins with his name, and not somewhere in the middle."""
    return bool(re.match(r"\W*(?:(?:hey|hi|okay|ok|yo|so|um|uh|now|please)\W+)*(?:jarvis|jervis|charvis|javis)\b", text, re.IGNORECASE))


def is_goodbye(text: str) -> bool:
    words = re.sub(r"\s*\bjarvis$", "", normalize(text))  # "Thanks, Jarvis"
    return bool(GOODBYE.match(strip_wake_word(words).replace("that s", "thats")))


def text_to_type(text: str) -> tuple[str, bool] | None:
    """The words to type and whether to press Enter, or None if this isn't a typing command."""
    command = WAKE.sub("", text.strip(), count=1)
    if PRESS_ENTER.match(command):
        return "", True
    if found := IN_CHAT.match(command):  # "say gg in chat and send it"
        words = "".join(found.groups())
    elif found := TYPE.match(command):
        words = found.group(1).strip()
    else:
        return None
    shorter = THEN_ENTER.sub("", words)
    enter = shorter != words
    words = shorter.strip("\"\u201c\u201d ").replace("\u2019", "'")
    # Speech recognition ends every sentence with a full stop, which looks odd in chats.
    if words.endswith(".") and not words.endswith(".."):
        words = words[:-1]
    return words, enter


def find_named(
    spoken: str, apps: list[App], aliases: dict[str, list[str]], exact: bool = False
) -> tuple[App | None, bool]:
    """The app that was asked for, and whether they want a new window of it."""
    name = ON_STEAM.sub("", clean(spoken))
    if wants_new := NEW.match(name):
        if app := match_app(clean(wants_new.group(1)), apps, aliases, exact):
            return app, True
    return match_app(name, apps, aliases, exact), False


def start(app: App, new: bool, launch: Callable[[App, bool], bool], spoken: str = "") -> str:
    name = SAID_AS.get(normalize(spoken), app.name)
    if launch(app, new):
        return f"Switching to {name}."
    return f"Opening a new {name}." if new else f"Opening {name}."


def search_request(command: str) -> list[tuple[str, str]]:
    """Every way to read the command as (place, words to search for), likeliest first."""
    requests = [(clean(m["place"]), clean(m["query"])) for s in SEARCHES if (m := s.search(command))]
    if found := GOOGLE.match(command):  # no place that Jarvis knows, so the web
        requests.append(("google", found["query"]))
    return requests


def play_request(command: str, apps: list[App], aliases: dict[str, list[str]]) -> tuple[str, str] | None:
    """(place, song) for a request to play something that isn't an app or game."""
    for pattern in PLAYS:
        if (found := pattern.search(command)) and not VAGUE.match(found["query"]):
            if clean(found["place"]) == "steam":
                return None  # a game, not a song
            return clean(found["place"]), found["query"]
    found = PLAY.match(command)
    if found and not VAGUE.match(found["query"]) and not find_named(found["query"], apps, aliases)[0]:
        return "spotify", found["query"]
    return None


def is_question(text: str) -> bool:
    command = strip_wake_word(text)
    return bool(QUESTION.match(command) or HELP.search(command))


# "Jarvis, analyze: which one should I pick?" always means the screen.
ANALYZE = re.compile(r"^\W*(?:please\W+)?(?:analy[sz]e|analy[sz]ing|analysis)\b(?:\W+(?:(?:this|that|it)(?: screen| for me)?|(?:my|the) screen)(?=\W*$|[,.:;]| and\b))?[\s,.:;!?-]*(?:and\b\s*)?(?P<question>.*)$", re.IGNORECASE | re.DOTALL)


def to_analyze(text: str) -> str | None:
    """What the user wants to know about the screen, or None if they didn't say "analyze"."""
    found = ANALYZE.match(WAKE.sub("", text.strip(), count=1))
    return (found["question"].strip() or "What is on my screen, and what should I know about it?") if found else None


def needs_brain(text: str) -> bool:
    """True for questions and chatting, which simple commands can't handle."""
    command = strip_wake_word(text)
    return bool(command) and not (text_to_type(text) or search_request(command) or HELLO.match(command)) and (
        bool(QUESTION.match(command)) or not OPEN.search(command)
    )


# A sentence that tells him to do something.
COMMAND = re.compile(r"^\W*(?:please |can you |could you |would you )?(?:open|launch|start|run|play|pull|put|bring|search|type|write|turn|set|go|close|send|tell|show|make|help|explain|look|find|remember|stop)\b", re.IGNORECASE)


# What a request may begin with if his name comes last: "open Discord, Jarvis". Anything else is people talking about him.
REQUEST = re.compile(
    r"^(?:(?:hey|ok|okay|alright|so|and|now|please|yo)\W+)*(?:(?:can|could|will|would) you (?:please )?)?"
    r"(?:open|launch|start|run|play|pull up|put|bring|search|google|look|find|type|write|press|turn|set|go|close|quit|send|tell|say|show|make|"
    r"help|explain|remember|forget|remind|stop|mute|unmute|deafen|undeafen|clip|take|record|pause|resume|skip|next|previous|save|change|switch|cancel|"
    r"add|wake me|lock|shut|restart|analy[sz]e|read|summari[sz]e|give|copy|paste|minimi[sz]e|maximi[sz]e|connect|disconnect|organi[sz]e|check|be|"
    r"volume|louder|quieter|let'?s|i (?:want|need|wanna)|i'?d like|"
    r"hello|hi|good (?:morning|afternoon|evening|night)|thanks|thank you|never ?mind|"
    r"how|what|what'?s|why|who|who'?s|when|where|which|is|are|should|do|does|did)\b",
    re.IGNORECASE,
)
# "What do you know about Jarvis" is a question about him, not to him. A comma says otherwise: "turn the lights on, Jarvis".
ABOUT_HIM = re.compile(r"\b(?:about|to|with|of|for|like|the|my|your|his|a|an|is|was|named|called|and|or|use|uses|using|install|installed|than|by|from|say|said|says|ask|asked|tell|told|make|made|open|i|he|you)\s*$", re.IGNORECASE)
AFTER_NAME = re.compile(r"^\W*(?:please|thanks|thank you)?\W*$", re.IGNORECASE)


def request_before(before: str, after: str) -> str:
    """The request in "open Discord, Jarvis", from the words around his name. Empty if that wasn't one."""
    if not AFTER_NAME.match(after):
        return ""
    before = re.sub(r"\b(?:hey|ok|okay|yo)\W*$", "", before.strip(), flags=re.IGNORECASE)
    sentence = re.split(r"(?<=[.!?])\s+", before.strip())[-1].strip()
    if not REQUEST.match(sentence) or ABOUT_HIM.search(sentence):
        return ""
    return sentence.rstrip(" ,;")


def is_complete(text: str, apps: list[App], aliases: dict[str, list[str]], exact: bool = False) -> bool:
    """True when a command clearly needs no more words, so Jarvis can act without waiting.

    exact=True doesn't accept app names that only look similar. Use it for a rough transcript.
    """
    if typing := text_to_type(text):
        return not typing[0]  # "press enter"; anything being dictated may go on
    command = strip_wake_word(text)
    if play_request(command, apps, aliases) or search_request(command) or command.endswith((" and", " for", " then")):
        return False  # the words to search for may go on
    found = None if QUESTION.match(command) else OPEN.search(command)
    return bool(found and find_named(found.group(1), apps, aliases, exact)[0])


def handle(
    text: str,
    apps: list[App],
    aliases: dict[str, list[str]],
    launch: Callable[[App, bool], bool],
    type_text: Callable[[str, bool], None],
    search: Callable[[str, str, bool], str | None],
    user: str = "",
) -> Reply:
    """Carry out one spoken command and return what to tell the user."""
    if typing := text_to_type(text):
        try:
            type_text(*typing)
        except CannotType as error:
            return Reply(str(error))
        return Reply(f"Typed: {typing[0]}" if typing[0] else "Pressed Enter.", important=False)
    command = strip_wake_word(text)
    if not command and WAKE.match(text.strip()):
        return Reply(f"Yes, {user}?" if user else "Yes?", chat=True)
    if HELLO.match(command):
        return Reply(f"Hello, {user}." if user else "Hello.", chat=True)
    if HELP.search(command):
        return Reply(ABILITIES)
    song = play_request(command, apps, aliases)
    requests = [(*song, True)] if song else [(*r, False) for r in search_request(command)]
    for place, query, play in requests:
        try:
            if done := search(place, query, play):
                return Reply(done)
        except CannotType as error:
            return Reply(str(error))
    found = None if QUESTION.match(command) else OPEN.search(command)
    if not found:
        heard = f'I heard "{command}", but I can only open apps, search and type for now.'
        return Reply(heard, understood=False) if command else Reply("I didn't catch that.")
    wanted = clean(found.group(1))
    # Try the whole name first, so an app with "and" in its name still works.
    names = [wanted] if find_named(wanted, apps, aliases)[0] else re.split(r"\s+and\s+", wanted)
    replies = []
    not_found = 0
    for name in map(clean, names):
        app, new = find_named(name, apps, aliases)
        if app:
            replies.append(start(app, new, launch, name))
        else:
            not_found += 1
            replies.append(f'I couldn\'t find an app called "{name}".')
    return Reply(" ".join(replies), understood=len(replies) > not_found)
