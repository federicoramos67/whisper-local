"""Dibuja el ícono (onda de voz que termina en renglones de texto) y lo guarda en .png y .ico."""
import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

app = QGuiApplication([])
recursos = Path(__file__).resolve().parent.parent / "recursos"


def dibujar(lado: int) -> QImage:
    imagen = QImage(lado, lado, QImage.Format.Format_ARGB32)
    imagen.fill(Qt.GlobalColor.transparent)
    p = QPainter(imagen)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(lado / 64, lado / 64)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#1F6F54"))
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 14, 14)
    p.setBrush(QColor("#FFFFFF"))
    for x, alto in ((11, 14), (18, 32), (25, 20)):
        p.drawRoundedRect(QRectF(x, 32 - alto / 2, 4.4, alto), 2.2, 2.2)
    p.setBrush(QColor("#A9E5CB"))
    for y, ancho in ((21, 20), (29.8, 20), (38.6, 12)):
        p.drawRoundedRect(QRectF(34, y, ancho, 4.4), 2.2, 2.2)
    p.end()
    return imagen


def png(lado: int) -> bytes:
    memoria = QBuffer()
    memoria.open(QBuffer.OpenModeFlag.WriteOnly)
    dibujar(lado).save(memoria, "PNG")
    return bytes(memoria.data())


dibujar(256).save(str(recursos / "icono.png"))
lados = [16, 20, 24, 32, 48, 64, 256]
imagenes = [png(n) for n in lados]
cabecera, posicion = struct.pack("<HHH", 0, 1, len(lados)), 6 + 16 * len(lados)
for lado, datos in zip(lados, imagenes):
    cabecera += struct.pack("<BBBBHHII", lado % 256, lado % 256, 0, 0, 1, 32, len(datos), posicion)
    posicion += len(datos)
(recursos / "icono.ico").write_bytes(cabecera + b"".join(imagenes))

for nombre, color in (("tilde-clara", "#FFFFFF"), ("tilde-oscura", "#0D1F18")):
    tilde = QImage(28, 28, QImage.Format.Format_ARGB32)
    tilde.fill(Qt.GlobalColor.transparent)
    p = QPainter(tilde)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline([QPointF(6, 15), QPointF(12, 21), QPointF(22, 8)])
    p.end()
    tilde.save(str(recursos / f"{nombre}.png"))
