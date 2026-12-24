"""What can be clicked and filled in, in the window in use on Windows, through UI Automation."""

import functools
import os
import time
from pathlib import Path

import comtypes
import comtypes.client

from ..reach import Control, Out
from . import api

# Numbers from UIAutomationClient.h.
NAME, KIND, ENABLED, OFFSCREEN, PASSWORD = 30005, 30003, 30010, 30022, 30019
CAN_VALUE, READ_ONLY, TOGGLED, SELECTED = 30043, 30046, 30086, 30079
INVOKE, SELECTION, VALUE, EXPAND, TOGGLE, LEGACY = 10000, 10010, 10002, 10005, 10015, 10018
KINDS = {
    50000: "button", 50031: "button", 50002: "check", 50013: "choice", 50005: "link", 50011: "menu item", 50019: "tab", 50004: "box", 50016: "box",
    50003: "list", 50007: "item", 50024: "item", 50030: "box",
}  # fmt: skip
WORDS = 50020
DESCENDANTS = 4
MOST = 4000


@functools.cache
def _parts():
    """Windows's own description of UI Automation, which comtypes turns into Python the first time."""
    return comtypes.client.GetModule(str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "UIAutomationCore.dll"))


def _automation():
    comtypes.CoInitialize()  # each thread needs this once, and more often does no harm
    try:
        parts = _parts()
        return parts, comtypes.client.CreateObject(parts.CUIAutomation._reg_clsid_, interface=parts.IUIAutomation)
    except (OSError, AttributeError, comtypes.COMError) as error:
        raise Out("Windows doesn't let me see the buttons in apps.") from error


def look(whole: bool = False) -> tuple[str, list[Control], str]:
    """The title of the window in use, what can be used in it, and the other words in it.

    What is further down the page is always there, so whole changes nothing.
    """
    window = api.active()
    if not window:
        return "", [], ""
    _, automation = _automation()
    wanted = automation.CreateCacheRequest()  # everything in one go, because asking one by one would take seconds
    for number in (NAME, KIND, ENABLED, OFFSCREEN, PASSWORD, CAN_VALUE, READ_ONLY, TOGGLED, SELECTED):
        wanted.AddProperty(number)
    controls, texts = [], []
    for attempt in range(2):
        try:
            found = automation.ElementFromHandle(window.handle).FindAllBuildCache(DESCENDANTS, automation.ControlViewCondition, wanted)
            count = min(found.Length, MOST) if found else 0
            parts = [found.GetElement(n) for n in range(count)]
        except (OSError, comtypes.COMError) as error:
            raise Out(f"{window.title or 'That window'} doesn't let me see its buttons.") from error
        if count > 15 or attempt:  # Chrome and apps like it only describe themselves after the first question
            break
        time.sleep(0.6)
    for part in parts:
        try:
            read = part.GetCachedPropertyValue
            name, number = str(read(NAME) or "").strip(), read(KIND)
            if number == WORDS:
                texts.append(name)
            kind = KINDS.get(number, "")
            if number == 50030 and (not read(CAN_VALUE) or read(READ_ONLY)):  # a page to read, not one to write in
                kind = ""
            if not kind or not read(ENABLED):
                continue
            if kind == "box" and read(PASSWORD):
                kind = "password"
            controls.append(Control(name, kind, not read(OFFSCREEN), read(TOGGLED) == 1 or read(SELECTED) is True, part))
        except comtypes.COMError:
            continue  # it is gone already
    return window.title, controls, " ".join(texts)[:5000]


def _use(control: Control, number: int, kind: str, do) -> bool:
    parts, _ = _automation()
    try:
        pattern = control.handle.GetCurrentPattern(number)
        if not pattern:
            return False
        do(pattern.QueryInterface(getattr(parts, kind)))
        return True
    except (ValueError, OSError, comtypes.COMError):  # comtypes reports an empty answer as a ValueError
        return False


def press(control: Control) -> bool:
    return (
        _use(control, INVOKE, "IUIAutomationInvokePattern", lambda p: p.Invoke())
        or _use(control, TOGGLE, "IUIAutomationTogglePattern", lambda p: p.Toggle())
        or _use(control, SELECTION, "IUIAutomationSelectionItemPattern", lambda p: p.Select())
        or _use(control, EXPAND, "IUIAutomationExpandCollapsePattern", lambda p: p.Expand())
        or _use(control, LEGACY, "IUIAutomationLegacyIAccessiblePattern", lambda p: p.DoDefaultAction())
    )


def fill(control: Control, text: str) -> bool:
    return _use(control, VALUE, "IUIAutomationValuePattern", lambda p: p.SetValue(text))


def focus(control: Control) -> bool:
    try:
        control.handle.SetFocus()
        return True
    except (OSError, comtypes.COMError):
        return False
