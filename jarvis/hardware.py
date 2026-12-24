"""Headset or speakers, Bluetooth, screen brightness, and locking or shutting down the PC."""

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from jeepney import DBusAddress, MessageType, Properties, new_method_call
from jeepney.io.blocking import open_dbus_connection

from . import ask
from .commands import Reply
from .pc import WINDOWS

HEADSET = r"head ?sets?|head ?phones?|ear ?(?:buds?|phones?|pods?)|air ?pods?"
SPEAKERS = r"speakers?"
SCREEN = r"monitor|tv|television|hdmi|display ?port"
DEVICE = rf"(?P<kind>{HEADSET}|{SPEAKERS}|{SCREEN})"
MIC = r"(?:mic|mike|microphone)"
SOUND = r"(?:sound|audio|output|music)"
OUTPUT = [
    re.compile(rf"^(?:please )?(?:switch|change|go|swap)(?: (?:the |my )?{SOUND})?(?: back)?(?: over)? to (?:the |my )?{DEVICE}$"),
    re.compile(rf"^(?:please )?(?:use|play (?:the |my )?{SOUND} (?:on|through|over|from)) (?:the |my )?{DEVICE}$"),
    re.compile(rf"^(?:please )?(?:switch|change|set|move|put) (?:the |my )?{SOUND}(?: output)?(?: over)? (?:to|on) (?:the |my )?(?P<name>.+)$"),
]
INPUT = re.compile(rf"^(?:please )?(?:switch|change|set) (?:the |my )?{MIC}(?: over)? to (?:the |my )?(?P<name>.+)$")
LIST = re.compile(rf"^(?:(?:what|which) (?:(?:sound|audio) (?:devices|outputs)|speakers|microphones|mics) (?:do i have|are there|can i use)|(?:list|show)(?: me)?(?: my| the)? (?:sound|audio) (?:devices|outputs))$")  # fmt: skip
BLUETOOTH = re.compile(r"^(?:please )?(?:(?:turn|switch) (?P<a>on|off) (?:the |my )?blue ?tooth|(?:turn|switch) (?:the |my )?blue ?tooth (?P<b>on|off)|(?P<c>enable|disable) (?:the |my )?blue ?tooth|blue ?tooth (?P<d>on|off))$")  # fmt: skip
PAIR = re.compile(r"^(?:please )?(?P<do>connect|disconnect)(?: (?:to|from))? (?:the |my )?(?P<name>.+)$")
TENS = {w: 10 * n for n, w in enumerate("zero ten twenty thirty forty fifty sixty seventy eighty ninety".split())} | {"a hundred": 100, "one hundred": 100, "hundred": 100, "max": 100, "maximum": 100, "full": 100, "half": 50}  # fmt: skip
LEVEL = rf"(?P<level>\d+|{'|'.join(sorted(TENS, key=len, reverse=True))})(?: percent)?"
BRIGHT = r"(?:the |my )?(?:screen |monitor |display )?brightness"
BRIGHTNESS = re.compile(rf"^(?:(?:set|turn|put|change) )?{BRIGHT}(?: (?:up|down))? (?:to |at )?{LEVEL}$")
DIMMER = r"(?:the |my )?(?:screen|monitor|display|it)"
STEP = re.compile(rf"^(?:turn {BRIGHT} (?P<a>up|down)|turn (?P<b>up|down) {BRIGHT}|(?P<c>raise|increase|lower|decrease) {BRIGHT}|(?:make )?{DIMMER} (?P<d>brighter|darker|dimmer)|(?P<e>dim|brighten) {DIMMER}|{BRIGHT} (?P<f>up|down)|(?P<g>brighter|dimmer|darker))$")  # fmt: skip
PC = r"(?:the |my |this )?(?:pc|p c|computer|laptop|machine|system)"
LOGOUT = re.compile(rf"^(?:please )?(?:log ?out|log me out|sign ?out|sign me out|log off)(?: of (?:{PC}|kde|plasma|windows))?$")
TRASH = re.compile(r"^(?:please )?(?:empty|clear|clean out|take out) (?:the |my )?(?:trash|recycle bin|bin|trash can|garbage)$")
PAD = r"(?:controller|game ?pad|head ?sets?|head ?phones?|ear ?buds?|mouse|keyboard|laptop|pc|computer)"
BATTERY = re.compile(rf"^(?:(?:how much|what s|what is|whats)(?: the)? (?:battery|charge)(?: (?:life|level|percentage))?(?: (?:does|do|is|of|on|left|in|s))*(?: (?:the|my))?(?: (?P<a>{PAD}))?(?: (?:have|has|got|left|at|have left))*|(?:check |how is |how s )?(?:the |my )?(?P<b>{PAD})(?: s)? battery(?: (?:level|life|percentage))?|is (?:the |my )?(?P<c>{PAD}) (?:charged|almost dead|dead|low|charging|dying))$")
LOCK = re.compile(rf"^(?:please )?lock (?:{PC}|(?:the |my )?screen)$")
SLEEP = re.compile(rf"^(?:please )?(?:put {PC} to sleep|suspend {PC}|sleep {PC})$")
POWER = re.compile(rf"^(?:please )?(?P<sure>yes |really )?(?:(?:shut ?down|shut off|turn off|power off|power down|(?P<again>restart|reboot)) {PC}|(?:shut|turn|power) {PC} (?:down|off))$")  # fmt: skip

@dataclass(frozen=True)
class Device:
    id: str
    name: str
    kind: str = ""  # what the system says it is: headset, speaker, hdmi, or nothing
    current: bool = False


def hardware(command: str) -> Callable[[], Reply] | None:
    """The action for this command, not done yet."""
    if found := POWER.match(command):
        what = "restart" if found["again"] else "off"
        return (lambda: _power(what)) if found["sure"] else lambda: _ask_first(what)
    if LOGOUT.match(command):
        return lambda: ask.first("Should I really log you out? Save your work first.", lambda: _power("log out"), "OK, you stay logged in.")
    if TRASH.match(command):
        return lambda: ask.first("Should I empty the trash? The files in it are gone then.", _empty_trash, "OK, I'll leave it.")
    if found := BATTERY.match(command):
        return lambda: battery(found["a"] or found["b"] or found["c"] or "")
    if LOCK.match(command):
        return lambda: _tell(lock(), "Locked.", "I couldn't lock the PC.")
    if SLEEP.match(command):
        return lambda: _tell(sleep(), "Good night.", "I couldn't put the PC to sleep.")
    if found := BLUETOOTH.match(command):
        on = (found["a"] or found["b"] or found["c"] or found["d"]) in ("on", "enable")
        return lambda: Reply(bluetooth(on))
    if found := BRIGHTNESS.match(command):
        return lambda: brightness(_number(found["level"]), 0)
    if found := STEP.match(command):
        up = next(g for g in found.groups() if g) in ("up", "raise", "increase", "brighter", "brighten")
        return lambda: brightness(None, 15 if up else -15)
    if LIST.match(command):
        return _list_devices
    if found := INPUT.match(command):
        return lambda: _switch(found["name"], True)
    for pattern in OUTPUT:
        if found := pattern.match(command):
            words = found.groupdict()
            return lambda: _switch(words.get("kind") or words.get("name"), False)
    if (found := PAIR.match(command)) and (re.search(rf"\b(?:{HEADSET}|{SPEAKERS}|controller|game ?pad|keyboard|mouse|blue ?tooth)$", found["name"]) or known_bluetooth(found["name"])):
        return lambda: Reply(connect(re.sub(r"^(?:blue ?tooth )| blue ?tooth$", "", found["name"]), found["do"] == "connect"))
    return None


def _number(level: str) -> int:
    return min(100, int(TENS.get(level, level)))


def _tell(worked: bool, words: str, problem: str) -> Reply:
    return Reply(words, important=False) if worked else Reply(problem)


# ---- power


def _ask_first(what: str) -> Reply:
    return ask.first(f"Should I really {'restart' if what == 'restart' else 'shut down'} the PC?", lambda: _power(what), "OK, I'll leave it on.")


def _power(what: str) -> Reply:
    ask.forget()
    return Reply({"restart": "See you in a moment.", "log out": "See you soon."}.get(what, "Goodbye.")) if power(what) else Reply("The PC didn't let me do that.")


# ---- the trash and batteries


def _empty_trash() -> Reply:
    ask.forget()
    return Reply("The trash is empty.") if empty_trash() else Reply("I couldn't empty the trash.")


def empty_trash() -> bool:
    return subprocess.run(["gio", "trash", "--empty"], capture_output=True, timeout=60, check=False).returncode == 0


UPOWER = "org.freedesktop.UPower"
KINDS = {2: "computer", 5: "mouse", 6: "keyboard", 12: "controller", 17: "headset", 18: "speakers", 19: "headset"}  # its numbers for devices


def batteries() -> list[tuple[str, str, int, bool]]:
    """Name, kind, percent and whether it is charging, for everything that has a battery."""
    found = []
    with open_dbus_connection(bus="SYSTEM") as bus:
        for path in _call(bus, UPOWER, "/org/freedesktop/UPower", UPOWER, "EnumerateDevices")[0]:
            about = _call(bus, UPOWER, path, "org.freedesktop.DBus.Properties", "GetAll", "s", f"{UPOWER}.Device")[0]
            kind = about["Type"][1]
            if kind == 1 or not about.get("IsPresent", ("b", True))[1]:  # 1 is the plug in the wall
                continue
            name = about.get("Model", ("s", ""))[1]
            sort = "controller" if re.search(r"controller|gamepad|dualsense|dualshock|joy-?con|xbox", name, re.IGNORECASE) else KINDS.get(kind, "")
            found.append((name or sort or "something", sort, round(about["Percentage"][1]), about.get("State", ("u", 0))[1] == 1))
    return found


def battery(wanted: str) -> Reply:
    try:
        known = batteries()
    except (OSError, KeyError, ValueError, RuntimeError, IndexError) as error:
        print(f"Reading the batteries failed: {error}", flush=True)
        known = []
    kind = "headset" if re.fullmatch(HEADSET, wanted) else "controller" if wanted in ("gamepad", "game pad") else "computer" if re.fullmatch(PC, wanted) else wanted
    fitting = [b for b in known if not kind or b[1] == kind]
    if not fitting:
        return Reply(f"I can't see a battery level for {'the ' + wanted if wanted else 'anything on this PC'}. Not every device tells the PC.", chat=True)
    return Reply(" ".join(f"{'The PC' if sort == 'computer' else name} is at {percent} percent{' and charging' if charging else ''}." for name, sort, percent, charging in fitting), chat=True)


# ---- sound devices


def _kind(device: Device) -> str:
    """headset, speakers or screen, from what the system says or else from the name."""
    for words in (device.kind.lower(), device.name.lower()):
        if re.search(r"head|\bear|pods|buds|hands-?free|cloud|arctis|kraken", words):
            return "headset"
        if re.search(r"hdmi|displayport|monitor|\btv\b|digital display|nvidia|radeon", words):
            return "screen"
        if re.search(r"speaker|analog|line|built-?in|internal|soundbar", words):
            return "speakers"
    return ""


def pick(wanted: str, devices: list[Device]) -> list[Device]:
    """The devices that fit the words, those with that name first."""
    words = wanted.lower().split()
    if named := [d for d in devices if all(w in re.findall(r"\w+", d.name.lower()) for w in words)]:
        return named
    asked = next((kind for kind, pattern in (("headset", HEADSET), ("speakers", SPEAKERS), ("screen", SCREEN)) if re.fullmatch(pattern, wanted)), None)
    return [d for d in devices if asked and _kind(d) == asked]


def _short(name: str) -> str:
    """ "Speakers (Realtek(R) Audio)" and "HyperX Cloud II Analog Stereo" as somebody would say them."""
    return re.sub(r"\((?:R|TM)\)|\s+(?:Analog Stereo|Digital Stereo.*|Stereo|Mono)$", "", name).strip()


def _switch(wanted: str, microphone: bool) -> Reply:
    what = "microphone" if microphone else "sound"
    try:
        known = devices(microphone)
        fitting = pick(wanted, known)
        if not fitting:
            names = ", ".join(_short(d.name) for d in known)
            return Reply(f"I can't tell which one is the {wanted}. I can switch the {what} to: {names}. Say a word from its name." if known else f"I found nothing to switch the {what} to.")
        if len(fitting) > 1 and not (others := [d for d in fitting if not d.current])[1:]:
            fitting = others or fitting  # two of the kind, and one is already on
        if len(fitting) > 1:
            return Reply(f"Which one: {' or '.join(_short(d.name) for d in fitting)}? Say: switch the {what} to, and a word from its name.")
        use(fitting[0], microphone)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
        print(f"Switching the {what} failed: {error}", flush=True)
        return Reply(f"I couldn't switch the {what}.")
    return Reply(f"The {what} now {'comes from' if microphone else 'goes to'} {_short(fitting[0].name)}.")


def _list_devices() -> Reply:
    try:
        lines = [f"{title}: {', '.join(_short(d.name) + (' (on now)' if d.current else '') for d in devices(mic)) or 'none'}." for title, mic in (("Sound", False), ("Microphones", True))]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return Reply("I couldn't look at the sound devices.")
    return Reply(" ".join(lines), chat=True)


def _pactl(*words: str) -> str:
    return subprocess.run(["pactl", *words], capture_output=True, text=True, check=True, timeout=5).stdout


def devices(microphone: bool) -> list[Device]:
    kind = "source" if microphone else "sink"
    now = _pactl(f"get-default-{kind}").strip()
    found = []
    for one in json.loads(_pactl("--format=json", "list", f"{kind}s")):
        about = one.get("properties", {})
        if about.get("device.class") == "monitor" or one["name"].endswith(".monitor"):
            continue  # a recording of the speakers, not a microphone
        ports = {p["name"]: p.get("type", "") for p in one.get("ports", []) if isinstance(p, dict)}
        type_ = about.get("device.form_factor") or ports.get(one.get("active_port"), "") or about.get("device.profile.name", "")
        found.append(Device(one["name"], one.get("description") or one["name"], "" if type_.lower() in ("unknown", "internal") else type_, one["name"] == now))
    return found


def use(device: Device, microphone: bool) -> None:
    _pactl(f"set-default-{'source' if microphone else 'sink'}", device.id)


# ---- Bluetooth, through BlueZ

BLUEZ, ADAPTER, PAIRED = "org.bluez", "org.bluez.Adapter1", "org.bluez.Device1"


def _bluez(bus) -> dict:
    question = new_method_call(DBusAddress("/", BLUEZ, "org.freedesktop.DBus.ObjectManager"), "GetManagedObjects")
    answer = bus.send_and_get_reply(question, timeout=5)
    if answer.header.message_type is MessageType.error:
        raise OSError(str(answer.body))
    return answer.body[0]


NO_BLUETOOTH = "I found no Bluetooth on this PC."


def bluetooth(on: bool) -> str:
    try:
        with open_dbus_connection(bus="SYSTEM") as bus:
            adapters = [path for path, parts in _bluez(bus).items() if ADAPTER in parts]
            if not adapters:
                return NO_BLUETOOTH
            for path in adapters:
                answer = bus.send_and_get_reply(Properties(DBusAddress(path, BLUEZ, ADAPTER)).set("Powered", "b", on), timeout=10)
                if answer.header.message_type is MessageType.error:
                    return "Bluetooth didn't let me do that."
    except (OSError, KeyError, ValueError, RuntimeError):
        return NO_BLUETOOTH
    return f"Bluetooth is {'on' if on else 'off'}."


def _paired(bus) -> dict[str, tuple[str, bool, str]]:
    """Path: name, whether it is connected, and what it is."""
    parts = {path: parts[PAIRED] for path, parts in _bluez(bus).items() if PAIRED in parts}
    return {p: (d["Alias"][1], d["Connected"][1], d.get("Icon", ("s", ""))[1]) for p, d in parts.items() if d.get("Paired", ("b", False))[1]}


def _fits(wanted: str, name: str, icon: str) -> bool:
    words = re.findall(r"\w+", name.lower())
    kinds = {"headset": HEADSET, "headphones": HEADSET, "card": SPEAKERS, "gaming": r"(?:game ?)?(?:controller|pad)", "keyboard": "keyboard", "mouse": "mouse"}
    return all(w in words for w in wanted.split()) or any(k in icon and re.fullmatch(pattern, wanted) for k, pattern in kinds.items())


def known_bluetooth(wanted: str) -> bool:
    if WINDOWS:
        return False
    try:
        with open_dbus_connection(bus="SYSTEM") as bus:
            return any(_fits(wanted, name, icon) for name, _, icon in _paired(bus).values())
    except (OSError, KeyError, ValueError, RuntimeError):
        return False


def connect(wanted: str, on: bool) -> str:
    try:
        with open_dbus_connection(bus="SYSTEM") as bus:
            paired = _paired(bus)
            fitting = [(path, name) for path, (name, now, icon) in paired.items() if _fits(wanted, name, icon)]
            if not fitting:
                names = ", ".join(name for name, *_ in paired.values())
                return f"I don't know which one is the {wanted}. Paired are: {names}." if names else "Nothing is paired yet. Pair it once in the Bluetooth settings, then I can connect it."
            if len(fitting) > 1:
                return f"Which one: {' or '.join(name for _, name in fitting)}?"
            path, name = fitting[0]
            print(f"{'Connecting to' if on else 'Disconnecting'} {name}...", flush=True)
            answer = bus.send_and_get_reply(new_method_call(DBusAddress(path, BLUEZ, PAIRED), "Connect" if on else "Disconnect"), timeout=25)
            if answer.header.message_type is MessageType.error:
                return f"I couldn't {'connect to' if on else 'disconnect'} {name}. Is it turned on and near the PC?"
    except TimeoutError:
        return f"The {wanted} didn't answer. Is it turned on and near the PC?"
    except (OSError, KeyError, ValueError, RuntimeError):
        return NO_BLUETOOTH
    return f"{name} is {'connected' if on else 'disconnected'}."


# ---- brightness, locking and power, through KDE

KDE_BRIGHTNESS = "org.kde.ScreenBrightness"


def _call(bus, name: str, path: str, interface: str, method: str, kinds: str = "", *values):
    answer = bus.send_and_get_reply(new_method_call(DBusAddress(path, name, interface), method, *([kinds, values] if kinds else [])), timeout=5)
    if answer.header.message_type is MessageType.error:
        raise OSError(str(answer.body))
    return answer.body


def brightness(level: int | None, step: int) -> Reply:
    """Set it, or change it by a step. Every screen that can be changed follows."""
    try:
        levels = change_brightness(level, step)
    except (OSError, KeyError, ValueError, RuntimeError, IndexError) as error:
        print(f"Changing the brightness failed: {error}", flush=True)
        levels = []
    if not levels:
        return Reply("I can't change the brightness of this screen. Many monitors only allow it after you turn on DDC/CI in their own menu.")
    return Reply(f"Brightness {max(levels)} percent.", important=False)


def change_brightness(level: int | None, step: int) -> list[int]:
    get = "org.freedesktop.DBus.Properties"
    done = []
    with open_dbus_connection(bus="SESSION") as bus:
        root = "/org/kde/ScreenBrightness"
        for name in _call(bus, KDE_BRIGHTNESS, root, get, "Get", "ss", KDE_BRIGHTNESS, "DisplaysDBusNames")[0][1]:
            path, one = f"{root}/{name}", f"{KDE_BRIGHTNESS}.Display"
            now, most = (_call(bus, KDE_BRIGHTNESS, path, get, "Get", "ss", one, what)[0][1] for what in ("Brightness", "MaxBrightness"))
            wanted = max(0, min(100, level if level is not None else round(100 * now / most) + step))
            _call(bus, KDE_BRIGHTNESS, path, one, "SetBrightness", "iu", round(most * wanted / 100), 0)
            done.append(wanted)
    return done


def lock() -> bool:
    return subprocess.run(["loginctl", "lock-session"], capture_output=True, timeout=5, check=False).returncode == 0


def sleep() -> bool:
    return subprocess.run(["systemctl", "suspend"], capture_output=True, timeout=10, check=False).returncode == 0


def power(what: str) -> bool:
    """KDE asks the apps to close first, so one with unsaved work can still stop it."""
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            _call(bus, "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", {"restart": "logoutAndReboot", "log out": "logout"}.get(what, "logoutAndShutdown"))
        return True
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        print(f"KDE didn't shut down: {error}", flush=True)
        return False


if WINDOWS:
    from .windows.hardware import batteries, bluetooth, change_brightness, connect, devices, empty_trash, lock, power, sleep, use  # noqa: F811
