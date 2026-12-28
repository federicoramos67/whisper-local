"""Prueba la ventana de verdad, con el proceso aparte y el modelo base. Sin modelo, se saltea."""
import os
import shutil
import threading
import time
from pathlib import Path

import pytest

av = pytest.importorskip("av")
from PySide6.QtCore import QMimeData, QPointF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from whisperlocal import dialogos, modelos, ventana as v  # noqa: E402
from whisperlocal.config import Config  # noqa: E402
from whisperlocal.sistema import carpeta_modelos_sugerida, recurso  # noqa: E402
from whisperlocal.subtitulos import validar_srt  # noqa: E402

MODELOS = Path(os.environ.get("WHISPERLOCAL_MODELOS") or carpeta_modelos_sugerida())
pytestmark = pytest.mark.skipif(not modelos.buscar(MODELOS, "base"), reason="falta el modelo base")


@pytest.fixture(scope="session")
def app():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def ventana(app, tmp_path, monkeypatch):
    monkeypatch.setenv("WHISPERLOCAL_PERFIL", str(tmp_path / "perfil"))
    config = Config(carpeta_modelos=str(MODELOS), modo="liviano", idioma="es", formatos=["srt", "vtt", "txt"])
    w = v.Ventana(config)
    yield w
    w.trabajando = False
    w.close()


def esperar(app, condicion, segundos=90):
    limite = time.monotonic() + segundos
    while not condicion():
        app.processEvents()
        time.sleep(0.01)
        assert time.monotonic() < limite, "tardó demasiado"


def video_sin_sonido(ruta):
    import numpy as np

    with av.open(str(ruta), "w") as salida:
        pista = salida.add_stream("mpeg4", rate=10)
        pista.width, pista.height, pista.pix_fmt = 64, 64, "yuv420p"
        for _ in range(10):
            cuadro = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), "uint8"), format="rgb24")
            salida.mux(pista.encode(cuadro))
        salida.mux(pista.encode())


def test_cola_con_archivos_malos(app, ventana, tmp_path):
    carpeta = tmp_path / "año con tildes áé"
    carpeta.mkdir()
    (carpeta / "a dañado.mp3").write_bytes(os.urandom(50000))
    video_sin_sonido(carpeta / "b mudo.mp4")
    shutil.copy(recurso("prueba.ogg"), carpeta / "c niño.ogg")
    (carpeta / "nota.docx").write_bytes(b"no")
    ventana.agregar([carpeta])
    assert [a.ruta.name for a in ventana._archivos()] == ["a dañado.mp3", "b mudo.mp4", "c niño.ogg"]

    ticks = []
    reloj = QTimer(interval=20)
    reloj.timeout.connect(lambda: ticks.append(time.monotonic()))
    reloj.start()
    ventana.empezar()
    esperar(app, lambda: not ventana.trabajando)
    malo, mudo, bueno = ventana._archivos()
    assert malo.estado == mudo.estado == v.ERROR
    assert "dañado" in malo.texto and "no tiene sonido" in mudo.texto
    assert bueno.estado == v.LISTO, bueno.texto
    assert {r.suffix for r in bueno.salidas} == {".srt", ".vtt", ".txt"}
    assert validar_srt((carpeta / "c niño.srt").read_text(encoding="utf-8")) == []
    assert len(bueno.texto) > 500
    assert max(b - a for a, b in zip(ticks, ticks[1:])) < 0.6, "la ventana se trabó"


def test_cancelar_y_volver_a_empezar(app, ventana, tmp_path):
    shutil.copy(recurso("prueba.ogg"), tmp_path / "x.ogg")
    ventana.agregar([tmp_path / "x.ogg"])
    ventana.empezar()
    item = ventana._archivos()[0]
    esperar(app, lambda: "idioma" in ventana.estado.text() or item.texto)
    proceso = ventana.trabajador._proceso
    comienzo = time.monotonic()
    ventana.cancelar()
    assert time.monotonic() - comienzo < 1 and not proceso.is_alive()
    assert item.estado == v.CANCELADO and not list(tmp_path.glob("x*.srt"))
    ventana.empezar()
    esperar(app, lambda: not ventana.trabajando)
    assert item.estado == v.LISTO and (tmp_path / "x.srt").exists()


def test_se_cae_el_motor_y_la_cola_sigue(app, ventana, tmp_path):
    for nombre in ("1.ogg", "2.ogg"):
        shutil.copy(recurso("prueba.ogg"), tmp_path / nombre)
    ventana.agregar([tmp_path / "1.ogg", tmp_path / "2.ogg"])
    ventana.empezar()
    esperar(app, lambda: ventana.trabajador._proceso and ventana.actual)
    ventana.trabajador._proceso.kill()
    esperar(app, lambda: not ventana.trabajando)
    assert [a.estado for a in ventana._archivos()] == [v.ERROR, v.LISTO]


def test_poca_memoria_ofrece_modo_inferior(ventana, tmp_path, monkeypatch):
    ventana._modo_cola = "calidad"
    libres = type("M", (), {"available": int(1.9e9), "total": int(8e9)})
    monkeypatch.setattr(v.psutil, "virtual_memory", lambda: libres)
    monkeypatch.setattr(v, "conseguir_modelo", lambda _p, _c, modelo: Path(modelo))
    preguntas = []
    monkeypatch.setattr(v, "preguntar", lambda _p, texto, si, no: preguntas.append((texto, si)) or True)
    item = v.Archivo(tmp_path / "x.mp3")
    item.duracion = 60
    assert ventana._preparar_modelo(item) == Path("small")
    assert len(preguntas) == 1 and preguntas[0][1] == "Usar Equilibrado"


def test_probar_compu(app, ventana):
    dialogo = dialogos.DialogoPrueba(ventana, ventana.config, ventana.trabajador)
    ventana.trabajador.cerrar()
    ventana.trabajador.enviar("medir", {"modelos": {"base": str(modelos.buscar(MODELOS, "base"))}})
    esperar(app, lambda: ventana.config.recomendado)
    assert "Una hora de audio te va a llevar" in dialogo._texto.text()
    assert set(ventana.config.minutos_por_hora) == set(modelos.CATALOGO)
    dialogo.accept()
    ventana.c_modo.setCurrentIndex(ventana.c_modo.findData("calidad"))
    ventana.c_tarea.setCurrentIndex(1)
    assert "medium" in ventana.nota_modo.text()


def test_los_avisos_llegan_al_hilo_de_la_ventana(app, ventana):
    hilos = []
    ventana._en_hilo(
        lambda avance, _c: avance(1, 2),
        avance=lambda *_: hilos.append(threading.current_thread()),
        termino=lambda *_: hilos.append(threading.current_thread()),
    )
    esperar(app, lambda: len(hilos) == 2, 5)
    assert set(hilos) == {threading.main_thread()}


def test_soltar_archivos_y_carpetas(ventana, tmp_path):
    (tmp_path / "carpeta ñ").mkdir()
    for nombre in ("suelto.MP3", "carpeta ñ/adentro.mkv", "carpeta ñ/foto.jpg"):
        (tmp_path / nombre).write_bytes(b"x")
    datos = QMimeData()
    datos.setUrls([QUrl.fromLocalFile(str(tmp_path / n)) for n in ("suelto.MP3", "carpeta ñ")])
    ventana.dropEvent(QDropEvent(
        QPointF(5, 5), Qt.DropAction.CopyAction, datos, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert [a.ruta.name for a in ventana._archivos()] == ["suelto.MP3", "adentro.mkv"]


def test_grabar_guarda_y_transcribe(app, ventana, tmp_path, monkeypatch):
    class Falsa:
        mide_volumen, pico, segundos = True, 0, 5

        def __init__(self, carpeta):
            self.ruta = tmp_path / "Grabación 1.wav"

        def detener(self):
            shutil.copy(recurso("prueba.ogg"), self.ruta)
            return self.ruta

    monkeypatch.setattr(v, "Grabadora", Falsa)
    ventana.b_grabar.click()
    assert ventana.b_grabar.text() == "Detener · 0:05" and "No llega sonido" in ventana.estado.text()
    ventana.b_grabar.click()
    assert ventana.b_grabar.text() == "Grabar" and ventana.trabajando
    esperar(app, lambda: not ventana.trabajando)
    assert ventana._archivos()[0].estado == v.LISTO and (tmp_path / "Grabación 1.srt").exists()
