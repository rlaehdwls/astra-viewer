"""Draws the app icon (a camera bar with three lenses over a depth gradient) -> AstraViewer.icns"""
import os
import shutil
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from astra_viewer import TURBO_LUT

S = 1024
out_dir = os.path.dirname(os.path.abspath(__file__))
app = QGuiApplication(sys.argv)

img = QImage(S, S, QImage.Format.Format_ARGB32_Premultiplied)
img.fill(Qt.GlobalColor.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.RenderHint.Antialiasing)

# rounded square (macOS style) filled with a depth gradient: near (red) top -> far (blue) bottom
shape = QPainterPath()
shape.addRoundedRect(QRectF(70, 70, S - 140, S - 140), 190, 190)
grad = QLinearGradient(0, 70, 0, S - 70)
for i in range(0, 256, 15):
    r, g, b = (int(c * 0.85) for c in TURBO_LUT[255 - i])
    grad.setColorAt(i / 255, QColor(r, g, b))
p.fillPath(shape, grad)

# camera bar with three lenses
bar = QRectF(170, 400, 684, 224)
p.setPen(QPen(QColor(90, 90, 90), 8))
p.setBrush(QColor(35, 35, 35))
p.drawRoundedRect(bar, 28, 28)
for x, ring in [(310, QColor(200, 60, 60)), (512, QColor(200, 200, 200)), (714, QColor(60, 120, 200))]:
    p.setPen(QPen(ring, 10))
    p.setBrush(QColor(10, 10, 10))
    p.drawEllipse(QPointF(x, 512), 67, 67)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(230, 230, 230))
    p.drawEllipse(QPointF(x - 18, 494), 12, 12)
p.end()

iconset = os.path.join(out_dir, "build", "AstraViewer.iconset")
shutil.rmtree(iconset, ignore_errors=True)
os.makedirs(iconset)
for size in [16, 32, 128, 256, 512]:
    for scale in [1, 2]:
        px = size * scale
        name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
        img.scaled(px, px, Qt.AspectRatioMode.IgnoreAspectRatio,
                   Qt.TransformationMode.SmoothTransformation).save(os.path.join(iconset, name))
subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(out_dir, "AstraViewer.icns")], check=True)
print("icon written")
