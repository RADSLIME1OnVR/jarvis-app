"""Turn the app's drawing into a Windows icon. Usage: icon.py <drawing.svg> <icon.ico>"""

import struct
import sys

from PySide6.QtCore import QBuffer
from PySide6.QtGui import QGuiApplication, QImage, QPainter, Qt
from PySide6.QtSvg import QSvgRenderer

SIZES = (16, 24, 32, 48, 64, 256)

app = QGuiApplication([])
drawing, pictures = QSvgRenderer(sys.argv[1]), []
for size in SIZES:
    picture = QImage(size, size, QImage.Format.Format_ARGB32)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    drawing.render(painter)
    painter.end()
    data = QBuffer()
    data.open(QBuffer.OpenModeFlag.WriteOnly)
    picture.save(data, "PNG")
    pictures.append(bytes(data.data()))
place = 6 + 16 * len(SIZES)
with open(sys.argv[2], "wb") as file:
    file.write(struct.pack("<HHH", 0, 1, len(SIZES)))
    for size, data in zip(SIZES, pictures):
        file.write(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), place))
        place += len(data)
    file.write(b"".join(pictures))
