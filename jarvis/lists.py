"""Lists by voice, such as shopping and to-do. They stay in one file on this PC."""

import difflib
import json
import re

from .apps import normalize
from .commands import Reply
from .pc import DATA_HOME

FILE = DATA_HOME / "jarvis" / "lists.json"
_LIST = r"(?:(?:my|the|our|a) )?(?:(?P<list>to ?do|[a-z0-9]+(?: [a-z0-9]+)?) )?list"
ADD = re.compile(rf"^(?:please |can you |could you )*(?:add|put|write|note) (?P<what>.+?) (?:to|on|onto|in) {_LIST}(?: please)?$")
BARE = re.compile(r"^(?:please |can you |could you )*add (?P<what>(?!me\b|him\b|her\b|them\b|a (?:friend|timer|reminder|note|new)\b)(?!.* (?:to|on|in|as) ).{3,60})$")
READ = re.compile(rf"^(?:what(?: is| s|s)?(?: still)? on|read(?: me)?|show(?: me)?|tell me|check|what do i (?:still )?(?:have|need) on) {_LIST}$")
TODO = re.compile(r"^what (?:do i (?:still )?(?:have|need) to do|are my (?:to ?dos|tasks))$")
REMOVE = re.compile(rf"^(?:please |can you )*(?:remove|take|delete|cross|check|tick|scratch|mark) (?:off )?(?P<what>.+?)(?: as done)?(?: off)? (?:from|off|off of|on|of) {_LIST}$")
DONE = re.compile(r"^(?:i (?:did|finished|bought|got|have done|m done with)|cross off|check off) (?:the |my |some )?(?P<what>.+)$")
CLEAR = re.compile(rf"^(?:please |can you )*(?:clear|empty|delete|reset|wipe) (?:everything (?:on|from) )?{_LIST}$")
WHICH = re.compile(r"^(?:what|which) lists (?:do i have|are there|have i got)$")


def load() -> dict[str, list[str]]:
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
        return {str(k): [str(i) for i in v] for k, v in found.items()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _save(lists: dict[str, list[str]]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    fresh = FILE.with_suffix(".new")
    fresh.write_text(json.dumps(lists, ensure_ascii=False, indent=1), encoding="utf-8")
    fresh.replace(FILE)


def _name(spoken: str | None) -> str:
    name = (spoken or "").strip()
    if re.fullmatch(r"(?:to ?do|two do|task|tasks|to dos|)", name):
        return "to-do"
    return {"groceries": "shopping", "grocery": "shopping"}.get(name, name)


def _items(what: str, command: str, said: str) -> list[str]:
    """Each thing on its own, with the capitals the user's words had: "milk, eggs and bread"."""
    as_said = re.search(r"[\W_]+".join(map(re.escape, what.split())), said, re.IGNORECASE)
    words = as_said[0] if as_said else what
    parts = re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", words)
    # "clean my room and the kitchen" is one thing to do, "milk and eggs" are two to buy.
    if "," not in words and any(len(p.split()) > 2 for p in parts):
        parts = [words]
    return [p.strip() for p in parts if p.strip()]


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def _find(what: str, items: list[str]) -> str | None:
    bare = re.sub(r"^(?:the|my|some|a|an) ", "", what)
    exact = next((i for i in items if normalize(i) in (what, bare)), None)
    if exact:
        return exact
    holding = [i for i in items if re.search(rf"\b{re.escape(bare)}\b", normalize(i))]
    if len(holding) == 1:
        return holding[0]
    close = difflib.get_close_matches(bare, [normalize(i) for i in items], 1, 0.8)
    return next((i for i in items if close and normalize(i) == close[0]), None)


def handle(command: str, said: str) -> Reply | None:
    if WHICH.match(command):
        lists = {k: v for k, v in load().items() if v}
        return Reply(f"You have {_and([f'a {k} list with {len(v)}' for k, v in lists.items()])}." if lists else "You have no lists yet. Say, for example: add milk to my shopping list.", chat=True)
    if found := BARE.match(command):
        from . import ask

        item = _items(found["what"], command, said)
        return ask.first(f"Should I add {_and(item)} to your shopping list?", lambda: handle(f"add {found['what']} to my shopping list", f"{said} to my shopping list"), "OK, I won't.")
    if found := CLEAR.match(command):
        name, lists = _name(found["list"]), load()
        if not lists.get(name):
            return Reply(f"Your {name} list is already empty.")
        from . import ask

        def clear() -> Reply:
            lists = load()
            lists.pop(name, None)
            _save(lists)
            return Reply(f"Your {name} list is empty.")

        count = len(lists[name])
        return ask.first(f"Should I delete {'the one thing' if count == 1 else f'all {count} things'} on your {name} list?", clear)
    if found := ADD.match(command):
        name, lists = _name(found["list"]), load()
        if name == "play":  # "add this song to my play list"
            return None
        items = lists.setdefault(name, [])
        new = [i for i in _items(found["what"], command, said) if normalize(i) not in map(normalize, items)]
        if not new:
            return Reply(f"That's already on your {name} list.")
        items += new
        _save(lists)
        return Reply(f"Added {_and(new)} to your {name} list.")
    if found := READ.match(command) or TODO.match(command):
        name = _name(found.groupdict().get("list"))
        items = load().get(name, [])
        if not items:
            return Reply(f"There is nothing on your {name} list.", chat=True)
        shown = ", ".join(items[:10])
        more = f", and {len(items) - 10} more" if len(items) > 10 else ""
        return Reply(f"On your {name} list: {shown}{more}.", chat=True)
    if found := REMOVE.match(command):
        name, lists = _name(found["list"]), load()
        item = _find(found["what"], lists.get(name, []))
        if not item:
            return Reply(f"I don't see {found['what']} on your {name} list.")
        lists[name].remove(item)
        _save(lists)
        return Reply(f"{item[:1].upper() + item[1:]} is off your {name} list.")
    if found := DONE.match(command):  # only if it is really on a list, because this can mean anything
        lists = load()
        for name, items in lists.items():
            if item := next((i for i in items if normalize(i) == found["what"]), None):
                items.remove(item)
                _save(lists)
                return Reply(f"Nice. {item[:1].upper() + item[1:]} is off your {name} list.")
    return None
