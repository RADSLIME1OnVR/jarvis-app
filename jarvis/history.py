"""Write down what Jarvis heard, answered and got wrong. It stays on this PC."""

import time
import traceback

from .pc import STATE_HOME

LOG = STATE_HOME / "jarvis" / "history.log"
LARGEST = 500_000  # bytes; after that, the older half goes


def _add(lines: list[str]) -> None:
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.touch(mode=0o600)  # only this user may read it
        if LOG.stat().st_size > LARGEST:
            text = LOG.read_text(errors="replace")
            LOG.write_text(text[len(text) // 2 :].partition("\n")[2])
        with LOG.open("a") as file:
            file.write("\n".join([time.strftime("%Y-%m-%d %H:%M:%S  ") + lines[0], *(f"    {line}" for line in lines[1:])]) + "\n")
    except OSError:
        pass  # a full disk mustn't stop Jarvis


def note(heard: str, reply: str) -> None:
    _add([f"You: {heard}", *f"Jarvis: {reply}".splitlines()])


def note_error(what: str, error: BaseException) -> None:
    _add([f"ERROR while {what}: {error!r}", *"".join(traceback.format_exception(error)).splitlines()])


def recent(count: int = 20) -> str:
    try:
        lines = LOG.read_text(errors="replace").splitlines()
    except OSError:
        return "Nothing yet."
    starts = [i for i, line in enumerate(lines) if not line.startswith("    ")]
    return "\n".join([*lines[starts[-count:][0] if starts else 0 :], "", f"All of it is in {LOG}"])
