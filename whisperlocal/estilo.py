"""Colores claro y oscuro, según Windows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from .sistema import recurso

# Blanco y negro: grises neutros, un solo color de acento (negro en claro, blanco en oscuro).
# El rojo queda solo para avisar errores.
CLARO = dict(fondo="#FFFFFF", tarjeta="#FFFFFF", borde="#E3E3E3", texto="#0D0D0D", suave="#6B6B6B",
             acento="#0D0D0D", acento_fuerte="#2F2F2F", sobre_acento="#FFFFFF", tenue="#F4F4F4", error="#C62828")
OSCURO = dict(fondo="#212121", tarjeta="#2A2A2A", borde="#3E3E3E", texto="#ECECEC", suave="#A0A0A0",
              acento="#F2F2F2", acento_fuerte="#D0D0D0", sobre_acento="#0D0D0D", tenue="#333333", error="#FF8A80")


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
    oscuro = c is OSCURO
    tilde = recurso("tilde-oscura.png" if oscuro else "tilde-clara.png").as_posix()
    flecha = recurso("flecha-oscura.png" if oscuro else "flecha-clara.png").as_posix()
    app.setStyleSheet(HOJA % {**c, "tilde": tilde, "flecha": flecha})


HOJA = """
QToolTip { background: %(texto)s; color: %(fondo)s; border: none; border-radius: 6px; padding: 5px 8px; }
QLabel#titulo { font-size: 16pt; font-weight: 600; }
QLabel[suave="true"] { color: %(suave)s; }
QLabel[error="true"] { color: %(error)s; }
QFrame#zona { background: %(fondo)s; border: 1px dashed %(suave)s; border-radius: 16px; }
QFrame#zona[encima="true"] { background: %(tenue)s; border: 1px solid %(texto)s; }
QFrame#novedad { background: %(tenue)s; border: 1px solid %(borde)s; border-radius: 14px; padding: 4px; }
QTreeWidget, QPlainTextEdit { background: %(tarjeta)s; border: 1px solid %(borde)s; border-radius: 14px; padding: 8px; }
QTreeWidget:focus, QPlainTextEdit:focus { border-color: %(suave)s; }
QTreeWidget::item { padding: 6px 4px; border: none; }
QTreeWidget::item:hover { background: %(tenue)s; }
QTreeWidget::item:selected { background: %(tenue)s; color: %(texto)s; }
QHeaderView::section { background: %(tarjeta)s; color: %(suave)s; border: none; padding: 6px 8px; font-weight: 500; }
QSplitter::handle { background: transparent; height: 10px; }
QPushButton { background: %(tarjeta)s; color: %(texto)s; border: 1px solid %(borde)s; border-radius: 15px;
    padding: 7px 16px; }
QPushButton:hover { background: %(tenue)s; }
QPushButton:pressed { background: %(borde)s; }
QPushButton:focus { border: 2px solid %(texto)s; padding: 6px 15px; }
QPushButton:disabled { color: %(suave)s; background: %(fondo)s; border-color: %(tenue)s; }
QPushButton[principal="true"] { background: %(acento)s; color: %(sobre_acento)s; border: 1px solid %(acento)s;
    font-weight: 600; padding: 9px 28px; border-radius: 18px; }
QPushButton[principal="true"]:hover { background: %(acento_fuerte)s; border-color: %(acento_fuerte)s; }
QPushButton[principal="true"]:focus { border: 2px solid %(suave)s; padding: 8px 27px; }
QPushButton[principal="true"]:disabled { background: %(tenue)s; color: %(suave)s; border-color: %(tenue)s; }
QProgressBar { background: %(tenue)s; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: %(acento)s; border-radius: 3px; }
QComboBox, QLineEdit, QSpinBox { background: %(tarjeta)s; color: %(texto)s; border: 1px solid %(borde)s;
    border-radius: 10px; padding: 6px 10px; }
QComboBox:hover, QLineEdit:hover, QSpinBox:hover { border-color: %(suave)s; }
QComboBox:focus, QLineEdit:focus, QSpinBox:focus { border-color: %(texto)s; }
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled { color: %(suave)s; background: %(fondo)s; border-color: %(tenue)s; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: url("%(flecha)s"); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: %(tarjeta)s; border: 1px solid %(borde)s; outline: none; padding: 4px;
    selection-background-color: %(tenue)s; selection-color: %(texto)s; }
QCheckBox, QRadioButton { spacing: 8px; }
QCheckBox::indicator, QRadioButton::indicator { width: 15px; height: 15px; border: 1px solid %(suave)s;
    background: %(tarjeta)s; border-radius: 4px; }
QCheckBox::indicator:checked { background: %(acento)s; border-color: %(acento)s; image: url("%(tilde)s"); }
QRadioButton::indicator { border-radius: 8px; }
QRadioButton::indicator:checked { width: 7px; height: 7px; border: 5px solid %(acento)s; }
QCheckBox::indicator:focus, QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: %(texto)s; }
QFrame#linea { background: %(borde)s; border: none; max-height: 1px; min-height: 1px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: %(borde)s; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: %(suave)s; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; height: 0; }
"""
