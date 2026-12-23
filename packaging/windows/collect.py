"""Copy Python or its libraries without the parts Jarvis never uses. Usage: collect.py <from> <to>"""

import shutil
import sys
from pathlib import Path

UNUSED = {  # folders and files, from the top of what is copied
    "tcl", "include", "libs", "Doc", "Scripts", "share", "bin", "pip", "Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/ensurepip", "Lib/lib2to3",
    "Lib/turtledemo", "Lib/site-packages/pip", "Lib/site-packages/setuptools", "Lib/site-packages/pkg_resources",
    "Lib/site-packages/_distutils_hack", "Lib/site-packages/distutils-precedence.pth", "Lib/venv", "PySide6/translations", "PySide6/typesystems", "PySide6/glue", "PySide6/include", "PySide6/metatypes",
    "PySide6/doc", "PySide6/plugins/designer", "PySide6/plugins/sqldrivers", "PySide6/plugins/qmltooling",
}  # fmt: skip
ENDINGS = (".pyi", ".qmltypes", ".pdb", ".lib")

top = Path(sys.argv[1])


def skip(folder: str, names: list[str]) -> set[str]:
    place = Path(folder).relative_to(top)
    return {
        n for n in names
        if n == "__pycache__" or n.endswith(ENDINGS) or (place / n).as_posix() in UNUSED
        or (place.as_posix() == "PySide6" and n.endswith(".exe")) or (place.as_posix() == "DLLs" and n.startswith(("tcl", "tk", "_tkinter")))
    }  # fmt: skip


shutil.copytree(top, sys.argv[2], ignore=skip, ignore_dangling_symlinks=True, dirs_exist_ok=True)
