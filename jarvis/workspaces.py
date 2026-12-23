"""Remember which apps are open and where their windows are, and bring that back later."""

import json
import re
import threading
import time

from . import games
from .apps import CONFIG, App, find_apps, launch, normalize
from .commands import Reply, strip_wake_word
from .focus import ask_kwin, window_names
from .history import note_error
from .pc import WINDOWS

FILE = CONFIG.with_name("workspaces.json")
KIND = r"(?:work ?space|window layout|layout|desktop layout|set ?up)"
USUAL = "usual"
SAVE = re.compile(
    rf"^(?:please )?(?:save|remember) (?:(?:my|this|the|these) )?(?:current )?(?:(?:{KIND}|windows)(?: (?:as|called|named) (?:my |the )?(?P<a>.+?)(?: {KIND})?)?|as (?:my |the )?(?P<b>.+?) {KIND})$"
)
RESTORE = re.compile(rf"^(?:please )?(?:restore|open(?: up)?|load|bring back|switch to|go (?:back )?to|start|get back) (?:my |the )?(?:(?P<a>.+?) )??{KIND}(?: (?:called |named )(?P<b>.+))?$")
LIST = re.compile(rf"^(?:(?:what|which) {KIND}s (?:do i have|are there|do you (?:have|know))|what are my {KIND}s|(?:list|show)(?: me)?(?: my| the)? {KIND}s)$")
DELETE = re.compile(rf"^(?:forget|delete|remove) (?:my |the )?(?:(?P<a>.+?) )??{KIND}(?: (?:called |named )(?P<b>.+))?$")
PATIENCE = 40  # seconds for all apps to show their windows
SETTLED = 5  # some apps put themselves somewhere else after they started
NOT_THESE = ("plasmashell", "jarvis-app", "jarvis", "krunner", "org.kde.spectacle", "xdg-desktop-portal-kde")

_LOOK = """(() => JSON.stringify(Array.from(workspace.stackingOrder).filter(w => w.normalWindow && !w.skipTaskbar).map(w => {
    const g = w.frameGeometry, all = workspace.clientArea(KWin.MaximizeArea, w);
    return {
        names: [String(w.desktopFileName).toLowerCase(), String(w.resourceClass).toLowerCase()], title: w.caption,
        place: [g.x, g.y, g.width, g.height].map(Math.round), small: w.minimized, whole: w.fullScreen,
        big: Math.abs(g.width - all.width) < 3 && Math.abs(g.height - all.height) < 3,
        desktop: w.desktops && w.desktops.length === 1 ? w.desktops[0].id : "",
    };
})))()"""
# Gives every saved window one that is open now, the one with the same title if there is one. Says how many it found.
_PLACE = """(() => {
    const wanted = %s, used = [];
    let placed = 0;
    for (const s of wanted) {
        const open = Array.from(workspace.stackingOrder).filter(w => w.normalWindow && !w.skipTaskbar && !used.includes(w)
            && [w.desktopFileName, w.resourceClass].some(n => s.names.includes(String(n).toLowerCase())));
        const w = open.find(o => o.caption === s.title) || open[0];
        if (!w) continue;
        used.push(w);
        placed++;
        const home = (workspace.desktops || []).length ? Array.from(workspace.desktops).find(d => d.id === s.desktop) : null;
        if (home) w.desktops = [home];
        if (w.fullScreen !== s.whole) w.fullScreen = s.whole;
        if (!s.whole) {
            w.setMaximize(false, false);
            w.frameGeometry = {x: s.place[0], y: s.place[1], width: s.place[2], height: s.place[3]};
            if (s.big) w.setMaximize(true, true);
        }
        w.minimized = s.small;
    }
    return placed;
})()"""


def open_windows() -> list[dict]:
    """Every window, the one at the back first."""
    try:
        return json.loads(ask_kwin(_LOOK) or "[]")
    except ValueError:
        return []


def put(wanted: list[dict]) -> int:
    """Move the open windows to where they were. Returns how many of them there are."""
    answer = ask_kwin(_PLACE % json.dumps(wanted))
    return int(answer) if answer.isdigit() else 0


if WINDOWS:
    from .windows.workspaces import open_windows, put  # noqa: F811


def load() -> dict[str, list[dict]]:
    try:
        found = json.loads(FILE.read_text())
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def store(all_of_them: dict[str, list[dict]]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(all_of_them, ensure_ascii=False, indent=1))


def _app_of(window: dict, apps: list[App]) -> App | None:
    if WINDOWS:
        from .windows.api import Window
        from .windows.focus import matches

        shown = Window(0, window["title"], window["names"][0])
        return next((a for a in apps if matches(shown, a.path.stem, a.wm_class)), None)
    names = {n for n in window["names"] if n}
    return next((a for a in apps if names & set(window_names(a.path.stem, a.wm_class))), None)


def _named(name: str, known: dict) -> str | None:
    return next((n for n in known if normalize(n) == normalize(name)), None)


def _listed(names: list[str]) -> str:
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def save(name: str, apps: list[App]) -> Reply:
    kept, shown = [], []
    for window in open_windows():
        app = _app_of(window, apps)
        # A game takes over the whole screen and shouldn't start by itself.
        if set(window["names"]) & set(NOT_THESE) or (app and app.link.startswith("steam://")) or any(n.startswith("steam_app_") for n in window["names"]) or window["title"] == games.now():
            continue
        kept.append(window | {"app": app.name if app else ""})
        shown.append(app.name if app else window["title"][:40])
    if not kept:
        return Reply("I see no open windows to save.")
    known = load()
    store({n: w for n, w in known.items() if normalize(n) != normalize(name)} | {name: kept})
    return Reply(f"Saved your {name} workspace: {_listed(shown)}. To get it back, say restore my {name} workspace.")


def restore(name: str, apps: list[App]) -> Reply:
    known = load()
    if (key := _named(name, known)) is None:
        there = f" You have {_listed(list(known))}." if known else " To make one, open your apps and say save my workspace as editing."
        return Reply(f"I have no {name} workspace.{there}")
    wanted, now = known[key], open_windows()
    missing: list[App] = []
    for title in dict.fromkeys(w["app"] for w in wanted if w["app"]):
        app = next((a for a in apps if a.name == title), None)
        if app and not any(_app_of(w, [app]) for w in now):
            missing.append(app)
    for app in missing:
        launch(app)
    threading.Thread(target=_put_in_place, args=(wanted, bool(missing)), daemon=True).start()
    return Reply(f"Restoring your {key} workspace." + (f" Opening {_listed([a.name for a in missing])}." if missing else ""))


def _put_in_place(wanted: list[dict], started: bool) -> None:
    try:
        kinds = len({tuple(w["names"]) for w in wanted})
        end, best = time.monotonic() + (PATIENCE if started else 0), put(wanted)
        while time.monotonic() < end and best < len(wanted):
            time.sleep(1.5)
            open_now = {tuple(w["names"]) for w in open_windows()}
            if (count := put(wanted) if len(open_now) else 0) > best:
                best = count
            if len({tuple(w["names"]) for w in wanted} & open_now) == kinds:
                break  # every app is there; a second window of one has to be opened by hand
        if started:
            time.sleep(SETTLED)
            put(wanted)
    except Exception as error:  # it runs in the background, where nobody would see it fail
        note_error("restoring a workspace", error)


def is_about(command: str) -> bool:
    if (found := RESTORE.match(command)) and not re.search(r"\bwork ?space\b", command):
        return bool(_named(found["a"] or found["b"] or USUAL, load()))  # "open the Steam setup" is about an app
    return any(p.match(command) for p in (SAVE, RESTORE, LIST, DELETE))


def handle_workspaces(text: str, apps: list[App] | None = None) -> Reply | None:
    command = strip_wake_word(text)
    if not is_about(command):
        return None
    if LIST.match(command):
        known = load()
        return Reply(" ".join(f"{n.capitalize()}: {_listed([w['app'] or w['title'][:40] for w in windows])}." for n, windows in known.items()) or "You have no workspaces yet. Open your apps and say: save my workspace as editing.", chat=True)
    if found := SAVE.match(command):
        return save(found["a"] or found["b"] or USUAL, apps if apps is not None else find_apps())
    if found := DELETE.match(command):
        name, known = found["a"] or found["b"] or USUAL, load()
        if (key := _named(name, known)) is None:
            return Reply(f"I have no {name} workspace.")
        del known[key]
        store(known)
        return Reply(f"I deleted your {key} workspace.")
    found = RESTORE.match(command)
    return restore(found["a"] or found["b"] or USUAL, apps if apps is not None else find_apps())
