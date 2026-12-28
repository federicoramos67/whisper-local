"""La ventana principal."""

from __future__ import annotations

import ctypes
import time
from datetime import date
from pathlib import Path

import psutil
from PySide6.QtCore import QLockFile, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QIcon, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QSplitter, QStackedWidget,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import NOMBRE, VERSION, actualizador, estilo, idiomas, modelos
from .config import Config
from .dialogos import (
    DialogoAvance, DialogoBienvenida, DialogoOpciones, DialogoPrueba, avisar, boton,
    conseguir_modelo, duracion_en_palabras, etiqueta, preguntar,
)
from .errores import ErrorClaro
from .grabadora import Grabadora
from .motor import EXTENSIONES, memoria_del_audio, revisar_archivo
from .sistema import WINDOWS, abrir, carpeta_config, iniciar_registro, recurso, registro
from .trabajador import Tarea, Trabajador

ESPERA, PROCESANDO, LISTO, ERROR, CANCELADO = range(5)


def reloj(segundos: float) -> str:
    s = int(segundos)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def falta_en_palabras(segundos: float) -> str:
    if segundos < 60:
        return "falta menos de un minuto"
    minutos = round(segundos / 60)
    if minutos == 1:
        return "falta 1 minuto"
    if minutos < 60:
        return f"faltan {minutos} minutos"
    return f"faltan {minutos // 60} h {minutos % 60:02} min"


class Archivo(QTreeWidgetItem):
    def __init__(self, ruta: Path) -> None:
        super().__init__([ruta.name, "…", "En espera"])
        self.ruta = ruta
        self.estado = ESPERA
        self.texto = ""
        self.duracion: float | None = None
        self.salidas: list[Path] = []
        self.setToolTip(0, str(ruta))
        self.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def poner(self, estado: int, rotulo: str) -> None:
        self.estado = estado
        self.setText(2, rotulo)
        self.setToolTip(2, rotulo)


class Ventana(QMainWindow):
    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        self.actual: Archivo | None = None
        self.trabajando = False
        self._comienzo = 0.0
        self._ultimo: dict | None = None
        self._tareas: set[Tarea] = set()
        self._novedad: actualizador.Novedad | None = None
        self.grabadora: Grabadora | None = None
        self.trabajador = Trabajador(self)
        self.setWindowTitle(NOMBRE)
        self.setAcceptDrops(True)
        self.resize(900, 720)
        self._armar()
        self._mostrar_modo()
        self._refrescar()
        self._segundero = QTimer(self, interval=1000)
        self._segundero.timeout.connect(self._mostrar_falta)
        self._reloj_grabacion = QTimer(self, interval=500)
        self._reloj_grabacion.timeout.connect(self._mostrar_grabacion)

    # --- Armado -------------------------------------------------------------------------------

    def _armar(self) -> None:
        self.lista = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True)
        self.lista.setHeaderLabels(["Archivo", "Duración", "Estado"])
        self.lista.setAccessibleName("Cola de archivos")
        self.lista.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.lista.setFont(QApplication.font())  # Windows le pone una más chica
        cabecera = self.lista.header()
        cabecera.setStretchLastSection(False)
        cabecera.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cabecera.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        cabecera.resizeSection(2, 300)
        self.lista.itemSelectionChanged.connect(self._mostrar_elegido)
        self.lista.itemDoubleClicked.connect(lambda *_: self._abrir_carpeta())

        self.zona = QFrame(objectName="zona")
        invitacion = etiqueta("Arrastrá acá tus audios o videos")
        invitacion.setObjectName("titulo")
        dentro = QVBoxLayout(self.zona)
        dentro.addStretch()
        for parte in (invitacion, etiqueta("También podés soltar una carpeta entera, o elegirlos con los botones de abajo.", True)):
            parte.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dentro.addWidget(parte)
        dentro.addStretch()
        self.pila = QStackedWidget()
        self.pila.addWidget(self.zona)
        self.pila.addWidget(self.lista)
        self.pila.setMinimumHeight(150)

        self.b_quitar = boton("Quitar", self._quitar)
        self.b_grabar = boton("Grabar", self.grabar)
        self.b_grabar.setToolTip("Graba el micrófono y, al detener, lo pasa a texto.")
        self.b_carpeta = boton("Abrir carpeta del texto", self._abrir_carpeta)
        fila = QHBoxLayout()
        fila.addWidget(boton("Agregar archivos…", self._elegir_archivos))
        fila.addWidget(boton("Agregar carpeta…", self._elegir_carpeta))
        fila.addWidget(self.b_grabar)
        fila.addWidget(self.b_quitar)
        fila.addStretch()
        fila.addWidget(self.b_carpeta)

        # Ajustes de siempre
        self.c_idioma = QComboBox()
        self.c_idioma.addItem("Automático", "")
        for codigo, nombre in idiomas.PRINCIPALES:
            self.c_idioma.addItem(nombre, codigo)
        self.c_idioma.insertSeparator(self.c_idioma.count())
        for codigo, nombre in idiomas.RESTO:
            self.c_idioma.addItem(nombre, codigo)
        self.c_idioma.setMaxVisibleItems(16)
        self.c_tarea = QComboBox()
        self.c_tarea.addItem("Pasar a texto en el mismo idioma", "transcribe")
        self.c_tarea.addItem("Traducir al inglés", "translate")
        self.c_modo = QComboBox()
        for modo in modelos.MODOS:
            self.c_modo.addItem(modelos.NOMBRE_MODO[modo], modo)
        self.b_probar = boton("Probar esta compu", self.probar_compu)
        self.nota_modo = etiqueta(suave=True)
        self.formatos = {
            "srt": QCheckBox("Subtítulos .srt"), "vtt": QCheckBox("Subtítulos web .vtt"), "txt": QCheckBox("Texto .txt"),
        }
        self.ajustes = QWidget()
        rejilla = QGridLayout(self.ajustes)
        rejilla.setContentsMargins(0, 0, 0, 0)
        rejilla.setHorizontalSpacing(16)
        rejilla.setVerticalSpacing(6)
        for columna, (rotulo, control, valor) in enumerate((
            ("&Idioma del audio", self.c_idioma, self.config.idioma),
            ("&Tarea", self.c_tarea, self.config.tarea),
            ("&Rendimiento", self.c_modo, self.config.modo),
        )):
            nombre = QLabel(rotulo)
            nombre.setBuddy(control)
            control.setAccessibleName(rotulo.replace("&", ""))
            control.setCurrentIndex(max(0, control.findData(valor)))
            control.currentIndexChanged.connect(self._cambiaron_ajustes)
            rejilla.addWidget(nombre, 0, columna)
            rejilla.addWidget(control, 1, columna)
            rejilla.setColumnStretch(columna, 1)
        rejilla.addWidget(self.b_probar, 1, 3)
        rejilla.addWidget(self.nota_modo, 2, 0, 1, 4)
        salidas = QHBoxLayout()
        salidas.addWidget(QLabel("Guardar como"))
        for formato, casilla in self.formatos.items():
            casilla.setChecked(formato in self.config.formatos)
            casilla.toggled.connect(self._cambiaron_ajustes)
            salidas.addSpacing(8)
            salidas.addWidget(casilla)
        salidas.addStretch()
        rejilla.addLayout(salidas, 3, 0, 1, 4)

        # Progreso y texto
        self.barra = QProgressBar(textVisible=False, maximum=1000)
        self.barra.setAccessibleName("Progreso")
        self.estado = etiqueta()
        self.texto = QPlainTextEdit(readOnly=True)
        self.texto.setPlaceholderText("El texto va a aparecer acá a medida que sale.")
        self.texto.setAccessibleName("Texto")
        self.b_opciones = boton("Opciones…", self._opciones)
        self.b_cancelar = boton("Cancelar", self.cancelar)
        self.b_empezar = boton("Empezar", self.empezar, principal=True)
        pie = QHBoxLayout()
        pie.addWidget(self.b_opciones)
        pie.addStretch()
        pie.addWidget(self.b_cancelar)
        pie.addWidget(self.b_empezar)

        # Aviso de versión nueva
        self.novedad = QFrame(objectName="novedad", visible=False)
        self.t_novedad = etiqueta()
        self.t_novedad.setTextFormat(Qt.TextFormat.MarkdownText)
        caja = QHBoxLayout(self.novedad)
        caja.addWidget(self.t_novedad, 1)
        caja.addWidget(boton("Después", self.novedad.hide))
        caja.addWidget(boton("Actualizar", self._actualizar))

        arriba = QWidget()
        columna = QVBoxLayout(arriba)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.addWidget(self.pila, 1)
        columna.addLayout(fila)
        division = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        division.addWidget(arriba)
        division.addWidget(self.texto)
        division.setSizes([300, 170])
        centro = QWidget()
        todo = QVBoxLayout(centro)
        todo.setContentsMargins(28, 24, 28, 22)
        todo.setSpacing(16)
        todo.addWidget(self.novedad)
        todo.addWidget(self.ajustes)
        todo.addWidget(division, 1)
        todo.addWidget(self.barra)
        todo.addWidget(self.estado)
        todo.addLayout(pie)
        self.setCentralWidget(centro)

        self.trabajador.aviso.connect(self._avisado)
        self.trabajador.cayo.connect(self._cayo)

    # --- Cola ---------------------------------------------------------------------------------

    def _archivos(self) -> list[Archivo]:
        return [self.lista.topLevelItem(i) for i in range(self.lista.topLevelItemCount())]

    def agregar(self, rutas: list[Path]) -> None:
        encontrados, rechazados = [], []
        for ruta in rutas:
            if ruta.is_dir():
                encontrados += sorted(p for p in ruta.rglob("*") if p.suffix.lower() in EXTENSIONES and p.is_file())
            elif ruta.suffix.lower() in EXTENSIONES:
                encontrados.append(ruta)
            else:
                rechazados.append(ruta.name)
        pendientes = {a.ruta for a in self._archivos() if a.estado in (ESPERA, PROCESANDO, CANCELADO)}
        nuevos = [r for r in dict.fromkeys(encontrados) if r not in pendientes]
        items = [Archivo(r) for r in nuevos]
        self.lista.addTopLevelItems(items)
        if items:
            self._medir_duraciones(items)
        if rechazados:
            self.estado.setText("No son audios ni videos: " + ", ".join(rechazados[:3]) + ("…" if len(rechazados) > 3 else "."))
        elif not encontrados:
            self.estado.setText("En esa carpeta no hay audios ni videos.")
        self._refrescar()

    def _medir_duraciones(self, items: list[Archivo]) -> None:
        rutas = [i.ruta for i in items]

        def medir(avance, cancelado):
            for n, ruta in enumerate(rutas):
                if cancelado():
                    return
                try:
                    avance(n, revisar_archivo(ruta))
                except ErrorClaro:
                    avance(n, None)  # se explica cuando le toque el turno

        def anotar(n: int, duracion: float | None) -> None:
            try:
                items[n].duracion = duracion
                items[n].setText(1, reloj(duracion) if duracion else "—")
            except RuntimeError:
                pass  # lo quitaron de la cola

        self._en_hilo(medir, avance=anotar)

    def _en_hilo(self, funcion, avance=None, termino=None, fallo=None) -> None:
        tarea = Tarea(funcion, self)
        self._tareas.add(tarea)
        if avance:
            tarea.avance.connect(avance)
        if termino:
            tarea.termino.connect(termino)
        if fallo:
            tarea.fallo.connect(fallo)
        for fin in (tarea.termino, tarea.fallo, tarea.cancelada):
            fin.connect(lambda *_: self._tareas.discard(tarea))
        tarea.empezar()

    def _elegir_archivos(self) -> None:
        filtro = "Audio y video (" + " ".join(f"*{e}" for e in sorted(EXTENSIONES)) + ")"
        rutas, _ = QFileDialog.getOpenFileNames(self, "Elegí audios o videos", "", filtro)
        if rutas:
            self.agregar([Path(r) for r in rutas])

    def _elegir_carpeta(self) -> None:
        if ruta := QFileDialog.getExistingDirectory(self, "Elegí una carpeta con audios o videos"):
            self.agregar([Path(ruta)])

    def _quitar(self) -> None:
        for item in self.lista.selectedItems():
            if item is not self.actual:
                self.lista.takeTopLevelItem(self.lista.indexOfTopLevelItem(item))
        self._refrescar()

    def _abrir_carpeta(self) -> None:
        item = self.lista.currentItem()
        if item and item.salidas:
            abrir(item.salidas[0].parent)

    def dragEnterEvent(self, evento) -> None:
        if evento.mimeData().hasUrls():
            evento.acceptProposedAction()
            self._resaltar(True)

    def dragLeaveEvent(self, _evento) -> None:
        self._resaltar(False)

    def dropEvent(self, evento) -> None:
        self._resaltar(False)
        evento.acceptProposedAction()
        self.agregar([Path(u.toLocalFile()) for u in evento.mimeData().urls() if u.isLocalFile()])

    def _resaltar(self, encima: bool) -> None:
        self.zona.setProperty("encima", encima)
        self.zona.style().polish(self.zona)

    # --- Micrófono ----------------------------------------------------------------------------

    def grabar(self) -> None:
        if self.grabadora:
            return self._detener_grabacion()
        documentos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        try:
            self.grabadora = Grabadora(Path(documentos) / NOMBRE)
        except ErrorClaro as error:
            registro.exception("No se pudo grabar")
            avisar(self, str(error))
            return
        self._reloj_grabacion.start()
        self._mostrar_grabacion()

    def _mostrar_grabacion(self) -> None:
        g = self.grabadora
        self.b_grabar.setText(f"Detener · {reloj(g.segundos)}")
        if not self.trabajando:
            sordo = g.mide_volumen and g.segundos > 3 and g.pico < 100
            self.estado.setText(
                "No llega sonido del micrófono. Fijate que no esté silenciado." if sordo else
                "Grabando. Al detener, se guarda en Documentos y se pasa a texto."
            )

    def _detener_grabacion(self, transcribir: bool = True) -> None:
        g, self.grabadora = self.grabadora, None
        self._reloj_grabacion.stop()
        self.b_grabar.setText("Grabar")
        try:
            ruta = g.detener()
        except ErrorClaro as error:
            registro.exception("Falló la grabación")
            avisar(self, str(error))
            return
        self.agregar([ruta])
        if not transcribir or self.trabajando:
            return  # si ya hay una cola en marcha, le toca el turno sola
        if self.config.formatos:
            self.empezar()
        else:
            self.estado.setText("Grabación guardada. Elegí un formato y tocá «Empezar».")

    # --- Ajustes ------------------------------------------------------------------------------

    def _cambiaron_ajustes(self) -> None:
        c = self.config
        c.idioma, c.tarea, c.modo = self.c_idioma.currentData(), self.c_tarea.currentData(), self.c_modo.currentData()
        c.formatos = [f for f, casilla in self.formatos.items() if casilla.isChecked()]
        c.guardar()
        self._mostrar_modo()
        self._refrescar()

    def _modo(self) -> str:
        if self.config.modo != "automatico":
            return self.config.modo
        if self.config.recomendado:
            return self.config.recomendado
        # Sin prueba hecha: una suposición prudente.
        fuerte = (psutil.cpu_count(logical=False) or 1) >= 4 and psutil.virtual_memory().total > 7e9
        return "equilibrado" if fuerte else "liviano"

    def _mostrar_modo(self) -> None:
        c, modo = self.config, self._modo()
        modelo = modelos.modelo_para(modo, c.tarea, c.liviano)
        partes = []
        if c.modo == "automatico":
            partes.append(f"Automático usa el modo {modelos.NOMBRE_MODO[modo]}.")
        if modo == "calidad" and c.tarea == "translate":
            partes.append("Para traducir, Calidad usa el modelo medium: large-v3-turbo no sabe traducir.")
        if minutos := c.minutos_por_hora.get(modelo):
            partes.append(f"Una hora de audio lleva unos {duracion_en_palabras(minutos)}.")
        else:
            partes.append("Tocá «Probar esta compu» para saber cuánto va a tardar.")
        self.nota_modo.setText(" ".join(partes))

    def probar_compu(self) -> None:
        if not modelos.instalados(Path(self.config.carpeta_modelos)).keys() - {"medium", "large-v3-turbo"}:
            if not conseguir_modelo(self, self.config, "base", preguntar_antes=False):
                return
        DialogoPrueba(self, self.config, self.trabajador).exec()
        self._mostrar_modo()

    def _opciones(self) -> None:
        dialogo = DialogoOpciones(self, self.config, self.trabajando)
        dialogo.buscar_version.connect(lambda: self.buscar_version(a_mano=True, padre=dialogo))
        dialogo.version_desde_archivo.connect(lambda: self._version_desde_archivo(dialogo))
        dialogo.exec()

    # --- Trabajo ------------------------------------------------------------------------------

    def empezar(self) -> None:
        archivos = self._archivos()
        if not any(a.estado in (ESPERA, CANCELADO) for a in archivos):
            for a in archivos:
                if a.estado == ERROR:
                    a.poner(ESPERA, "En espera")
        for a in archivos:
            if a.estado == CANCELADO:
                a.poner(ESPERA, "En espera")
        self.trabajando = True
        self._modo_cola = self._modo()
        self._seguir()

    def _seguir(self) -> None:
        item = next((a for a in self._archivos() if a.estado == ESPERA), None)
        if not item:
            return self._terminar_cola()
        ruta = self._preparar_modelo(item)
        if not ruta:
            return self._terminar_cola("La cola quedó frenada.")
        c = self.config
        self.actual = item
        self._comienzo, self._ultimo = time.monotonic(), None
        item.texto, item.salidas = "", []
        item.poner(PROCESANDO, "Procesando…")
        self.lista.setCurrentItem(item)
        self._mostrar_elegido()
        self.barra.setMaximum(0)
        self._refrescar()
        self.trabajador.enviar("transcribir", {
            "archivo": str(item.ruta), "modelo": str(ruta), "idioma": c.idioma or None, "tarea": c.tarea,
            "carpeta": c.carpeta_salida or None, "formatos": c.formatos,
        })

    def _preparar_modelo(self, item: Archivo) -> Path | None:
        """Ruta del modelo listo para usar, o None si el usuario prefirió frenar."""
        c = self.config
        while True:
            modelo = modelos.modelo_para(self._modo_cola, c.tarea, c.liviano)
            ruta = conseguir_modelo(self, c, modelo)
            if not ruta:
                return None
            hace_falta = memoria_del_audio(item.duracion or 3600)
            if self.trabajador.modelo_cargado != str(ruta):
                self.trabajador.cerrar()  # libera el modelo anterior antes de contar
                hace_falta += modelos.MEMORIA[modelo] + 0.3e9
            libre = psutil.virtual_memory().available
            if libre >= hace_falta:
                return ruta
            registro.warning("Memoria justa: %s necesita %.1f GB, hay %.1f", modelo, hace_falta / 1e9, libre / 1e9)
            aviso = (
                f"No alcanza la memoria para el modo {modelos.NOMBRE_MODO[self._modo_cola]}: hacen falta "
                f"{modelos.en_gb(hace_falta)} y hay {modelos.en_gb(libre)} libres. "
            )
            if abajo := modelos.modo_inferior(self._modo_cola):
                if preguntar(self, aviso + "Podés usar un modo más liviano, o frenar y cerrar otros programas.",
                             f"Usar {modelos.NOMBRE_MODO[abajo]}", "Frenar"):
                    self._modo_cola = abajo
                    continue
                return None
            if not preguntar(self, aviso + "Cerrá otros programas y reintentá.", "Reintentar", "Frenar"):
                return None

    def _avisado(self, tipo: str, datos: dict) -> None:
        item = self.actual
        if not item:
            return  # es de la prueba de velocidad
        if tipo == "etapa":
            self._decir(datos["texto"])
        elif tipo == "info":
            item.setText(1, reloj(datos["duracion"]))
            item.duracion = datos["duracion"]
            idioma = idiomas.NOMBRES.get(datos["idioma"], datos["idioma"])
            self._decir(f"Transcribiendo · idioma: {idioma.lower()}")
        elif tipo == "segmento":
            self._ultimo = {**datos, "cuando": time.monotonic()}
            self.barra.setMaximum(1000)
            self.barra.setValue(int(datos["avance"] * 1000))
            item.poner(PROCESANDO, f"Procesando · {datos['avance'] * 100:.0f} %")
            item.texto += ("\n" if item.texto else "") + datos["texto"]
            if self.lista.currentItem() is item:
                abajo = self.texto.verticalScrollBar()
                seguir = abajo.value() >= abajo.maximum() - 4
                self.texto.appendPlainText(datos["texto"])
                if seguir:
                    self.texto.moveCursor(QTextCursor.MoveOperation.End)
            self._segundero.start()
            self._mostrar_falta()
        elif tipo == "listo":
            item.salidas = [Path(r) for r in datos["archivos"]]
            item.poner(LISTO, f"Listo en {reloj(time.monotonic() - self._comienzo)}")
            registro.info("Listo: %.0f s de audio en %.0f s, memoria %.2f GB",
                          datos["duracion"], datos["segundos"], datos["memoria"] / 1e9)
            self._proximo()
        elif tipo == "error":
            registro.error("%s\n%s", datos["mensaje"], datos["detalle"])
            item.poner(ERROR, datos["mensaje"])
            item.texto = datos["mensaje"]
            self._proximo()

    def _cayo(self) -> None:
        if self.actual:
            mensaje = "El motor se cerró de golpe, seguramente por falta de memoria. Probá un modo de rendimiento más liviano."
            self.actual.poner(ERROR, mensaje)
            self.actual.texto = mensaje
            self._proximo()

    def _proximo(self) -> None:
        self._segundero.stop()
        if self.lista.currentItem() is self.actual:
            self._mostrar_elegido()
        self.actual = None
        QTimer.singleShot(0, lambda: self.trabajando and self._seguir())

    def cancelar(self) -> None:
        self.trabajando = False
        self.trabajador.cerrar()
        if self.actual:
            self.actual.poner(CANCELADO, "Cancelado")
            self.actual = None
        self._terminar_cola("Cancelado. Con «Empezar» arranca de nuevo.")

    def _terminar_cola(self, mensaje: str = "") -> None:
        self.trabajando, self.actual = False, None
        self._segundero.stop()
        self.trabajador.cerrar()  # devuelve la memoria del modelo
        self.barra.setMaximum(1000)
        self.barra.setValue(0)
        if not mensaje:
            archivos = self._archivos()
            listos = sum(a.estado == LISTO for a in archivos)
            fallas = sum(a.estado == ERROR for a in archivos)
            mensaje = f"Terminado: {listos} listo{'s' * (listos != 1)}"
            mensaje += f", {fallas} con problemas (elegilo en la lista para ver qué pasó)." if fallas else "."
            QApplication.alert(self)
        self._refrescar()
        self.estado.setText(mensaje)

    # --- Lo que se ve -------------------------------------------------------------------------

    def _decir(self, texto: str) -> None:
        archivos = self._archivos()
        if len(archivos) > 1 and self.actual:
            texto = f"Archivo {archivos.index(self.actual) + 1} de {len(archivos)} · {texto}"
        self.estado.setText(texto)

    def _mostrar_falta(self) -> None:
        if not self._ultimo or self._ultimo["avance"] <= 0:
            return
        u = self._ultimo
        # Velocidad medida hasta el último tramo, descontando lo que pasó desde entonces.
        falta = u["pasaron"] / u["avance"] * (1 - u["avance"]) - (time.monotonic() - u["cuando"])
        self._decir(f"{u['avance'] * 100:.0f} % · {falta_en_palabras(max(0, falta))}")

    def _mostrar_elegido(self) -> None:
        item = self.lista.currentItem()
        nuevo = item.texto if item else ""
        if self.texto.toPlainText() != nuevo:
            self.texto.setPlainText(nuevo)
            self.texto.moveCursor(QTextCursor.MoveOperation.End)
        self._refrescar()

    def _refrescar(self) -> None:
        archivos = self._archivos()
        self.pila.setCurrentWidget(self.lista if archivos else self.zona)
        self.ajustes.setEnabled(not self.trabajando)
        self.b_cancelar.setEnabled(self.trabajando)
        por_hacer = any(a.estado != LISTO for a in archivos)
        self.b_empezar.setEnabled(not self.trabajando and por_hacer and bool(self.config.formatos))
        self.b_empezar.setToolTip("" if self.config.formatos else "Elegí al menos un formato para guardar.")
        elegidos = self.lista.selectedItems()
        self.b_quitar.setEnabled(any(i is not self.actual for i in elegidos))
        item = self.lista.currentItem()
        self.b_carpeta.setEnabled(bool(item and item.salidas))

    # --- Actualizaciones ----------------------------------------------------------------------

    def buscar_version(self, a_mano: bool = False, padre: QWidget | None = None) -> None:
        hoy = date.today().isoformat()
        if not a_mano and self.config.ultima_busqueda == hoy:
            return

        def buscar(_avance, _cancelado):
            try:
                return actualizador.buscar()
            except (OSError, ValueError, KeyError) as error:
                registro.info("No se pudo buscar actualización: %r", error)
                return False

        def encontrada(novedad) -> None:
            if novedad is False:
                if a_mano:
                    avisar(padre or self, "No se pudo consultar. Revisá internet, o usá «Actualizar desde un archivo».")
                return
            self.config.ultima_busqueda = hoy
            self.config.guardar()
            if novedad:
                self._novedad = novedad
                self.t_novedad.setText(f"**Hay una versión nueva: {novedad.version}**\n\n{novedad.cambios.strip()[:600]}")
                self.novedad.show()
                if a_mano and preguntar(padre or self, f"Hay una versión nueva: {novedad.version}.", "Actualizar", "Después"):
                    self._actualizar()
            elif a_mano:
                avisar(padre or self, f"Ya tenés la última versión ({VERSION}).", QMessageBox.Icon.Information)

        self._en_hilo(buscar, termino=encontrada)

    def _puede_actualizar(self, padre: QWidget) -> bool:
        if self.trabajando:
            avisar(padre, "Hay una transcripción en curso. Actualizá cuando termine la cola.")
        elif self.grabadora:
            avisar(padre, "Estás grabando. Detené la grabación antes de actualizar.")
        return not self.trabajando and not self.grabadora

    def _actualizar(self) -> None:
        novedad = self._novedad
        if not novedad or not self._puede_actualizar(self):
            return
        dialogo = DialogoAvance(
            self, f"Bajando la versión {novedad.version}. El programa se cierra y se vuelve a abrir solo.",
            lambda avance, cancelado: actualizador.bajar(novedad, avance, cancelado),
        )
        if dialogo.exec():
            self._instalar(dialogo.resultado)

    def _version_desde_archivo(self, padre: QWidget) -> None:
        if not self._puede_actualizar(padre):
            return
        filtro = "Actualización (WhisperLocal-Setup-*.exe)" if WINDOWS else "Actualización (WhisperLocal-*.tar.gz)"
        ruta, _ = QFileDialog.getOpenFileName(padre, "Elegí el archivo de la versión nueva", "", filtro)
        if not ruta:
            return
        try:
            version, comprobado = actualizador.revisar_archivo(Path(ruta))
        except ErrorClaro as error:
            avisar(padre, str(error))
            return
        texto = f"Vas a instalar la versión {version} (ahora tenés la {VERSION}). El programa se cierra y se vuelve a abrir solo."
        if not comprobado:
            texto += ("\n\nNo se pudo comprobar que el archivo sea el original. Seguí solo si lo bajaste vos "
                      "de la página del programa.")
        if preguntar(padre, texto, "Instalar", "Cancelar"):
            self._instalar(Path(ruta))

    def _instalar(self, ruta: Path) -> None:
        try:
            actualizador.instalar(ruta)
        except ErrorClaro as error:
            avisar(self, str(error))
        except OSError as error:
            registro.error("No se pudo lanzar el instalador: %r", error)
            avisar(self, "Windows no dejó abrir el instalador. Abrilo a mano con doble clic.")
        else:
            self.trabajador.cerrar()
            QApplication.exit(0)

    def closeEvent(self, evento) -> None:
        if self.grabadora:
            if not preguntar(self, "Estás grabando. Si cerrás, la grabación queda guardada en Documentos, sin pasar a texto.",
                             "Guardar y cerrar", "Seguir grabando"):
                evento.ignore()
                return
            self._detener_grabacion(transcribir=False)
        if self.trabajando and not preguntar(
            self, "Hay una transcripción en curso. Si cerrás ahora, ese archivo se pierde.", "Cerrar igual", "Seguir"
        ):
            evento.ignore()
            return
        self.trabajando = False
        self.trabajador.cerrar()
        for tarea in list(self._tareas):
            tarea.cancelar()
        evento.accept()


def principal(argumentos: list[str]) -> int:
    iniciar_registro()
    if WINDOWS:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("federicoramos67.WhisperLocal")
        # El instalador espera a que este nombre desaparezca antes de reemplazar archivos.
        principal.marca = ctypes.windll.kernel32.CreateMutexW(None, False, "WhisperLocalAbierto")
    app = QApplication([NOMBRE])
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(recurso("icono.png"))))
    app.setDesktopFileName("whisper-local")
    fuente = app.font()
    fuente.setPointSizeF(max(10.0, fuente.pointSizeF()))
    app.setFont(fuente)
    estilo.aplicar(app)
    app.styleHints().colorSchemeChanged.connect(lambda *_: estilo.aplicar(app))

    carpeta_config().mkdir(parents=True, exist_ok=True)
    traba = QLockFile(str(carpeta_config() / "abierto.lock"))
    traba.setStaleLockTime(0)
    if not traba.tryLock(200):
        avisar(None, "El programa ya está abierto. Buscalo en la barra de tareas.", QMessageBox.Icon.Information)
        return 0

    registro.info("Arranca la versión %s", VERSION)
    config = Config.leer()
    ventana = Ventana(config)
    ventana.show()
    if argumentos:
        ventana.agregar([Path(a) for a in argumentos if Path(a).exists()])
    if not config.carpeta_modelos:
        bienvenida = DialogoBienvenida(ventana, config)
        bienvenida.exec()
        config.guardar()
        if bienvenida.probar:
            ventana.probar_compu()
        ventana._mostrar_modo()
    QTimer.singleShot(1500, ventana.buscar_version)
    return app.exec()
