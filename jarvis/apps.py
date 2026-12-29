"""Find installed apps (pacman, Flatpak, your own) and open them by spoken name."""

import configparser
import difflib
import json
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .focus import switch_to
from .pc import CONFIG_HOME, WINDOWS
from .process import open_detached, open_path
from .steam import installed_games

CONFIG = CONFIG_HOME / "jarvis" / "config.toml"

# What you say -> apps to try, in order. Add your own under [aliases] in config.toml.
DEFAULT_ALIASES = {
    "discord": ["vesktop", "discord"],
    "vesktop": ["vesktop", "discord"],
    "minecraft": ["lunar client", "prism launcher", "minecraft launcher"],
    "epic": ["epic games launcher", "heroic games launcher", "heroic"],
    "epic games": ["epic games launcher", "heroic games launcher", "heroic"],
    "cs2": ["counter strike 2"],
    "tf2": ["team fortress 2"],
    "gta": ["grand theft auto v"],
    "gta 5": ["grand theft auto v"],
    "browser": ["firefox", "zen browser", "brave", "chromium", "google chrome"],
    "files": ["dolphin"],
    "file manager": ["dolphin"],
    "terminal": ["kitty", "konsole"],
    "settings": ["system settings"],
}
if WINDOWS:
    from .windows.words import ALIASES

    DEFAULT_ALIASES |= ALIASES

MATCH_THRESHOLD = 0.75
NUMBERS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}


@dataclass(frozen=True)
class App:
    name: str
    path: Path
    wm_class: str = ""
    about: str = ""
    link: str = ""  # opened instead of the path, for Steam games


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def initials(name: str) -> str:
    """ "gd" for Geometry Dash."""
    return "".join(word[0] for word in normalize(name).split())


def app_dirs() -> list[Path]:
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    data_dirs = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    roots = [
        data_home,
        data_home / "flatpak/exports/share",
        *[Path(d) for d in data_dirs if d],
        Path("/var/lib/flatpak/exports/share"),
    ]
    return [r / "applications" for r in dict.fromkeys(roots)]


def find_apps(dirs: list[Path] | None = None) -> list[App]:
    if WINDOWS and dirs is None:
        from .windows.apps import find_apps as find

        return find()
    apps: dict[str, App] = {}
    seen_ids: set[str] = set()
    for folder in app_dirs() if dirs is None else dirs:
        for path in sorted(folder.rglob("*.desktop")):
            app_id = str(path.relative_to(folder))
            if app_id in seen_ids:  # an earlier folder overrides a later one
                continue
            seen_ids.add(app_id)
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                parser.read(path, encoding="utf-8")
                entry = parser["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError, OSError):
                continue
            hidden = "true" in (entry.get("NoDisplay", "").lower(), entry.get("Hidden", "").lower())
            name = entry.get("Name", "").strip()
            if hidden or not name or entry.get("Type", "Application") != "Application":
                continue
            about = (entry.get("GenericName") or entry.get("Comment") or "").strip()
            wm_class = entry.get("StartupWMClass", "").strip()
            apps.setdefault(normalize(name), App(name, path, wm_class, about))
    if dirs is None:
        for app in find_appimages():
            apps.setdefault(normalize(app.name), app)
        for name, number in installed_games().items():
            window = f"steam_app_{number}"
            game = App(name, Path(window), window, "Game on Steam", f"steam://rungameid/{number}")
            apps.setdefault(normalize(name), game)
    return list(apps.values())


def find_appimages(folders: list[Path] | None = None) -> list[App]:
    """Downloaded AppImages that have no menu entry, such as "Lunar Client-3.4.0.AppImage"."""
    if folders is None:
        folders = [Path.home() / f for f in ("Applications", "AppImages", ".local/bin", "Downloads", "Desktop")]
    found = []
    for folder in folders:
        for path in sorted(folder.glob("*.[aA]pp[iI]mage"), reverse=True):  # newest version first
            name = re.split(r"[-_ ]v?\d|[-_ ](?:x86_64|amd64|linux)", path.stem, flags=re.IGNORECASE)[0]
            name = re.sub(r"[-_]+", " ", name).strip()
            if name and os.access(path, os.X_OK):
                found.append(App(name, path, wm_class=name))
    return found


GUIDE = """\
# ==== HOW TO USE THIS FILE ====
# Remove the # in front of a line to turn it on, change it, and save. Jarvis uses it from your next command.
# ==== END OF HOW TO ====
"""

STARTER_CONFIG = GUIDE + """
[voice]
# mode = "gaming"          # the mode to start in (normally "normal")
# personality = "funny"    # or "classic", "serious", "unhinged", or describe your own: "a tired pirate"
# tenna_personality = "funny"   # the same for the Tenna theme, which normally acts like Tenna
# ultron_personality = "funny"  # and for the Ultron theme
# speak = "sometimes"      # or "always" or "never"
# name = "Tony"            # what Jarvis calls you
# volume = 0.35            # from 0 (silent) to 1 (loudest)
# voice = "alan"           # talk in words (normally "blips"); say "Jarvis, what voices do you have?" to hear the others
# robotic = 0.5            # from 0 (natural voice) to 1 (very robotic)
# ending = "At your service."   # said after every answer, also after typing, but never for Spotify
# casual_ending = false     # say the ending exactly as it is, instead of working it into what he just said
# strict_name = false      # also wake up to words that only sound like his name, such as "Travis"
# name_last = false        # only listen for what comes after his name, not for "open Discord, Jarvis"
# wait = "patient"         # how long he waits when you pause: "quick", "normal" or "patient"
# sick_voice = true        # listen more carefully, and ask when he isn't sure
# conversation = false     # always wait for "Jarvis", even right after an answer
# history = false          # don't write down what he heard and answered
# words = ["Zorchard"]     # unusual names Jarvis should recognize

[brain]
# instructions = "Keep answers short. Call me boss."   # anything he should know about you, or how he should answer
# asks_back = false        # never ask you something back in a chat; he never does it for commands or in games
# briefing = false         # only say hello after "good morning", without the weather, reminders and free games
# free_games = false       # leave the free Epic games out of the briefing
# learn = false            # don't remember things you mention in chats, only what you tell him to
# city = "London"          # for "what's the weather?"
# state = "England"        # or the country, if more than one place has that name
# internet = false         # never go online
# sight = false            # never look at the screen
# keep_loaded = "10m"      # how long the brain stays loaded; "10m" answers faster but uses more
# gentle = false           # don't hold back when something else keeps the PC busy
# graphics_card = false    # leave the graphics card alone; answers take longer
# graphics_card_in_games = true   # use it in gaming mode too: quicker answers, but games may stutter while he thinks

[games]
# clip_key = "F8"          # the key "Jarvis, clip that" presses; use the same one as in Medal
# ignore = ["Wallpaper Engine"]   # these don't turn gaming mode on; Bongo Cat never does
# clip_folder = "~/Videos/Medal"   # where your clips are, if "show my last clip" finds nothing
# summary = false          # don't say how long you played when a game closes
# automatic = false        # only switch modes when you say so

[screen]
# animated = true          # the panel that shows what he hears and does
# theme = "tenna"          # or "jarvis" or "ultron"
# blips = false            # no talking sounds while the text appears (Tenna theme)
# popups = "always"       # how often he pops up: "always", "less" (the usual), "rarely" or "never"
# place = "bottom"         # or "top", "bottom left", "bottom right", "top left", "top right", or a spot such as "30% 10%"
# size = 0.75              # how big he is there, from 0.5 to 1.5
# season = "off"           # no decorations; or one that stays, such as "christmas", "halloween" or "winter"
# animated_in_games = true # keep it in gaming mode too, which uses a little of the graphics card

[game_commands]
# "Terraria: heal me" = ["press H"]   # the game, then what you say in it = the commands to do

[experimental]
# lists = false            # no "add milk to my shopping list"
# math = false             # leave sums and units to the brain
# picks = false            # no coins, dice and "what should I play?"
# notes = false            # no "take a note"
# dictation = false        # no "start dictation"
# read_aloud = false       # no "read this to me"
# countdown = false        # no "how many days until Christmas?"
# clocks = false           # no stopwatch and no "what time is it in Tokyo?"
# downloads = false        # no "tell me when my download is done"
# find_files = false       # no "find my file called castle"
# game_coach = false       # no hints when you say "I'm stuck"
# live_vision = false      # no "watch my screen"
# comments = "calm"        # how often he comments when you say "comment on my game": calm, normal or chatty
# notifications = false    # don't remember notifications for "who just messaged me?"
# announce_messages = true # read new messages out loud
# blender = false          # leave Blender alone, and no "rig this character"
# filming = false          # leave OBS alone, and no "that was funny" while recording
# game_news = false        # no "what's new in Terraria?"
# quiz = false             # no "quiz me on my history notes"
# break_every = 60         # minutes in a game before he suggests a break
# youtube_taste = false     # no "learn what I like from my YouTube"
# screen_time = true       # count how long you use each app, for "what's my screen time today?"

[extras]
# focus_closes = ["discord", "steam", "epic games"]   # what "Jarvis, focus for 30 minutes" closes; [] for nothing
# hands = false            # don't let him click buttons and fill in boxes in your apps
# show_spotify = true      # bring Spotify to the front when he plays something; "open Spotify" always does
# library = ["~/Documents/Notes"]   # folders he may search when you ask what your notes say
# plugins = true           # use the Python files in the plugins folder next to this file; they can do anything you can

[aliases]
# "music" = "spotify"      # what you say = the app to open

[playlists]
# "gym" = "https://open.spotify.com/playlist/..."   # what you call it = the link you copied in Spotify

[routines]
# "get me ready to play" = ["gaming mode", "open Spotify", "open Discord", "open Minecraft"]   # what you say = the commands to do

[when_playing]
# "Terraria" = ["set the volume to 40"]          # done when this game starts
# "Terraria closed" = ["set the volume to 70"]   # and when it closes
"""
FREE_SECTIONS = ("game_commands", "aliases", "playlists", "routines", "when_playing")  # the user picks the names in these


def edit_config(config: Path = CONFIG) -> str:
    """Open the settings in the user's text editor, creating the file the first time."""
    if not config.exists():
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(STARTER_CONFIG)
    elif (text := config.read_text()) != (full := with_new_settings(text)):
        config.write_text(full)
    if WINDOWS:  # which has no usual program for this kind of file
        open_detached(["notepad", str(config)])
    else:
        open_path(str(config))
    return f"Opening {config}. Save it, and Jarvis uses the changes from your next command."


def starter_lines() -> dict[str, dict[str, str]]:
    """The commented line for each setting, by section and name."""
    lines: dict[str, dict[str, str]] = {}
    for line in STARTER_CONFIG.splitlines():
        if line.startswith("["):
            section = lines.setdefault(line.strip("[]"), {})
        elif found := re.match(r"# (\w+) = ", line):
            section[found[1]] = line
    return lines


def with_new_settings(text: str) -> str:
    """Add the instructions, and the lines for settings that are newer than the user's file. They start with #, so nothing changes yet."""
    text = re.sub(r"\A# Jarvis's settings\.[^\n]*\n(?:# Or remove[^\n]*\n)?", "", text)  # how files used to begin
    old_guide = re.compile(r"^# ==== HOW TO USE THIS FILE ====$.*?^# ==== END OF HOW TO ====\n", re.MULTILINE | re.DOTALL)
    text = GUIDE + "\n" + old_guide.sub("", text).lstrip("\n")
    for section, lines in starter_lines().items():
        missing = [line for name, line in lines.items() if not re.search(rf"^[ #]*{name}\s*=", text, re.MULTILINE)]
        header = re.search(rf"^\[{section}\][^\n]*$", text, re.MULTILINE)
        if missing and header:
            text = "\n".join([text[: header.end()], *missing]) + text[header.end() :]
        elif missing:
            text = "\n".join([text.rstrip("\n"), "", f"[{section}]", *missing, ""])
        elif not header and section in FREE_SECTIONS:
            example = STARTER_CONFIG.split(f"[{section}]\n")[1].split("\n\n")[0].rstrip("\n")
            text = "\n".join([text.rstrip("\n"), "", f"[{section}]", example, ""])
    return text


def still_commented(text: str) -> list[str]:
    """Settings the user changed without removing the # in front, so they do nothing."""
    changed = []
    for name, line in ((n, s) for lines in starter_lines().values() for n, s in lines.items()):
        value = r"\s*=\s*(\"[^\"]*\"|\[[^\]]*\]|[^#\s]+)"
        used = re.search(rf"^\s*{name}{value}", text, re.MULTILINE)
        found = re.search(rf"^\s*#\s*{name}{value}", text, re.MULTILINE)
        examples = {re.search(value, line)[1], *OLD_EXAMPLES.get(name, ())}
        if found and not used and found[1] not in examples:
            changed.append(name)
    return changed


WORDS = ("name", "city", "state", "personality", "tenna_personality", "ultron_personality", "instructions", "ending", "clip_key", "clip_folder")  # never a number or true


def set_setting(name: str, words: str, config: Path = CONFIG) -> str:
    """Change one setting in the file, leaving the rest of it alone."""
    name = name.lower()
    homes = {n: section for section, lines in starter_lines().items() for n in lines}
    if name not in homes:
        raise RuntimeError(f'There is no setting called "{name}". You can set: {", ".join(homes)}.')
    if re.fullmatch(r"true|false|\d+(?:\.\d+)?", words) and name not in WORDS:
        value = words
    elif name in ("words", "ignore", "library", "focus_closes"):
        value = json.dumps([w.strip() for w in words.split(",") if w.strip()], ensure_ascii=False)
    else:
        value = json.dumps(words, ensure_ascii=False).replace("\x7f", "")
    config.parent.mkdir(parents=True, exist_ok=True)
    lines = with_new_settings(config.read_text() if config.exists() else STARTER_CONFIG).splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"[{homes[name]}]"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("[")), len(lines))
    ours = range(start + 1, end)
    place = next((i for i in ours if re.match(rf"\s*{name}\s*=", lines[i])), None)
    if place is None:
        place = next((i for i in ours if re.match(rf"\s*#\s*{name}\s*=", lines[i])), None)
    if place is None:  # its line is in another section
        lines.insert(place := start + 1, "")
    lines[place] = f"{name} = {value}"
    text = "\n".join(lines) + "\n"
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise RuntimeError(f"There is a mistake in {config}, so I didn't change it: {error}") from error
    config.write_text(text)
    return f"{name} is now {value}. If Jarvis is running, he uses it from your next command."


def tidy(settings: dict) -> tuple[dict, list[str]]:
    """Put settings that are in the wrong section where they belong. Also returns the ones nobody knows."""
    homes = {name: section for section, lines in starter_lines().items() for name in lines}
    tidied = {k: dict(v) for k, v in settings.items() if isinstance(v, dict)}
    unknown = [k for k in tidied if k not in ("voice", "brain", "games", "screen", "extras", "experimental", *FREE_SECTIONS)]
    places = [(None, {k: v for k, v in settings.items() if not isinstance(v, dict)}), *((k, dict(v)) for k, v in tidied.items())]
    for place, entries in places:
        if place in ("playlists", "routines", "when_playing", "game_commands"):
            continue
        for name, value in entries.items():
            home = homes.get(name)
            # An alias can be called "city" too, so only take what can't be one.
            if place == "aliases" and name not in ("name", "personality") and isinstance(value, (str, list)):
                continue
            if home is None:
                if name not in GONE:
                    unknown.append(name)
            elif home != place:
                tidied.setdefault(home, {}).setdefault(name, value)
                if place:
                    del tidied[place][name]
    return tidied, unknown


def read_config(config: Path = CONFIG) -> tuple[dict, list[str]]:
    """The settings, and the names in the file that aren't settings."""
    if not config.exists():
        return {}, []
    try:
        return tidy(tomllib.loads(config.read_text()))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise RuntimeError(f"There is a mistake in {config}: {error}") from error


GONE = ("ending_in_discord", "character")  # settings of earlier versions, which may still be in the file
OLD_EXAMPLES = {"keep_loaded": ('"30m"', '"1m"')}  # from starter files of earlier versions
_working: dict[Path, dict] = {}


def load_config(config: Path = CONFIG) -> dict:
    """The settings. A mistake made while Jarvis runs leaves him on the last ones that worked."""
    try:
        _working[config] = read_config(config)[0]
    except RuntimeError:
        if config not in _working:
            raise
    return _working[config]


def load_aliases(config: Path = CONFIG) -> dict[str, list[str]]:
    aliases = dict(DEFAULT_ALIASES)
    for spoken, targets in load_config(config).get("aliases", {}).items():
        aliases[normalize(spoken)] = [targets] if isinstance(targets, str) else targets
    return aliases


def match_app(spoken: str, apps: list[App], aliases: dict[str, list[str]], exact: bool = False) -> App | None:
    """Alias, then the app's own name, then (unless exact) the closest-sounding spelling."""
    spoken = normalize(spoken)
    if not spoken:
        return None
    # "Portal two" is written "Portal 2".
    if (digits := " ".join(NUMBERS.get(w, w) for w in spoken.split())) != spoken:
        if found := match_app(digits, apps, aliases, exact=True):
            return found
    by_name = {normalize(a.name): a for a in apps}

    def lookup(name: str) -> App | None:
        if name in by_name:
            return by_name[name]
        # "chrome" finds "Google Chrome"; the shortest name is the closest fit.
        partial = [n for n in by_name if f" {name} " in f" {n} "]
        return by_name[min(partial, key=len)] if partial else None

    def via_alias(name: str) -> App | None:
        return next((a for t in aliases.get(name, []) if (a := lookup(normalize(t)))), None)

    if found := via_alias(spoken) or lookup(spoken):
        return found
    if exact:
        return None
    # Speech recognition may hear "desktop" for "vesktop", or split "you tube".
    options = {n.replace(" ", ""): n for n in [*aliases, *by_name]}
    close = difflib.get_close_matches(spoken.replace(" ", ""), options, n=3, cutoff=MATCH_THRESHOLD)
    for key in close:
        name = options[key]
        if found := by_name.get(name) or via_alias(name):
            return found
    return None


def nicknames(apps: list[App], aliases: dict[str, list[str]]) -> dict[str, str]:
    """What each alias opens on this PC, for example {"minecraft": "Lunar Client"}."""
    meanings = {spoken: match_app(spoken, apps, aliases) for spoken in aliases}
    return {spoken: app.name for spoken, app in meanings.items() if app and normalize(app.name) != spoken}


def launch(app: App, *files: str) -> None:
    """Start it through its own menu entry, or the AppImage itself. Nothing spoken ever reaches a shell.

    files can also be web addresses, for a browser to open.
    """
    if WINDOWS:
        from .windows.process import open_app as start

        start(app, files)
        return
    if app.link:
        command = ["gio", "open", app.link]
    elif app.path.suffix == ".desktop":
        command = ["gio", "launch", str(app.path)]
    else:
        command = [str(app.path)]
    open_detached([*command, *files])


def open_app(app: App, new: bool = False) -> bool:
    """Switch to the app and return True if it is already open, unless a new one was asked for."""
    if switch_to(app.path.stem, app.wm_class, new):
        return True
    launch(app)
    return False
