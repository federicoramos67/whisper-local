"""Colores claro y oscuro, según Windows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from .sistema import recurso

CLARO = dict(fondo="#F4F6F4", tarjeta="#FFFFFF", borde="#D5DBD6", texto="#1B2420", suave="#5A6861",
             acento="#1F6F54", acento_fuerte="#185A44", sobre_acento="#FFFFFF", tenue="#E3EFE9", error="#B3261E")
OSCURO = dict(fondo="#151917", tarjeta="#1E2421", borde="#37413C", texto="#E7EDE9", suave="#A3B1AA",
              acento="#5CC79B", acento_fuerte="#7AD7B0", sobre_acento="#0D1F18", tenue="#24372F", error="#FF9A91")


def colores() -> dict[str, str]:
    esquema = QApplication.styleHints().colorScheme()
    return OSCURO if esquema == Qt.ColorScheme.Dark else CLARO


def aplicar(app: QApplication) -> None:
    c = colores()
    paleta = QPalette()
    P = QPalette.ColorRole
    for rol, color in {
        P.Window: "fondo", P.WindowText: "texto", P.Base: "tarjeta", P.AlternateBase: "fondo",
        P.Text: "texto", P.Button: "tarjeta", P.ButtonText: "texto", P.ToolTipBase: "tarjeta",
        P.ToolTipText: "texto", P.Highlight: "acento", P.HighlightedText: "sobre_acento",
        P.PlaceholderText: "suave", P.Link: "acento", P.Accent: "acento",
        P.Light: "borde", P.Midlight: "borde", P.Mid: "borde", P.Dark: "borde",
    }.items():
        paleta.setColor(rol, QColor(c[color]))
    for rol in (P.Text, P.WindowText, P.ButtonText):
        paleta.setColor(QPalette.ColorGroup.Disabled, rol, QColor(c["suave"]))
    app.setPalette(paleta)
    tilde = recurso("tilde-oscura.png" if c is OSCURO else "tilde-clara.png").as_posix()
    app.setStyleSheet(HOJA % {**c, "tilde": tilde})


HOJA = """
QLabel#titulo { font-size: 15pt; font-weight: 600; }
QLabel[suave="true"] { color: %(suave)s; }
QLabel[error="true"] { color: %(error)s; }
QFrame#zona { background: %(tarjeta)s; border: 2px dashed %(borde)s; border-radius: 10px; }
QFrame#zona[encima="true"] { background: %(tenue)s; border-color: %(acento)s; }
QFrame#novedad { background: %(tenue)s; border: 1px solid %(acento)s; border-radius: 8px; }
QTreeWidget, QPlainTextEdit { background: %(tarjeta)s; border: 1px solid %(borde)s; border-radius: 8px; padding: 4px; }
QTreeWidget::item { padding: 5px 4px; }
QTreeWidget::item:selected { background: %(tenue)s; color: %(texto)s; }
QHeaderView::section { background: %(tarjeta)s; color: %(suave)s; border: none; padding: 5px 8px; }
QPushButton { background: %(tarjeta)s; border: 1px solid %(borde)s; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { border-color: %(acento)s; }
QPushButton:focus { border: 2px solid %(acento)s; padding: 5px 13px; }
QPushButton:disabled { color: %(suave)s; background: %(fondo)s; }
QPushButton[principal="true"] { background: %(acento)s; color: %(sobre_acento)s; border: 1px solid %(acento)s;
    font-weight: 600; padding: 9px 26px; }
QPushButton[principal="true"]:hover { background: %(acento_fuerte)s; }
QPushButton[principal="true"]:focus { border: 2px solid %(texto)s; padding: 8px 25px; }
QPushButton[principal="true"]:disabled { background: %(borde)s; color: %(suave)s; border-color: %(borde)s; }
QProgressBar { background: %(borde)s; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }
QProgressBar::chunk { background: %(acento)s; border-radius: 4px; }
QComboBox { padding: 5px 8px; }
QCheckBox, QRadioButton { spacing: 7px; }
QCheckBox::indicator, QRadioButton::indicator { width: 14px; height: 14px; border: 1px solid %(suave)s;
    background: %(tarjeta)s; border-radius: 3px; }
QCheckBox::indicator:checked { background: %(acento)s; border-color: %(acento)s; image: url("%(tilde)s"); }
QRadioButton::indicator { border-radius: 8px; }
QRadioButton::indicator:checked { width: 6px; height: 6px; border: 5px solid %(acento)s; }
QCheckBox::indicator:focus, QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: %(acento)s; }
QFrame#linea { background: %(borde)s; border: none; max-height: 1px; min-height: 1px; }
"""
