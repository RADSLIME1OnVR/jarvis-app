"""One file with everything he knows about the user, to bring to another PC. It works between Linux and Windows."""

import json
import re
import time
import tomllib
import zipfile
from pathlib import Path

from .apps import CONFIG, set_setting
from .commands import Reply
from .folders import special
from .pc import DATA_HOME, STATE_HOME, replace

SAVE = re.compile(r"^(?:please |can you |could you )*(?:(?:make|create|save|do) (?:a |me a )?(?:new )?back ?up(?: (?:of|for) (?:yourself|your (?:settings|memory)|my settings|everything|jarvis|tenna|ultron))?|back ?up (?:yourself|your (?:settings|memory)|my settings|everything|jarvis|tenna|ultron|your settings and memory)|back yourself up)$")
LOAD = re.compile(r"^(?:please |can you |could you )*(?:(?:load|restore|use|open) (?:my |the |a |your )?back ?up|(?:move|bring) (?:you|yourself|everything) (?:over )?(?:to|from) (?:my |a |the )?(?:new|other|old) (?:pc|computer|laptop))$")
_folder = CONFIG.parent
# The name in the backup, and where it lives here. Nothing else is ever unpacked.
FILES = {
    "config.toml": CONFIG,
    "memory.json": _folder / "memory.json",
    "chat.json": _folder / "chat.json",
    "workspaces.json": _folder / "workspaces.json",
    "heard.json": _folder / "heard.json",
    "own_voice.json": _folder / "own_voice.json",
    "lists.json": DATA_HOME / "jarvis" / "lists.json",
    "timers.json": STATE_HOME / "jarvis" / "timers.json",
}
FOLDERS = {
    "tenna": (_folder / "tenna", (".png", ".webp", ".gif", ".json")),
    "blips": (_folder / "blips", (".wav", ".mp3", ".ogg", ".flac", ".opus")),
    "plugins": (_folder / "plugins", (".py",)),
}
BEFORE = STATE_HOME / "jarvis" / "before-loading.zip"
MARK = "jarvis-backup.json"
BIGGEST, MOST = 100 * 1024 * 1024, 2000
NAME = re.compile(r"[^/\\:*?\"<>|\x00-\x1f]{1,120}")


def save(file: Path) -> str:
    """Write the backup. An older one with this name is only replaced once the new one is complete."""
    kept = []
    new = file.with_name(file.name + ".new")
    new.parent.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(new, "w", zipfile.ZIP_DEFLATED) as pack:
            pack.writestr(MARK, json.dumps({"version": 1, "made": time.strftime("%Y-%m-%d %H:%M")}))
            for name, path in FILES.items():
                if path.is_file():
                    pack.write(path, name)
                    kept.append(name)
            for name, (folder, endings) in FOLDERS.items():
                for one in sorted(folder.iterdir()) if folder.is_dir() else ():
                    if one.is_file() and one.suffix.lower() in endings:
                        pack.write(one, f"{name}/{one.name}")
                        kept.append(name)
        new.chmod(0o600)  # it holds personal things
        replace(new, file)
    finally:
        new.unlink(missing_ok=True)
    if not kept:
        return f"Saved {file.name}, but there is nothing in it yet."
    return f"Saved {file.name} in {file.parent.name}. It holds what I remember about you, so don't share it."


def _read(file: Path) -> dict[str, bytes]:
    """Everything in the backup that belongs there, checked."""
    wrong = RuntimeError("That isn't a Jarvis backup, or it is damaged.")
    found, size = {}, 0
    try:
        with zipfile.ZipFile(file) as pack:
            if MARK not in pack.namelist() or len(pack.namelist()) > MOST:
                raise wrong
            for one in pack.infolist():
                folder, _, name = one.filename.rpartition("/")
                known = one.filename in FILES or (folder in FOLDERS and NAME.fullmatch(name) and not name.startswith(".") and Path(name).suffix.lower() in FOLDERS[folder][1])
                if not known:
                    continue
                with pack.open(one) as part:
                    data = part.read(BIGGEST - size + 1)
                size += len(data)
                if size > BIGGEST:
                    raise RuntimeError("That backup is too big.")
                found[one.filename] = data
        for name, data in found.items():
            if name.endswith(".toml"):
                tomllib.loads(data.decode("utf-8"))
            elif name.endswith(".json"):
                json.loads(data)
    except (OSError, zipfile.BadZipFile, ValueError, NotImplementedError, EOFError) as error:
        raise wrong from error
    return found


def _put(found: dict[str, bytes]) -> None:
    for name, data in found.items():
        folder, _, only = name.rpartition("/")
        path = FOLDERS[folder][0] / only if folder else FILES[name]
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_name(path.name + ".new")
        new.write_bytes(data)
        replace(new, path)


def load(file: Path) -> str:
    """Use the backup here. What was here before is kept, for undo. Call it while he isn't listening, because he writes to these files."""
    found = _read(file)
    if not found:
        raise RuntimeError("There is nothing in that backup.")
    if file != BEFORE:
        save(BEFORE)
    _put(found)
    if any(name.startswith("plugins/") for name in found):  # they can do anything, so the user turns them on again
        set_setting("plugins", "false")
        return "Loaded your backup. Your plugins are here too, but turned off until you turn them on again."
    return "Loaded your backup."


def undo_possible() -> bool:
    return BEFORE.is_file()


def undo() -> str:
    """Back to how it was before loading."""
    found = _read(BEFORE)
    for name, path in FILES.items():
        if name not in found:
            path.unlink(missing_ok=True)
    _put(found)
    BEFORE.unlink()
    return "Everything is as it was before you loaded the backup."


def handle(command: str, said: str) -> Reply | None:
    if LOAD.match(command):
        return Reply("Open my app, go to Updates, and press Load a backup. Pick the file you saved on the other PC.")
    if not SAVE.match(command):
        return None
    try:
        return Reply(save((special("documents") or Path.home()) / f"Jarvis backup {time.strftime('%Y-%m-%d')}.zip"))
    except OSError:
        return Reply("I couldn't save the backup in your Documents folder.")
