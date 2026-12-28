"""Ventanas secundarias: primer arranque, descarga, prueba de velocidad y Opciones."""

from __future__ import annotations

from pathlib import Path

import psutil
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QRadioButton, QVBoxLayout, QWidget,
)

from . import NOMBRE, VERSION, modelos
from .config import Config
from .sistema import abrir, archivo_registro, carpeta_modelos_sugerida
from .trabajador import Tarea, Trabajador


def etiqueta(texto: str = "", suave: bool = False) -> QLabel:
    rotulo = QLabel(texto)
    rotulo.setWordWrap(True)
    rotulo.setProperty("suave", suave)
    return rotulo


def boton(texto: str, accion, principal: bool = False) -> QPushButton:
    b = QPushButton(texto)
    b.setProperty("principal", principal)
    b.setAutoDefault(principal)
    b.clicked.connect(lambda: accion())
    return b


def avisar(padre: QWidget, texto: str, icono=QMessageBox.Icon.Warning) -> None:
    caja = QMessageBox(icono, NOMBRE, texto, QMessageBox.StandardButton.Ok, padre)
    caja.button(QMessageBox.StandardButton.Ok).setText("Entendido")
    caja.exec()


def preguntar(padre: QWidget, texto: str, si: str, no: str) -> bool:
    caja = QMessageBox(QMessageBox.Icon.Question, NOMBRE, texto, QMessageBox.StandardButton.NoButton, padre)
    aceptar = caja.addButton(si, QMessageBox.ButtonRole.AcceptRole)
    caja.addButton(no, QMessageBox.ButtonRole.RejectRole)
    caja.exec()
    return caja.clickedButton() is aceptar


def duracion_en_palabras(minutos: float) -> str:
    if minutos < 1.5:
        return "1 minuto"
    if minutos < 90:
        return f"{minutos:.0f} minutos"
    horas = round(minutos / 30) / 2
    return f"{horas:g} horas".replace(".", ",")


class DialogoAvance(QDialog):
    """Barra de progreso para una Tarea. `exec()` devuelve verdadero si terminó bien."""

    def __init__(self, padre: QWidget, titulo: str, funcion, detalle: str = "") -> None:
        super().__init__(padre)
        self.setWindowTitle(NOMBRE)
        self.setMinimumWidth(440)
        self.resultado = None
        self._estado = etiqueta(detalle or "Empezando…", suave=True)
        self._barra = QProgressBar(textVisible=False, maximum=1000)
        self._cancelar = boton("Cancelar", self.reject)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(24, 22, 24, 20)
        caja.setSpacing(14)
        caja.addWidget(etiqueta(titulo))
        caja.addWidget(self._barra)
        caja.addWidget(self._estado)
        caja.addWidget(self._cancelar, alignment=Qt.AlignmentFlag.AlignRight)
        self._tarea = Tarea(funcion, self)
        self._tarea.avance.connect(self._avanzar)
        self._tarea.termino.connect(self._terminar)
        self._tarea.fallo.connect(self._fallar)
        self._tarea.cancelada.connect(super().reject)
        self._tarea.empezar()

    def _avanzar(self, hecho: int, total: int) -> None:
        if total:
            self._barra.setValue(int(hecho / total * 1000))
            self._estado.setText(f"{modelos.en_gb(hecho)} de {modelos.en_gb(total)} · {hecho * 100 // total} %")

    def _terminar(self, resultado) -> None:
        self.resultado = resultado
        self.accept()

    def _fallar(self, mensaje: str) -> None:
        avisar(self, mensaje)
        super().reject()

    def reject(self) -> None:
        self._tarea.cancelar()
        self._cancelar.setEnabled(False)
        self._tarea.esperar(1)
        super().reject()


def conseguir_modelo(padre: QWidget, config: Config, modelo: str, preguntar_antes: bool = True) -> Path | None:
    """Ruta del modelo; si falta, ofrece bajarlo."""
    raiz = Path(config.carpeta_modelos)
    if ruta := modelos.buscar(raiz, modelo):
        return ruta
    tamano = modelos.en_gb(modelos.tamano(modelo))
    if preguntar_antes and not preguntar(
        padre,
        f"Para este modo falta bajar el modelo {modelo} ({tamano}). Se baja una sola vez y después "
        "funciona sin internet.",
        "Bajar ahora", "Ahora no",
    ):
        return None
    dialogo = DialogoAvance(
        padre, f"Bajando el modelo {modelo}. Si se corta, la próxima vez sigue desde donde quedó.",
        lambda avance, cancelado: modelos.descargar(raiz, modelo, avance, cancelado),
    )
    return dialogo.resultado if dialogo.exec() else None


class DialogoPrueba(QDialog):
    """"Probar esta compu": mide la velocidad real y recomienda un modo."""

    def __init__(self, padre: QWidget, config: Config, trabajador: Trabajador) -> None:
        super().__init__(padre)
        self.setWindowTitle("Probar esta compu")
        self.setMinimumWidth(460)
        self._config, self._trabajador = config, trabajador
        self._texto = etiqueta("Transcribo un minuto de voz para medir la velocidad. Tarda un par de minutos como mucho.")
        self._detalle = etiqueta("Preparando…", suave=True)
        self._barra = QProgressBar(textVisible=False, maximum=0)
        self._boton = boton("Cancelar", self.reject)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(24, 22, 24, 20)
        caja.setSpacing(14)
        for parte in (self._texto, self._barra, self._detalle):
            caja.addWidget(parte)
        caja.addWidget(self._boton, alignment=Qt.AlignmentFlag.AlignRight)
        trabajador.aviso.connect(self._avisado)
        trabajador.cayo.connect(self._cayo)
        self._terminado = False
        rutas = {m: str(r) for m, r in modelos.instalados(Path(config.carpeta_modelos)).items()}
        libre = psutil.virtual_memory().available
        rutas = {m: r for m, r in rutas.items() if modelos.MEMORIA[m] < libre - 0.3e9 or m == "base"}
        trabajador.enviar("medir", {"modelos": rutas})

    def _avisado(self, tipo: str, datos: dict) -> None:
        if tipo == "etapa":
            self._detalle.setText(datos["texto"])
        elif tipo == "error":
            self._terminado = True
            avisar(self, datos["mensaje"])
            self.reject()
        elif tipo == "medicion":
            self._mostrar(datos)

    def _mostrar(self, datos: dict) -> None:
        self._terminado = True
        minutos = datos["minutos"]
        modo, liviano = modelos.recomendar(minutos, psutil.virtual_memory().total)
        c = self._config
        c.recomendado, c.liviano, c.minutos_por_hora = modo, liviano, minutos
        c.guardar()
        self._barra.hide()
        elegido = modelos.modelo_para(modo, "transcribe", liviano)
        self._texto.setText(
            f"<b>Te conviene el modo {modelos.NOMBRE_MODO[modo]}.</b><br>"
            f"Una hora de audio te va a llevar unos {duracion_en_palabras(minutos[elegido])}."
        )
        lineas = []
        for otro in ("liviano", "equilibrado", "calidad"):
            m = modelos.modelo_para(otro, "transcribe", liviano)
            calculado = "" if m in datos["medidos"] else " (calculado)"
            lineas.append(f"{modelos.NOMBRE_MODO[otro]}: {duracion_en_palabras(minutos[m])} por hora de audio{calculado}")
        libre = modelos.en_gb(psutil.virtual_memory().available)
        lineas.append(f"Memoria libre ahora: {libre}")
        self._detalle.setText("<br>".join(lineas) + "<br><br>El modo Automático ya quedó con esta recomendación.")
        self._boton.setText("Listo")
        self._boton.clicked.disconnect()
        self._boton.clicked.connect(self.accept)
        self.adjustSize()

    def _cayo(self) -> None:
        self._terminado = True
        avisar(self, "La prueba se cerró de golpe, seguramente por falta de memoria. Cerrá otros programas y probá de nuevo.")
        self.reject()

    def done(self, codigo: int) -> None:
        self._trabajador.aviso.disconnect(self._avisado)
        self._trabajador.cayo.disconnect(self._cayo)
        if not self._terminado:
            self._trabajador.cerrar()
        super().done(codigo)


class SelectorCarpeta(QWidget):
    cambio = Signal(str)

    def __init__(self, ruta: str, titulo: str) -> None:
        super().__init__()
        self._titulo = titulo
        self.campo = QLineEdit(ruta, readOnly=True)
        self.campo.setAccessibleName(titulo)
        caja = QHBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.addWidget(self.campo, 1)
        caja.addWidget(boton("Cambiar…", self._elegir))

    def _elegir(self) -> None:
        if ruta := QFileDialog.getExistingDirectory(self, self._titulo, self.campo.text()):
            self.campo.setText(str(Path(ruta)))
            self.cambio.emit(str(Path(ruta)))


def copiar_modelos(padre: QWidget, config: Config) -> bool:
    origen = QFileDialog.getExistingDirectory(padre, "Elegí la carpeta que tiene los modelos")
    if not origen:
        return False
    dialogo = DialogoAvance(
        padre, "Copiando los modelos a esta compu.",
        lambda avance, cancelado: modelos.copiar_desde(Path(origen), Path(config.carpeta_modelos), avance, cancelado),
    )
    if not dialogo.exec():
        return False
    avisar(padre, "Modelos listos para usar: " + ", ".join(dialogo.resultado) + ".", QMessageBox.Icon.Information)
    return True


class DialogoBienvenida(QDialog):
    def __init__(self, padre: QWidget, config: Config) -> None:
        super().__init__(padre)
        self.setWindowTitle(f"Primeros pasos con {NOMBRE}")
        self.setMinimumWidth(640)
        self._config = config
        self.probar = False
        config.carpeta_modelos = str(carpeta_modelos_sugerida())
        self._selector = SelectorCarpeta(config.carpeta_modelos, "Carpeta de modelos")
        self._selector.cambio.connect(self._cambiar)
        self._hay = etiqueta(suave=True)
        titulo = etiqueta("Pasá audios y videos a texto en tu propia compu")
        titulo.setObjectName("titulo")
        botones = QHBoxLayout()
        botones.addWidget(boton("Copiar modelo desde una carpeta…", self._copiar))
        botones.addStretch()
        botones.addWidget(boton("Ahora no", self.accept))
        botones.addWidget(boton("Probar esta compu", self._probar, principal=True))
        caja = QVBoxLayout(self)
        caja.setContentsMargins(24, 22, 24, 20)
        caja.setSpacing(14)
        caja.addWidget(titulo)
        caja.addWidget(etiqueta(
            "Nada de lo que transcribas sale de esta computadora. El programa usa archivos llamados "
            "«modelos», que se bajan una sola vez y se guardan en esta carpeta:"
        ))
        caja.addWidget(self._selector)
        caja.addWidget(self._hay)
        caja.addWidget(etiqueta(
            "Antes de empezar conviene probar la velocidad de esta compu, así el programa elige el mejor modo."
        ))
        caja.addLayout(botones)
        self._actualizar()

    def _cambiar(self, ruta: str) -> None:
        self._config.carpeta_modelos = ruta
        self._actualizar()

    def _copiar(self) -> None:
        copiar_modelos(self, self._config)
        self._actualizar()

    def _actualizar(self) -> None:
        hay = modelos.instalados(Path(self._config.carpeta_modelos))
        self._hay.setText(
            "Ya hay modelos en esta carpeta, no hace falta bajarlos: " + ", ".join(hay) + "." if hay else
            f"Para la prueba se baja el modelo más chico ({modelos.en_gb(modelos.tamano('base'))})."
        )

    def _probar(self) -> None:
        self.probar = True
        self.accept()


class DialogoOpciones(QDialog):
    buscar_version = Signal()
    version_desde_archivo = Signal()

    def __init__(self, padre: QWidget, config: Config, ocupado: bool) -> None:
        super().__init__(padre)
        self.setWindowTitle("Opciones")
        self.setMinimumWidth(560)
        self._config = config
        caja = QVBoxLayout(self)
        caja.setContentsMargins(24, 22, 24, 20)
        caja.setSpacing(12)

        caja.addWidget(self._subtitulo("Dónde se guardan los textos"))
        self._al_lado = QRadioButton("Al lado del archivo original")
        self._otra = QRadioButton("Siempre en esta carpeta:")
        self._salida = SelectorCarpeta(config.carpeta_salida, "Carpeta de salida")
        (self._otra if config.carpeta_salida else self._al_lado).setChecked(True)
        self._salida.setEnabled(bool(config.carpeta_salida))
        self._otra.toggled.connect(self._cambiar_salida)
        self._salida.cambio.connect(lambda ruta: self._guardar("carpeta_salida", ruta))
        for parte in (self._al_lado, self._otra, self._salida):
            caja.addWidget(parte)

        caja.addWidget(self._linea())
        caja.addWidget(self._subtitulo("Modelos"))
        self._carpeta = SelectorCarpeta(config.carpeta_modelos, "Carpeta de modelos")
        self._carpeta.cambio.connect(self._cambiar_modelos)
        caja.addWidget(self._carpeta)
        self._tabla = QGridLayout()
        self._tabla.setColumnStretch(1, 1)
        caja.addLayout(self._tabla)
        self._copiar = boton("Copiar modelo desde una carpeta…", self._copiar_modelos)
        caja.addWidget(self._copiar, alignment=Qt.AlignmentFlag.AlignLeft)
        self._ocupado = ocupado
        if ocupado:
            self._carpeta.setEnabled(False)
            self._copiar.setEnabled(False)
            caja.addWidget(etiqueta("Los modelos se pueden cambiar cuando termine la cola.", suave=True))
        self._listar_modelos()

        caja.addWidget(self._linea())
        caja.addWidget(self._subtitulo(f"Versión {VERSION}"))
        fila = QHBoxLayout()
        fila.addWidget(boton("Buscar actualización", self.buscar_version.emit))
        fila.addWidget(boton("Actualizar desde un archivo…", self.version_desde_archivo.emit))
        fila.addWidget(boton("Abrir registro", self._abrir_registro))
        fila.addStretch()
        caja.addLayout(fila)

        cerrar = QDialogButtonBox()
        cerrar.addButton("Cerrar", QDialogButtonBox.ButtonRole.AcceptRole)
        cerrar.accepted.connect(self.accept)
        caja.addSpacing(8)
        caja.addWidget(cerrar)

    @staticmethod
    def _subtitulo(texto: str) -> QLabel:
        rotulo = QLabel(f"<b>{texto}</b>")
        return rotulo

    @staticmethod
    def _linea() -> QFrame:
        return QFrame(objectName="linea")

    def _guardar(self, campo: str, valor) -> None:
        setattr(self._config, campo, valor)
        self._config.guardar()

    def _cambiar_salida(self, otra: bool) -> None:
        self._salida.setEnabled(otra)
        if otra and not self._salida.campo.text():
            self._salida._elegir()
            if not self._salida.campo.text():
                self._al_lado.setChecked(True)
                return
        self._guardar("carpeta_salida", self._salida.campo.text() if otra else "")

    def _cambiar_modelos(self, ruta: str) -> None:
        self._guardar("carpeta_modelos", ruta)
        self._listar_modelos()

    def _copiar_modelos(self) -> None:
        if copiar_modelos(self, self._config):
            self._listar_modelos()

    def _bajar(self, modelo: str) -> None:
        conseguir_modelo(self, self._config, modelo, preguntar_antes=False)
        self._listar_modelos()

    def _listar_modelos(self) -> None:
        while parte := self._tabla.takeAt(0):
            parte.widget().deleteLater()
        hay = modelos.instalados(Path(self._config.carpeta_modelos))
        usos = {
            "tiny": "Liviano, en compus muy flojas", "base": "Liviano", "small": "Equilibrado",
            "large-v3-turbo": "Calidad", "medium": "Calidad, para traducir al inglés",
        }
        for fila, (modelo, uso) in enumerate(usos.items()):
            self._tabla.addWidget(QLabel(modelo), fila, 0)
            self._tabla.addWidget(etiqueta(uso, suave=True), fila, 1)
            if modelo in hay:
                self._tabla.addWidget(QLabel("Listo"), fila, 2)
            else:
                tamano = modelos.en_gb(modelos.tamano(modelo))
                bajar = boton(f"Bajar ({tamano})", lambda m=modelo: self._bajar(m))
                bajar.setAccessibleName(f"Bajar el modelo {modelo}")
                bajar.setEnabled(not self._ocupado)
                self._tabla.addWidget(bajar, fila, 2)

    def _abrir_registro(self) -> None:
        archivo_registro().touch()
        abrir(archivo_registro())
