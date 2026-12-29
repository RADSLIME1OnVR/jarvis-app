"""Lets Jarvis help in Blender. He put this file here because you asked him for something in Blender. Delete it to stop that.

It only looks into one folder of your own for his requests, and does nothing by itself. He can ask for the things listed in inside.py.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

import bpy

FOLDER = Path("@FOLDER@")
EVERY = 0.25


def _code():
    """His part, read again after he was updated."""
    file = FOLDER / "inside.py"
    when, old = file.stat().st_mtime_ns, sys.modules.get("jarvis_inside")
    if old and getattr(old, "when", None) == when:
        return old
    for name in ("rig", "inside"):
        plan = importlib.util.spec_from_file_location(f"jarvis_{name}", FOLDER / f"{name}.py")
        part = importlib.util.module_from_spec(plan)
        sys.modules[f"jarvis_{name}"] = part
        plan.loader.exec_module(part)
    part.when = when
    return part


def _cannot(error: Exception) -> None:
    """Tell him why his part doesn't start, or he would only see that nothing happens."""
    wish = json.loads((FOLDER / "request.json").read_text(encoding="utf-8"))
    (FOLDER / "request.json").unlink()
    missing = getattr(error, "name", None) == "numpy"
    problem = "Blender is missing a part called NumPy. On CachyOS or Arch: sudo pacman -S python-numpy. Then start Blender again." if missing else f"My part in Blender didn't start: {error}"
    (FOLDER / "answer.new").write_text(json.dumps({"id": wish["id"], "problem": problem}), encoding="utf-8")
    os.replace(FOLDER / "answer.new", FOLDER / "answer.json")


def look() -> float:
    try:
        if FOLDER.is_dir():
            (FOLDER / "here").write_text(str(os.getpid()))
            if (FOLDER / "request.json").exists():
                try:
                    part = _code()
                except Exception as error:
                    _cannot(error)
                    raise
                part.take(FOLDER)
    except Exception as error:  # never a reason to bother anybody who is working in Blender
        print(f"Jarvis: {error}")
    return EVERY


def register() -> None:
    if not bpy.app.background and not bpy.app.driver_namespace.get("jarvis"):
        bpy.app.driver_namespace["jarvis"] = True
        bpy.app.timers.register(look, first_interval=1.0, persistent=True)


def unregister() -> None:
    if bpy.app.driver_namespace.pop("jarvis", None) and bpy.app.timers.is_registered(look):
        bpy.app.timers.unregister(look)


if __name__ == "__main__":
    register()
