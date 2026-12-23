"""Screenshots, and recordings with the Xbox Game Bar that comes with Windows."""

import time
from pathlib import Path

from .. import captures
from ..commands import Reply
from . import api


def picture(file: Path, window: bool = False) -> None:
    """Save what is on the screen, or only the window in use."""
    import mss
    import mss.tools

    api.real_pixels()
    front = api.active() if window else None
    try:
        with mss.MSS() as screen:
            area = screen.monitors[0]  # all screens together
            if front:
                left, top, right, bottom = api.frame(front.handle)
                left, top = max(left, area["left"]), max(top, area["top"])
                right, bottom = min(right, area["left"] + area["width"]), min(bottom, area["top"] + area["height"])
                area = {"left": left, "top": top, "width": max(1, right - left), "height": max(1, bottom - top)}
            shot = screen.grab(area)
            mss.tools.to_png(shot.rgb, shot.size, output=str(file))
    except mss.ScreenShotError as error:
        raise OSError(str(error)) from error


def start(microphone: bool) -> Reply:
    """Win+Alt+R starts and stops a recording of the window in use. Windows shows its own small timer."""
    if captures.recording_here:
        return Reply("I'm already recording. Say stop recording when you're done.")
    api.press("win", "alt", "r")
    captures.recording_here = True
    if microphone:
        time.sleep(1)
        api.press("win", "alt", "m")
    return Reply("I asked the Xbox Game Bar to record this window. If you see its timer, it's recording. Say stop recording when you're done.")


def stop() -> Reply:
    if not captures.recording_here:
        return Reply("I'm not recording.")
    captures.recording_here = False
    api.press("win", "alt", "r")
    return Reply("Stopped. The recording is in the Captures folder, in your videos.")
