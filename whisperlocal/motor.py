"""El trabajo pesado. Corre en un proceso aparte: cancelar es cerrarlo."""

from __future__ import annotations

import os
import time
import traceback
from pathlib import Path
from typing import Callable

import psutil

from .errores import ErrorClaro
from .sistema import SinSuspender, bajar_prioridad, nucleos_fisicos, recurso
from .subtitulos import Palabra, guardar

EXTENSIONES = {
    ".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".wma", ".oga", ".amr", ".aiff",
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".mpg", ".mpeg", ".wmv", ".3gp",
}
# Cuánto tarda cada modelo respecto de base, medido en un i5-9400.
RELATIVO = {"base": 1.0, "tiny": 0.6, "small": 3.0, "large-v3-turbo": 6.0, "medium": 6.4}
TOPE_MEDICION = 90  # segundos
FRECUENCIA = 16000
BLOQUE = 600  # segundos de audio que se analizan de una vez
# Una frase bien puntuada al comienzo hace que Whisper escriba con puntos y mayúsculas. Sin esto,
# large-v3-turbo a veces arranca sin puntuación, contagia al resto y hasta se saltea tramos.
PISTA = {
    "es": "Buenos días. ¿Cómo están? Vamos a empezar: primero, una pregunta; después, el resto.",
    "en": "Good morning. How are you? Let's begin: first, a question; then, the rest.",
    "pt": "Bom dia. Como vão? Vamos começar: primeiro, uma pergunta; depois, o resto.",
}
Aviso = Callable[[str, dict], None]


def revisar_archivo(ruta: Path) -> float | None:
    """Duración en segundos (None si no se sabe). Explica si no se puede usar."""
    import av

    if not ruta.exists():
        raise ErrorClaro("El archivo ya no está en ese lugar. Volvé a agregarlo.")
    try:
        with av.open(str(ruta), metadata_errors="ignore") as contenedor:
            if not contenedor.streams.audio:
                raise ErrorClaro("Este video no tiene sonido, así que no hay nada para pasar a texto.")
            return contenedor.duration / 1e6 if contenedor.duration else None
    except PermissionError as error:
        raise ErrorClaro("Windows no deja leer el archivo. Cerrá el programa que lo esté usando.") from error
    except (av.error.FFmpegError, OSError, ValueError) as error:
        raise ErrorClaro(
            "El archivo está dañado o no es un audio ni un video. Probá abrirlo con un reproductor."
        ) from error


def _leer_audio(ruta: Path):
    """Todo el sonido en mono, 16 kHz y enteros de 16 bits (la mitad de memoria que `decode_audio`)."""
    import av
    import numpy as np

    partes = []
    try:
        with av.open(str(ruta), metadata_errors="ignore") as contenedor:
            conversor = av.AudioResampler(format="s16", layout="mono", rate=FRECUENCIA)
            cuadros = contenedor.decode(audio=0)
            while True:
                try:
                    cuadro = next(cuadros)
                except StopIteration:
                    break
                except av.error.InvalidDataError:
                    continue  # un pedacito dañado no arruina el resto
                cuadro.pts = None
                partes += [c.to_ndarray()[0] for c in conversor.resample(cuadro)]
            if partes:
                partes += [c.to_ndarray()[0] for c in conversor.resample(None)]
    except (av.error.FFmpegError, ValueError, IndexError) as error:
        raise ErrorClaro(
            "No se pudo leer el sonido: el archivo está dañado. Probá abrirlo con un reproductor."
        ) from error
    if not partes:
        raise ErrorClaro("El archivo no tiene sonido para pasar a texto.")
    return np.concatenate(partes)


def cortes(audio) -> list[tuple[int, int]]:
    """Bloques de hasta 10 minutos, cortados en el momento más callado del último minuto.

    faster-whisper analiza de una vez todo lo que recibe: sin esto, 3 horas de audio piden 9 GB.
    """
    import numpy as np

    bloque, margen, paso = BLOQUE * FRECUENCIA, 60 * FRECUENCIA, FRECUENCIA // 10
    salida, inicio = [], 0
    while len(audio) - inicio > bloque + margen:
        zona = audio[inicio + bloque - margen:inicio + bloque].astype(np.float32)
        volumen = np.square(zona).reshape(-1, paso).mean(axis=1)
        medio_segundo = np.convolve(volumen, np.ones(5), "valid")
        fin = inicio + bloque - margen + (int(medio_segundo.argmin()) * 2 + 5) * paso // 2
        salida.append((inicio, fin))
        inicio = fin
    return salida + [(inicio, len(audio))]


def _transcribir(modelo, audio, idioma: str | None, tarea: str):
    """Primero entrega el idioma y después cada (segundo donde empieza el bloque, segmento)."""
    import numpy as np

    def en_decimales(inicio: int, fin: int):
        return audio[inicio:fin].astype(np.float32) / 32768.0

    bloques = cortes(audio)
    if not idioma:
        idioma = modelo.detect_language(en_decimales(*bloques[0]), vad_filter=True)[0]
    yield idioma
    pista = PISTA.get("en" if tarea == "translate" else idioma)
    for inicio, fin in bloques:
        segmentos, _ = modelo.transcribe(
            en_decimales(inicio, fin), language=idioma, task=tarea, beam_size=5,
            vad_filter=True, word_timestamps=True, initial_prompt=pista,
        )
        for segmento in segmentos:
            yield inicio / FRECUENCIA, segmento


class Motor:
    def __init__(self) -> None:
        self._ruta: str | None = None
        self._modelo = None

    def cargar(self, ruta: str):
        if ruta != self._ruta:
            from faster_whisper import WhisperModel

            self._modelo = self._ruta = None  # libera el anterior antes de cargar otro
            self._modelo = WhisperModel(
                ruta, device="cpu", compute_type="int8",
                cpu_threads=nucleos_fisicos(), local_files_only=True,
            )
            self._ruta = ruta
        return self._modelo

    def transcribir(self, pedido: dict, avisar: Aviso) -> None:
        origen = Path(pedido["archivo"])
        revisar_archivo(origen)
        avisar("etapa", {"texto": "Cargando el modelo…"})
        modelo = self.cargar(pedido["modelo"])
        avisar("etapa", {"texto": "Leyendo el audio…"})
        audio = _leer_audio(origen)
        duracion = len(audio) / FRECUENCIA
        avisar("etapa", {"texto": "Buscando la voz…"})
        comienzo = time.monotonic()
        segmentos = _transcribir(modelo, audio, pedido.get("idioma"), pedido["tarea"])
        idioma = next(segmentos)
        avisar("info", {"idioma": idioma, "duracion": duracion})
        palabras: list[Palabra] = []
        for desde, segmento in segmentos:
            palabras += [Palabra(desde + p.start, desde + p.end, p.word) for p in segmento.words or []]
            avisar("segmento", {
                "texto": segmento.text.strip(), "inicio": desde + segmento.start,
                "avance": min(1.0, (desde + segmento.end) / duracion),
                "pasaron": time.monotonic() - comienzo,
            })
        if not palabras:
            raise ErrorClaro("No se escuchó ninguna voz en este archivo, así que no se creó ningún texto.")
        rutas = guardar(origen, Path(pedido["carpeta"]) if pedido.get("carpeta") else None,
                        pedido["formatos"], palabras)
        avisar("listo", {
            "archivos": [str(r) for r in rutas], "segundos": time.monotonic() - comienzo,
            "duracion": duracion, "idioma": idioma, "memoria": memoria_maxima(),
        })

    def medir(self, pedido: dict, avisar: Aviso) -> None:
        """Transcribe el clip incluido y devuelve cuántos minutos lleva una hora de audio.

        Los modelos que faltan, o que tardarían demasiado en medirse, se calculan con RELATIVO.
        """
        audio = _leer_audio(recurso("prueba.ogg"))
        duracion = len(audio) / FRECUENCIA
        minutos: dict[str, float] = {}
        medidos: list[str] = []

        def medir_uno(nombre: str) -> None:
            avisar("etapa", {"texto": f"Midiendo el modelo {nombre}…"})
            modelo = self.cargar(pedido["modelos"][nombre])
            comienzo = time.monotonic()
            for _ in _transcribir(modelo, audio, "es", "transcribe"):
                pass
            minutos[nombre] = (time.monotonic() - comienzo) / duracion * 60
            medidos.append(nombre)
            avisar("medido", {"modelo": nombre, "minutos": minutos[nombre], "memoria": memoria_maxima()})

        # Primero el más liviano que haya: es rápido hasta en compus flojas.
        base = next(n for n in RELATIVO if n in pedido["modelos"])
        medir_uno(base)
        for nombre in RELATIVO:
            if nombre in minutos:
                continue
            calculo = minutos[base] * RELATIVO[nombre] / RELATIVO[base]
            segundos = calculo / 60 * duracion
            if nombre in pedido["modelos"] and nombre != "medium" and segundos < TOPE_MEDICION:
                medir_uno(nombre)
            else:
                minutos[nombre] = calculo
        avisar("medicion", {"minutos": minutos, "medidos": medidos})


def memoria_del_audio(duracion: float) -> float:
    """Bytes que pide un audio además del modelo (medido, con algo de margen)."""
    return min(duracion, BLOQUE + 60) * 900_000 + duracion * 70_000


def memoria_maxima() -> int:
    datos = psutil.Process().memory_info()
    if hasattr(datos, "peak_wset"):
        return datos.peak_wset
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


def proceso(conexion) -> None:
    """Bucle del proceso aparte. Recibe (orden, pedido) y contesta con (tipo, datos)."""
    os.environ["HF_HUB_OFFLINE"] = "1"  # transcribir nunca sale a internet
    bajar_prioridad()
    motor = Motor()

    def avisar(tipo: str, datos: dict) -> None:
        conexion.send((tipo, datos))

    try:
        while orden := conexion.recv():
            nombre, pedido = orden
            try:
                with SinSuspender():
                    getattr(motor, nombre)(pedido, avisar)
            except ErrorClaro as error:
                avisar("error", {"mensaje": str(error), "detalle": traceback.format_exc()})
            except MemoryError:
                avisar("error", {"mensaje": SIN_MEMORIA, "detalle": traceback.format_exc()})
            except (BrokenPipeError, EOFError):
                raise
            except Exception as error:  # noqa: BLE001 - se explica y la cola sigue
                sin_memoria = "alloc" in str(error).lower() or "memory" in str(error).lower()
                avisar("error", {
                    "mensaje": SIN_MEMORIA if sin_memoria else
                    "Algo falló con este archivo. Probá de nuevo; si se repite, abrí el registro en Opciones.",
                    "detalle": traceback.format_exc(),
                })
    except (BrokenPipeError, EOFError, ConnectionError, KeyboardInterrupt):
        pass  # se cerró la ventana


SIN_MEMORIA = "No alcanzó la memoria. Cerrá otros programas o elegí un modo de rendimiento más liviano."
