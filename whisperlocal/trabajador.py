"""Puentes entre la ventana y lo que tarda: el proceso del motor y los hilos de descarga."""

from __future__ import annotations

import multiprocessing
import threading
import traceback
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from .errores import Cancelado, ErrorClaro
from .motor import proceso
from .sistema import registro


class Trabajador(QObject):
    aviso = Signal(str, dict)
    cayo = Signal()

    def __init__(self, padre: QObject | None = None) -> None:
        super().__init__(padre)
        self._proceso = None
        self._conexion = None
        self.modelo_cargado = ""
        self._reloj = QTimer(self, interval=60)
        self._reloj.timeout.connect(self._leer)

    def enviar(self, orden: str, pedido: dict) -> None:
        if not (self._proceso and self._proceso.is_alive()):
            self.cerrar()
            contexto = multiprocessing.get_context("spawn")
            self._conexion, otra = contexto.Pipe()
            self._proceso = contexto.Process(target=proceso, args=(otra,), daemon=True)
            self._proceso.start()
            otra.close()
        self._conexion.send((orden, pedido))
        self.modelo_cargado = pedido.get("modelo", "")
        self._reloj.start()

    def _leer(self) -> None:
        try:
            # Se mira antes de leer: así no se pierde lo último que haya mandado.
            vivo = self._proceso is not None and self._proceso.is_alive()
            while self._conexion and self._conexion.poll():
                tipo, datos = self._conexion.recv()
                if tipo in ("listo", "error", "medicion"):
                    self._reloj.stop()
                self.aviso.emit(tipo, datos)
                if tipo in ("listo", "error", "medicion"):
                    return
            if not vivo:
                raise EOFError
        except (EOFError, OSError):
            codigo = self._proceso.exitcode if self._proceso else None
            registro.error("El proceso del motor se cerró solo (código %s)", codigo)
            self.cerrar()
            self.cayo.emit()

    def cerrar(self) -> None:
        """Corta de inmediato lo que esté haciendo."""
        self._reloj.stop()
        self.modelo_cargado = ""
        if self._proceso:
            self._proceso.terminate()
            self._proceso.join(3)
            if self._proceso.is_alive():
                self._proceso.kill()
        if self._conexion:
            self._conexion.close()
        self._proceso = self._conexion = None


class Tarea(QObject):
    """Corre una función en un hilo. La función recibe (avance, cancelado)."""

    avance = Signal(object, object)
    termino = Signal(object)
    fallo = Signal(str)
    cancelada = Signal()

    def __init__(self, funcion: Callable, padre: QObject | None = None) -> None:
        super().__init__(padre)
        self._funcion = funcion
        self._corte = threading.Event()
        self._hilo = threading.Thread(target=self._correr, daemon=True)

    def empezar(self) -> None:
        self._hilo.start()

    def cancelar(self) -> None:
        self._corte.set()

    def esperar(self, segundos: float) -> None:
        self._hilo.join(segundos)

    def _correr(self) -> None:
        try:
            resultado = self._funcion(self.avance.emit, self._corte.is_set)
            senal, argumentos = self.termino, (resultado,)
        except Cancelado:
            senal, argumentos = self.cancelada, ()
        except ErrorClaro as error:
            registro.warning("%s", traceback.format_exc())
            senal, argumentos = self.fallo, (str(error),)
        except Exception:  # noqa: BLE001
            registro.error("%s", traceback.format_exc())
            senal, argumentos = self.fallo, ("Algo falló. El detalle quedó en el registro, en Opciones.",)
        try:
            senal.emit(*argumentos)
        except RuntimeError:
            pass  # la ventana ya se cerró
