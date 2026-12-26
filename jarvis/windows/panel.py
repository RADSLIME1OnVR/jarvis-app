"""The program that draws his screen: a window above everything, which clicks and keys go through.

Usage: panel.py <Jarvis's process number> <size> <news file> <place> <theme> <pictures>
"""

import ctypes
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine


def close_with(pid: int) -> None:
    """End together with Jarvis, also when he crashes."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    jarvis = kernel32.OpenProcess(0x100000, False, pid)

    def wait() -> None:
        kernel32.WaitForSingleObject(jarvis, 0xFFFFFFFF)
        os._exit(0)

    threading.Thread(target=wait, daemon=True).start()


def main() -> int:
    pid, *given = sys.argv[1:]
    close_with(int(pid))
    app = QGuiApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)  # it hides whenever there is nothing to show
    engine = QQmlApplicationEngine()
    engine.quit.connect(app.quit)
    for name, value in zip(("barSize", "newsFile", "place", "theme", "pictures"), given):
        engine.rootContext().setContextProperty(name, value)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("Screen.qml"))))
    return app.exec() if engine.rootObjects() else 1


if __name__ == "__main__":
    sys.exit(main())
