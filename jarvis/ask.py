"""Questions before something that is hard to take back. Only a clear "yes" soon after the question does it."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from .commands import Reply

YES = re.compile(r"^(?:(?:yes|yeah|yep|yup)(?: (?:yes|yeah|yep|yup))+|yes|yeah|yep|yup|sure|do it|go ahead|yes (?:please|do it|sure|go ahead|shut it down|restart it)|i m sure|sounds good)$")
BUT = re.compile(r"^(?:(?:yes|yeah|yep|sure|ok|okay|no)\W+)?(?:(?:but|just|and) )*(?P<how>not|without|except(?: for)?|remove|leave out|forget|only|i don t like|i m not into|i am not into) (?:the |about )?(?P<what>.+?)(?: (?:one|part|thing))?$")
NO = re.compile(r"^(?:no(?: no)+|no|nope|no (?:thanks|thank you)|never ?mind|don t(?: do (?:it|that))?|cancel(?: (?:it|that|the .+))?|stop(?: it)?)$")


@dataclass
class Waiting:
    do: Callable[[], Reply]
    until: float
    otherwise: str  # what he says to a no
    but: Callable[[str, bool], Reply] | None = None  # for "yes, but not the football"


_waiting: Waiting | None = None


def first(question: str, do: Callable[[], Reply], otherwise: str = "OK, I won't.", seconds: float = 30.0, but: Callable[[str, bool], Reply] | None = None) -> Reply:
    """Ask, and remember what a yes would mean."""
    global _waiting
    _waiting = Waiting(do, time.monotonic() + seconds, otherwise, but)
    return Reply(f"{question} Say yes or no.", chat=True)


def forget() -> None:
    global _waiting
    _waiting = None


def wait_longer(seconds: float) -> None:
    """The user is still reading."""
    if _waiting:
        _waiting.until = time.monotonic() + seconds


def is_waiting() -> bool:
    return _waiting is not None and time.monotonic() < _waiting.until


def is_answer(command: str) -> bool:
    """Whether this can be about the question he asked. Anything else means the user moved on."""
    return bool(YES.match(command) or NO.match(command) or is_waiting() and _waiting.but and BUT.match(command))


def answer(command: str) -> Callable[[], Reply] | None:
    """What to do now that the user said yes or no, if there was a question."""
    if not is_waiting() or not is_answer(command):
        return None
    waiting = _waiting

    def done() -> Reply:
        forget()
        if waiting.but and not YES.match(command) and not NO.match(command):
            found = BUT.match(command)
            return waiting.but(found["what"], found["how"] == "only")
        return waiting.do() if YES.match(command) else Reply(waiting.otherwise)

    return done
