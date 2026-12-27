"""Saca las capturas del README con la ventana real y el modelo base."""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
tmp = Path(tempfile.mkdtemp())
os.environ["WHISPERLOCAL_PERFIL"] = str(tmp / "perfil")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from whisperlocal import dialogos, estilo, ventana as v  # noqa: E402
from whisperlocal.config import Config  # noqa: E402
from whisperlocal.sistema import carpeta_modelos_sugerida, recurso  # noqa: E402


def principal():
    app = QApplication([])
    app.setStyle("Fusion")
    f = app.font()
    f.setPointSizeF(10)
    app.setFont(f)
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    estilo.aplicar(app)
    config = Config(carpeta_modelos=str(carpeta_modelos_sugerida()), recomendado="equilibrado", idioma="es",
                    modo="liviano", minutos_por_hora={"base": 5.4, "small": 13, "large-v3-turbo": 27, "medium": 40})

    def foto(w, nombre):
        app.processEvents()
        time.sleep(0.2)
        app.processEvents()
        w.grab().save(str(RAIZ / "docs" / f"{nombre}.png"))

    w = v.Ventana(config)
    w.show()
    foto(w, "ventana-vacia")
    nombres = ["Cuento grabado.ogg", "Charla en la biblioteca.ogg", "Entrevista de radio.ogg"]
    for n in nombres:
        shutil.copy(recurso("prueba.ogg"), tmp / n)
    (tmp / "Video cortado.mp4").write_bytes(b"x" * 5000)
    w.agregar([tmp / n for n in nombres[:1]] + [tmp / "Video cortado.mp4"] + [tmp / n for n in nombres[1:]])
    w.empezar()
    limite = time.monotonic() + 60
    while time.monotonic() < limite and not (w._archivos()[2].estado == v.PROCESANDO and w._ultimo and 0.3 < w._ultimo["avance"] < 0.9):
        app.processEvents()
        time.sleep(0.005)
    foto(w, "ventana-claro")
    w.cancelar()
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    estilo.aplicar(app)
    foto(w, "ventana-oscuro")
    o = dialogos.DialogoOpciones(w, config, False)
    o.show()
    foto(o, "opciones")
    o.close()
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    estilo.aplicar(app)
    b = dialogos.DialogoBienvenida(w, config)
    b.show()
    foto(b, "bienvenida")
    b.close()
    w.close()


if __name__ == "__main__":
    principal()
