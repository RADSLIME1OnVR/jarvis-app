""" "Click Save", "type castle in the search box", "tick dark mode": uses the window in front by the names of its buttons.

Nothing on the screen can start this, only the user's own words. Anything that sends, pays, deletes or agrees needs a yes first.
"""

import difflib
import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from . import ask
from .apps import App, load_config, normalize
from .commands import WAKE, Reply, find_named, strip_wake_word
from .pc import WINDOWS
from .reach import Control, Out
from .themes import THEMES
from .typing import CannotType, press_shortcut, type_text

if WINDOWS:
    from .windows import hands as desktop
else:
    from . import atspi as desktop

THING = r"(?: (?P<thing>button|link|tab|menu|option|icon|check ?box|box|switch|item))?"
NTH = r"(?:(?P<nth>first|second|third|fourth|fifth|last) )?(?:one )?"
CLICK = re.compile(rf"^(?:(?:click|tap)(?: on)?|(?P<press>press|hit|push|select)(?: on)?) (?:the |a )?{NTH}(?P<name>.+?){THING}$")
CHECK = re.compile(r"^(?P<do>tick|uncheck|untick|check(?=.* (?:box|checkbox|option|switch|setting)$)) (?:the )?(?P<name>.+?)(?: (?:check ?box|box|option|switch|setting))?$")  # "check the weather" is something else
SWITCH = re.compile(r"^(?:turn|switch) (?P<do>on|off) the (?P<name>.+?) (?:check ?box|switch|option)$")
FILL = re.compile(r"^(?:type|write|put|enter) (?P<words>.+?) in(?:to|side)? (?:the |my )?(?P<name>.+?) (?:text ?)?(?:box|field|bar)$", re.IGNORECASE)
FILL_WITH = re.compile(r"^fill(?: in)? (?:the |my )?(?P<name>.+?)(?: (?:text ?)?(?:box|field|bar))? with (?P<words>.+)$", re.IGNORECASE)
AND_ENTER = re.compile(r"[\s,]*\band (?:then )?(?:press enter|hit enter|search|enter)$", re.IGNORECASE)
SCROLL = re.compile(r"^scroll (?:all the way )?(?P<where>down|up|(?:back )?to the (?:top|bottom|end))(?P<more> (?:a lot|more|further))?(?: (?:a bit|a little|please))?$")
WHAT = re.compile(r"^(?:what can (?:i|you) (?:click|press)(?: on)?(?: here)?|(?:what|which) buttons (?:are there|can you see|do you see)(?: here)?|(?:show|read|tell) me the buttons)$")
OPEN = re.compile(r"^(?:open|go to|switch to|launch|start) (?:the )?(?P<app>.+)$")
IN_APP = re.compile(r"^(?P<rest>.+) (?:in|on) (?P<app>\w[\w ]*)$", re.IGNORECASE)
NEXT = re.compile(r"[\s,]*\b(?:and then|and|then)\b\s*(?=(?:click|tap|press|hit|push|check|tick|uncheck|untick|type|write|put|fill|scroll|turn|switch)\b)", re.IGNORECASE)
PLACES = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "last": -1}
KIND_OF = {"link": ("link",), "tab": ("tab",), "menu": ("menu", "menu item"), "check box": ("check",), "checkbox": ("check",), "switch": ("check", "button"), "item": ("item", "menu item")}
FILLABLE = ("box", "list")
# Hard to take back, or it reaches other people.
RISKY = re.compile(
    r"\b(?:send|post|publish|share|tweet|reply|submit|upload|invite|call|dial|buy|pay|purchase|order|check ?out|donate|subscribe|unsubscribe|bid|sell|trade|transfer|withdraw|redeem|"
    r"delete|remove|erase|clear|discard|don ?t save|format|wipe|reset|uninstall|empty|overwrite|replace|install|update|upgrade|run|"
    r"block|report|ban|kick|leave|unfriend|deactivate|close account|"
    r"yes|confirm|accept|allow|agree|approve|authori[sz]e|grant|trust|unlock|"
    r"sign out|log ?out|sign in|log ?in|sign up|shut ?down|restart|reboot|power off)\b"
)
GOES_ON = re.compile(r"^(?:ok|okay|continue|next|proceed|finish|apply|done)$")  # only risky if the window is about something risky
SETTLE = 0.7  # seconds for a window to react before the next step
MOST_NAMES = 12


@dataclass
class Step:
    do: str  # click, check, uncheck, fill, scroll or open
    name: str = ""
    words: str = ""
    nth: int | None = None
    thing: str = ""
    enter: bool = False
    app: App | None = None


def is_on() -> bool:
    return load_config().get("extras", {}).get("hands") is not False


def _step(said: str, apps: list[App], aliases: dict[str, list[str]]) -> Step | None:
    """What one part of the command means. said keeps its capitals, for what is typed."""
    said = said.strip(" ,.!?")
    enter = bool(AND_ENTER.search(said))
    if found := FILL.match(AND_ENTER.sub("", said)) or FILL_WITH.match(AND_ENTER.sub("", said)):
        return Step("fill", normalize(found["name"]), found["words"].strip(" \"'"), enter=enter)
    command = normalize(said)
    if found := SCROLL.match(command):
        return Step("scroll", words=found["where"].split()[-1], nth=4 if found["more"] else 1)
    if found := SWITCH.match(command):
        return Step("check" if found["do"] == "on" else "uncheck", found["name"])
    if found := CHECK.match(command):
        return Step("check" if found["do"] in ("check", "tick") else "uncheck", found["name"])
    if (found := CLICK.match(command)) and (not found["press"] or found["thing"]):  # "press H" is about the keyboard
        return Step("click", found["name"], nth=PLACES[found["nth"]] if found["nth"] else None, thing=found["thing"] or "")
    return None


def steps(text: str, apps: list[App], aliases: dict[str, list[str]]) -> list[Step]:
    """All steps of the command, or none if this isn't about clicking and filling in."""
    said = WAKE.sub("", text.strip(), count=1)
    said = re.sub(r"^(?:please|can you|could you)\s+", "", said, flags=re.IGNORECASE).strip(" ,.!?")
    pieces = NEXT.split(said)
    if AND_ENTER.search(said):  # "... and press enter" belongs to the step before it
        pieces = NEXT.split(AND_ENTER.sub("", said))
        pieces[-1] += " and press enter"
    found: list[Step] = []
    for number, piece in enumerate(pieces):
        app = None
        if number == 0 and len(pieces) > 1 and (opening := OPEN.match(normalize(piece))):
            app = find_named(opening["app"], apps, aliases, exact=True)[0]
            if not app:
                return []
            found.append(Step("open", app=app))
            continue
        # "click Save in Kate", but only if Kate is an app; "sign in" is part of a name
        if (inside := IN_APP.match(piece.strip(" ,.!?"))) and (app := find_named(normalize(inside["app"]), apps, aliases, exact=True)[0]) and (step := _step(inside["rest"], apps, aliases)):
            found += [Step("open", app=app), step]
        elif step := _step(piece, apps, aliases):
            found.append(step)
        else:
            return []
    return found


def is_about(command: str) -> bool:
    """Whether this is clearly complete. Only what can't be anything else."""
    command = normalize(command)
    return bool(WHAT.match(command) or SCROLL.match(command) or FILL.match(command) or re.match(r"^(?:click|tap)(?: on)? \w", command))


def find(name: str, controls: list[Control]) -> list[Control]:
    """The best fits for this name, all equally good."""

    def fits(control: Control) -> float:
        own = normalize(re.sub(r"[&_](?=\w)", "", control.name))
        if not own:
            return 0.0
        words, asked = own.split(), name.split()
        if own == name or own.replace(" ", "") == name.replace(" ", ""):
            how = 1.0
        elif words[: len(asked)] == asked:
            how = 0.9
        elif all(w in words for w in asked):
            how = 0.8
        else:
            alike = difflib.SequenceMatcher(None, own, name).ratio()
            how = alike * 0.85 if alike >= 0.8 else 0.0
        return how + (0.03 if control.showing else 0.0) if how else 0.0

    scored = [(fits(c), c) for c in controls]
    best = max((s for s, _ in scored), default=0.0)
    return [c for s, c in scored if s == best] if best else []


def is_risky(name: str, window: str) -> bool:
    """window is what else the window says."""
    name = normalize(name)
    return bool(RISKY.search(name) or GOES_ON.match(name) and RISKY.search(normalize(window)))


def _names(controls: list[Control]) -> str:
    names = list(dict.fromkeys(c.name for c in controls if c.name and c.showing))
    more = len(names) - MOST_NAMES
    return ", ".join(names[:MOST_NAMES]) + (f", and {more} more" if more > 0 else "")


def _same_window(before: str, now: str) -> bool:
    return before == now or before.rsplit(" - ", 1)[-1].rsplit(" — ", 1)[-1] == now.rsplit(" - ", 1)[-1].rsplit(" — ", 1)[-1]


def _look() -> tuple[str, list[Control], str]:
    title, controls, texts = desktop.look()
    if title in {name.capitalize() for name in THEMES}:
        raise Out("My own window is in front. Click on the app you mean first, or name it, like: click Save in Kate.")
    if not controls:
        raise Out(f"I can't see any buttons in {title or 'this window'}. If it was open before I started, close it and open it again. Some apps, like Steam, never show them to me.")
    return title, controls, texts


def _pick(step: Step, controls: list[Control]) -> Control:
    if step.do in ("check", "uncheck"):
        wanted = [c for c in controls if c.kind in ("check", "choice")] or [c for c in controls if c.kind == "button"]
    elif step.do == "fill":
        wanted = [c for c in controls if c.kind in (*FILLABLE, "password")]
    else:
        wanted = [c for c in controls if c.kind in KIND_OF.get(step.thing, (c.kind,))]
    found = find(step.name, wanted)
    boxes = [c for c in wanted if c.showing]
    if not found and step.do == "fill" and len(boxes) == 1:
        found = boxes  # the only place to write in
    if not found:
        raise Out(f'I don\'t see "{step.name}" here.' + (f" I see: {names}." if (names := _names(wanted)) else ""))
    if step.nth is not None:
        if step.nth >= len(found):
            raise Out(f"I only see {len(found)} called {found[0].name}.")
        return found[step.nth]
    if len(names := list(dict.fromkeys(c.name for c in found))) > 1:
        raise Out(f"Which one do you mean: {', '.join(names[:5])}?")
    if len(found) > 1 and found[0].showing:
        raise Out(f"I see {len(found)} called {found[0].name}. Say, for example: click the second {found[0].name}.")
    return found[0]


def _do(todo: list[Step], done: list[str], ready: Callable[[App, bool], bool], allowed: str | None = None, before: str = "") -> Reply:
    """allowed is the name of what the user just said yes to, in the window called before."""
    while todo:
        step, *rest = todo
        if step.do == "open":
            ready(step.app, False)
            time.sleep(SETTLE)
            done, todo = [*done, f"Went to {step.app.name}."], rest
            continue
        if step.do == "scroll":
            key = {"down": "pagedown", "up": "pageup", "top": "ctrl+home"}.get(step.words, "ctrl+end")
            for _ in range(step.nth):
                press_shortcut(key)
            done, todo = [*done, "Scrolled."], rest
            continue
        title, controls, texts = _look()
        if allowed is not None and not _same_window(before, title):
            raise Out("Another window is in front now, so I left it alone.")
        control = _pick(step, controls)
        if allowed is not None and control.name != allowed:
            raise Out("It changed in the meantime, so I left it alone.")
        if control.kind == "password":
            raise Out("I don't fill in passwords. Type that one yourself.")
        if step.do == "fill":
            _fill(control, step)
            done.append(f"Filled in {control.name or 'the box'}.")
        elif step.do in ("check", "uncheck") and control.kind != "button" and control.checked == (step.do == "check"):
            done.append(f"{control.name} is already {'on' if control.checked else 'off'}.")
        else:
            if allowed is None and is_risky(control.name, f"{title} {texts}"):
                where = f" in {title.rstrip('?!. ')}" if title else ""
                question = f'{" ".join(done)} Should I click "{control.name}"{where}?'.strip()
                return ask.first(question, lambda: _safely(lambda: _do(todo, [], ready, control.name, title)), "OK, I left it alone.")
            if not desktop.press(control):
                raise Out(f"{control.name} didn't react to me. You'll have to click that one yourself.")
            done.append(f"Clicked {control.name}." if step.do == "click" else f"Turned {'on' if step.do == 'check' else 'off'} {control.name}.")
        allowed, todo = None, rest
        if rest:
            time.sleep(SETTLE)
    return Reply(" ".join(done), important=False)


def _fill(control: Control, step: Step) -> None:
    """Straight into the box, or by typing if the app doesn't take it."""
    if desktop.fill(control, step.words):
        if step.enter and desktop.focus(control):
            time.sleep(0.1)
            type_text("", True)
        return
    if not desktop.focus(control):
        raise Out(f"I couldn't get into {control.name or 'that box'}.")
    time.sleep(0.2)
    press_shortcut("ctrl+a")
    type_text(step.words, step.enter)


def _safely(do: Callable[[], Reply]) -> Reply:
    try:
        return do()
    except (Out, CannotType) as problem:
        return Reply(str(problem))


def handle_hands(text: str, apps: list[App], aliases: dict[str, list[str]], ready: Callable[[App, bool], bool]) -> Reply | None:
    """ready(app, new) opens an app or goes to it, and waits until it is there."""
    if not is_on():
        return None
    if WHAT.match(strip_wake_word(text) or normalize(text)):

        def tell() -> Reply:
            title, controls, _ = _look()
            return Reply(f"In {title} I see: {_names(controls)}.", chat=True)

        return _safely(tell)
    if todo := steps(text, apps, aliases):
        return _safely(lambda: _do(todo, [], ready))
    return None
