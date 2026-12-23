"""Bring this copy of Jarvis up to date with one command, or go back to the version before."""

import argparse
import http.client
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request
import zipfile
from pathlib import Path

from .pc import DATA_HOME, WINDOWS, replace

HOME = Path(__file__).resolve().parent.parent
DOWNLOADS = Path.home() / "Downloads"

QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}  # no black window for git

# An installed app can't change its own files. Its Python and libraries stay, and newer versions of Jarvis's own code go here.
# jarvis-boot.py picks the newest. Only when "engine" in pyproject.toml goes up, a new installer is needed.
PUBLIC = "https://github.com/RADSLIME1OnVR/jarvis-app"
NEWEST = f"{PUBLIC}/archive/refs/heads/main.zip"
VERSIONS = DATA_HOME / "jarvis-app" / "versions"  # one folder for each version, because Windows doesn't let go of files in use
IN_USE = VERSIONS / "in-use"  # the name of the folder with the newest one, and on the second line the one before
CODE = DATA_HOME / "jarvis-app" / "code"  # a git copy, made by versions before 1.0.11
BIGGEST = 50_000_000  # bytes of a download
BUNDLE = os.environ.get("JARVIS_BUNDLE", "")  # the folder with the version inside the AppImage


def about(folder: Path = HOME) -> tuple[str, int]:
    """The version of the code in this folder, and which engine it needs."""
    project = tomllib.loads((folder / "pyproject.toml").read_text())
    return project["project"]["version"], project["tool"]["jarvis"]["engine"]


def version() -> str:
    try:
        return about()[0]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "?"


def undo_possible() -> bool:
    if BUNDLE:
        return IN_USE.exists() if not _by_git() else (CODE / ".git" / "jarvis-before-update").exists()
    return _note().exists()


def _by_git() -> bool:
    return (CODE / ".git").exists()


def _git(*words: str) -> str:
    return subprocess.run(["git", "-C", str(HOME), *words], check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def _install() -> None:
    subprocess.run(["bash", str(HOME / "install.sh")], check=True)


def _starts() -> bool:
    """Whether the installed version can at least load."""
    python = HOME / ".venv" / "bin" / "python"
    return subprocess.run([str(python), "-c", "import jarvis.main, jarvis.brain, jarvis.listen, jarvis.voice"]).returncode == 0


def _in_code(*words: str) -> str:
    done = subprocess.run(["git", "-C", str(CODE), *words], capture_output=True, text=True, **QUIET)
    if done.returncode:
        raise RuntimeError(done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "git didn't work")
    return done.stdout.strip()


def _code_starts(folder: Path) -> bool:
    parts = "main, brain, listen, voice, app.window"
    test = f"import sys; sys.path.insert(0, {str(folder)!r}); " + "; ".join(f"import jarvis.{p.strip()}" for p in parts.split(","))
    return subprocess.run([sys.executable, "-X", "utf8", "-c", test], stdout=subprocess.DEVNULL, **QUIET).returncode == 0


def _in_use() -> list[str]:
    """The folder of the version in use and of the one before, as far as there are any."""
    try:
        return [name for name in IN_USE.read_text().split() if (VERSIONS / name / "pyproject.toml").exists()]
    except OSError:
        return []


def _wrong_engine(new: str) -> str:
    where = f" Get it from {PUBLIC} and open it."
    return f"Version {new} needs {'a new installer' if WINDOWS else 'a new AppImage'}, because its libraries changed.{where}"


def download_app() -> str:
    """Get the newest code from the public page. It needs no git and no account. Keep it only if it works with this app."""
    try:
        with urllib.request.urlopen(NEWEST, timeout=30) as answer:
            packed = answer.read(BIGGEST + 1)
    except (OSError, http.client.HTTPException) as error:
        raise RuntimeError(f"I couldn't download the new version. Is the internet working? ({error})") from None
    VERSIONS.mkdir(parents=True, exist_ok=True)
    before = _in_use()
    with tempfile.TemporaryDirectory(dir=VERSIONS, prefix="new-", ignore_cleanup_errors=True) as folder:
        try:
            with zipfile.ZipFile(io.BytesIO(packed)) as archive:
                archive.extractall(folder)
            found = next(Path(folder).glob("*/pyproject.toml")).parent
            new, engine = about(found)
        except (zipfile.BadZipFile, StopIteration, KeyError, tomllib.TOMLDecodeError):
            raise RuntimeError("What I downloaded isn't a version of Jarvis, so I kept the one you had.") from None
        packed_version, ours = about(Path(BUNDLE))
        now = max([packed_version, *(about(VERSIONS / name)[0] for name in before[:1])], key=_order)
        if _order(new) <= _order(now):
            return f"You already have the newest version, {now}."
        if engine != ours:
            return _wrong_engine(new)
        if not _code_starts(found):
            return f"Version {new} doesn't start on this PC, so I kept the one you had."
        name = f"{new}-{int(time.time())}"
        replace(found, VERSIONS / name)
    _use([name, *before[:1]])
    for old in VERSIONS.iterdir():
        if old.is_dir() and old.name not in _in_use():
            shutil.rmtree(old, ignore_errors=True)
    return f"Version {new} is ready. Restart Jarvis to use it."


def _use(names: list[str]) -> None:
    """The newest version, and maybe the one before it. This one keeps running, so nothing is removed here."""
    note = IN_USE.with_suffix(".new")
    note.write_text("\n".join(names))
    replace(note, IN_USE)


def update_app() -> str:
    """Get the newest code for the installed app, and keep it only if it works with this one."""
    if not _by_git():
        return download_app()
    before = _in_code("rev-parse", "HEAD")
    try:
        _in_code("fetch", "--quiet", "--depth", "1", "origin", "main")
        _in_code("reset", "--quiet", "--hard", "FETCH_HEAD")  # nobody but this program writes there
    except RuntimeError as error:
        raise RuntimeError(f"I couldn't reach GitHub, or it doesn't know you on this PC. Run gh auth login in a terminal, then try again. ({error})") from None
    now = _in_code("rev-parse", "HEAD")
    if now == before:
        return f"You already have the newest version, {about(CODE)[0]}."

    def back() -> None:
        _in_code("reset", "--quiet", "--hard", before)

    new, engine = about(CODE)
    if engine != about(Path(BUNDLE))[1]:
        back()
        return _wrong_engine(new)
    if not _code_starts(CODE):
        back()
        return f"Version {new} doesn't start on this PC, so I kept the one you had."
    (CODE / ".git" / "jarvis-before-update").write_text(before)
    return f"Version {new} is ready. Restart Jarvis to use it."


def _order(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def undo_app() -> str:
    note = CODE / ".git" / "jarvis-before-update"
    if not _by_git():
        if not IN_USE.exists():
            return "There is no update to undo."
        if before := _in_use()[1:]:
            _use(before)
        else:  # the version that was installed came before it
            IN_USE.unlink()
    elif not note.exists():
        return "There is no update to undo."
    elif before := note.read_text().strip():
        _in_code("reset", "--quiet", "--hard", before)
        note.unlink()
    else:
        CODE.rename(CODE.with_name(f"code-old-{int(time.time())}"))
    return "Jarvis is back to the version from before the last update. Restart him to use it."


def newest_zip() -> Path | None:
    zips = [p for p in DOWNLOADS.glob("jarvis*.zip") if zipfile.is_zipfile(p)]
    return max(zips, key=lambda p: p.stat().st_mtime, default=None)


def update(zip_path: Path | None = None) -> str:
    """Use git when Jarvis was cloned, otherwise the newest jarvis zip in Downloads."""
    if zip_path is None and (HOME / ".git").exists():
        before = _git("rev-parse", "HEAD")
        _git("pull", "--ff-only")
        if _git("rev-parse", "HEAD") != before:
            _note().write_text(before)
        _install()
        if _starts():
            return "Jarvis is up to date. If something broke, go back with: jarvis update --undo"
        if _git("rev-parse", "HEAD") == before:
            return "Jarvis is up to date, but it doesn't start. The error is above."
        undo()
        return "The new version doesn't start, so I went back to the one you had. The error is above."
    source = zip_path or newest_zip()
    if source is None:
        return f"I found no jarvis zip in {DOWNLOADS}. Download the new version there, then run this again."
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(source) as archive:
            archive.extractall(folder)
        installer = next(Path(folder).glob("**/install.sh"), None)
        if installer is None:
            return f"{source.name} isn't a Jarvis download."
        subprocess.run(["bash", str(installer)], check=True)
    return f"Updated Jarvis from {source.name}."


def _note() -> Path:
    """Where the version from before the last update is written down."""
    return HOME / ".git" / "jarvis-before-update"


def undo() -> str:
    if not _note().exists():
        return "There is no update to undo."
    # --keep refuses to throw away changes someone made to the files themselves.
    _git("reset", "--keep", _note().read_text().strip())
    _note().unlink()
    _install()
    return "Jarvis is back to the version from before the last update. To get the newest again: jarvis update"


def run(words: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="jarvis update", description="Get the newest version of Jarvis.")
    parser.add_argument("zip", nargs="?", type=Path)
    parser.add_argument("--undo", action="store_true", help="go back to the version from before the last update")
    args = parser.parse_args(words)
    try:
        if BUNDLE:
            print(undo_app() if args.undo else update_app())
        else:
            print(undo() if args.undo else update(args.zip))
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"That didn't work: {error}")
