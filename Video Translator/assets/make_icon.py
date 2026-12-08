"""Generates assets/icon.png and assets/icon.icns (blue/yellow subtitle-bars glyph)."""
import subprocess, sys, shutil
from pathlib import Path
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

app = QGuiApplication(sys.argv)
here = Path(__file__).parent
S = 1024
img = QImage(S, S, QImage.Format.Format_ARGB32_Premultiplied)
img.fill(Qt.GlobalColor.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
inset = S * 0.05
r = QRectF(inset, inset, S - 2 * inset, S - 2 * inset)
path = QPainterPath(); path.addRoundedRect(r, S * 0.22, S * 0.22)
grad = QLinearGradient(0, r.top(), 0, r.bottom())
grad.setColorAt(0.0, QColor("#1e63c8")); grad.setColorAt(0.5, QColor("#0d47a1")); grad.setColorAt(1.0, QColor("#08306b"))
p.fillPath(path, grad)
# subtitle bars
bar_w = r.width() * 0.66
x0 = r.center().x() - bar_w / 2
y = r.bottom() - r.height() * 0.34
h = r.height() * 0.085
p.setPen(Qt.PenStyle.NoPen)
p.setBrush(QColor("#ffd400"))
p.drawRoundedRect(QRectF(x0, y, bar_w, h), h/2, h/2)
p.setBrush(QColor("#ffffff"))
p.drawRoundedRect(QRectF(x0 + bar_w*0.15, y + h*1.7, bar_w*0.7, h), h/2, h/2)
# play triangle
tri = QPainterPath()
cx, cy, sz = r.center().x() + r.width()*0.03, r.top() + r.height()*0.36, r.width()*0.17
tri.moveTo(cx - sz*0.8, cy - sz); tri.lineTo(cx + sz, cy); tri.lineTo(cx - sz*0.8, cy + sz); tri.closeSubpath()
p.setBrush(QColor(255, 255, 255, 235)); p.drawPath(tri)
p.end()
img.save(str(here / "icon.png"))
iconset = here / "icon.iconset"
shutil.rmtree(iconset, ignore_errors=True); iconset.mkdir()
for size in (16, 32, 128, 256, 512):
    for scale in (1, 2):
        px = size * scale
        name = f"icon_{size}x{size}" + ("@2x" if scale == 2 else "") + ".png"
        img.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(str(iconset / name))
subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(here / "icon.icns")], check=True)
shutil.rmtree(iconset)
# dropdown chevron for the UI
c = QImage(48, 48, QImage.Format.Format_ARGB32_Premultiplied); c.fill(Qt.GlobalColor.transparent)
cp = QPainter(c); cp.setRenderHint(QPainter.RenderHint.Antialiasing)
pen = QPen(QColor("#aab1bd")); pen.setWidthF(5); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
cp.setPen(pen); cp.drawPolyline([__import__("PySide6.QtCore", fromlist=["QPointF"]).QPointF(12, 18), __import__("PySide6.QtCore", fromlist=["QPointF"]).QPointF(24, 30), __import__("PySide6.QtCore", fromlist=["QPointF"]).QPointF(36, 18)])
cp.end(); c.save(str(here / "chevron.png"))
print("icon written")
