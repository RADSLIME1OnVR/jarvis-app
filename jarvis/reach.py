"""Something in a window that Jarvis can click or fill in, the same for Linux and Windows."""

from dataclasses import dataclass


class Out(RuntimeError):
    """The buttons can't be reached, with what to tell the user."""


@dataclass
class Control:
    name: str
    kind: str  # button, check, choice, link, menu, menu item, tab, list, item, box or password
    showing: bool
    checked: bool
    handle: object  # for the desktop
