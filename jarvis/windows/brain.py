"""Install and start Ollama."""

import os
import shutil
import subprocess
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

HOME = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama"
INSTALLER = "https://ollama.com/download/OllamaSetup.exe"
# Windows itself checks that the file is unchanged and really comes from the makers of Ollama. Their own script looks for the same name.
CHECK = "$s = Get-AuthenticodeSignature -LiteralPath $env:JARVIS_FILE; if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch '(^|, )O=Ollama Inc\\.(,|$)') { exit 1 }"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find() -> str | None:
    if str(HOME) not in os.environ["PATH"]:
        os.environ["PATH"] += os.pathsep + str(HOME)  # an open program doesn't see that an installer changed this
    return shutil.which("ollama")


def card_memory() -> int:
    """Memory of the biggest graphics card in MB, from any maker, as its driver told Windows."""
    import winreg

    sizes = [0]
    cards = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    for number in range(16):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{cards}\{number:04}") as key:
                size = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0]
                sizes.append((int.from_bytes(size, "little") if isinstance(size, bytes) else size) // 1024**2)
        except OSError:  # not every number is a card, and some are not for us to read
            pass
    return max(sizes)


def genuine(file: Path) -> bool:
    return not subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", CHECK], env=os.environ | {"JARVIS_FILE": str(file)}, creationflags=HIDDEN).returncode


def install(got_so_far: Callable[[int, int], None], installing: Callable[[], None]) -> None:
    """Download Ollama from its own site and install it without any windows."""
    with tempfile.TemporaryDirectory(prefix="jarvis-", ignore_cleanup_errors=True) as folder:
        file = Path(folder) / "OllamaSetup.exe"
        with urllib.request.urlopen(INSTALLER, timeout=60) as answer, file.open("wb") as output:
            total, got = int(answer.headers.get("Content-Length") or 0), 0
            while piece := answer.read(1 << 20):
                output.write(piece)
                got += len(piece)
                got_so_far(got, max(total, got))
        if got < total:
            raise RuntimeError("The download of Ollama stopped early.")
        installing()
        if not genuine(file):
            raise RuntimeError("Windows couldn't confirm that the download of Ollama is genuine, so it wasn't installed.")
        quiet = HOME.parents[1] / "Ollama" / "upgraded"  # with this, Ollama doesn't open its own window
        quiet.parent.mkdir(parents=True, exist_ok=True)
        quiet.touch()
        result = subprocess.run([str(file), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"]).returncode
    if result or not find():
        raise RuntimeError(f"Ollama's installer stopped with number {result}.")


def start() -> None:
    app = HOME / "ollama app.exe"  # sits next to the clock and starts with Windows
    command = [str(app), "hidden"] if app.exists() else ["ollama", "serve"]
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)


def get_ollama(running: Callable[[], bool], wait: Callable[[], bool], yes: Callable[[str], bool]) -> str:
    """For the terminal, which asks first. Returns what went wrong, or nothing."""
    if not find():
        if not yes("Ollama isn't installed. It's free, and a download of more than 1 GB. Install it?"):
            return "OK, nothing was installed."
        print("Downloading and installing Ollama. This can take a few minutes.")
        try:
            install(lambda got, total: None, lambda: None)
        except (RuntimeError, OSError) as error:
            return f"{error} You can also get it from https://ollama.com/download/windows"
    if running():
        return ""
    start()
    return "" if wait() else "Ollama didn't start. Open it from the Start menu, then try this again."
