"""The `jarvis` command. Updating never loads the rest, so a broken version can still be fixed or undone."""

import os
import sys


def main() -> None:
    if not os.environ.pop("JARVIS_WAIT", ""):
        run_part()
        return
    try:  # in a window that was opened only for this
        run_part()
    except SystemExit as error:
        if isinstance(error.code, str):
            print(error.code)
    except Exception as error:
        print(f"That didn't work: {error}")
    input("\nPress Enter to close this window.")


def run_part() -> None:
    if sys.argv[1:2] == ["update"]:
        from .update import run

        run(sys.argv[2:])
        return
    if sys.argv[1:2] == ["app"]:
        from .app.window import run

        sys.exit(run())
    if sys.argv[1:2] == ["get-ready"] and sys.platform == "win32":  # for the window
        from .windows.set_up import run

        run()
        return
    if sys.argv[1:2] == ["test-sound"]:  # for the window
        from .main import test_sound

        test_sound()
        return
    if sys.argv[1:2] == ["my-voice"]:
        from .own_voice import check

        check()
        return
    if sys.argv[1:2] in (["on"], ["off"], ["keep"], ["listen"]):
        from . import background

        if sys.argv[1] == "keep":
            background.keep()
            return
        if sys.argv[1] == "on":
            background.start()
            print("Jarvis is on, in the background.")
            return
        if sys.argv[1] == "off":
            print("Jarvis is off." if background.stop() else "Jarvis isn't running.")
            return
        if not background.MINE:  # started with the PC, by an entry from before he had a service
            if not background.adopt():
                background.keep()
            return
    if sys.argv[1:2] == ["listen"]:  # the same as no words at all, which open the window when this is an AppImage
        del sys.argv[1]
    if sys.argv[1:2] == ["gaming"]:
        del sys.argv[1]
        gaming()
        return
    from .main import main as jarvis

    jarvis()


def gaming() -> None:
    """The gamingjarvis command: Jarvis with the lowest use of the PC."""
    from .main import gaming as gamingjarvis

    gamingjarvis()


if __name__ == "__main__":
    main()
