"""Graba el micrófono en un .wav (mono, 16 kHz, lo que usa Whisper)."""

from __future__ import annotations

import array
import queue
import shutil
import signal
import subprocess
import threading
import time
import wave
from datetime import datetime
from pathlib import Path

from .errores import ErrorClaro
from .sistema import WINDOWS, SinSuspender, entorno_externo, registro

FRECUENCIA = 16000
SIN_MICROFONO = (
    "No se pudo usar el micrófono. Fijate que esté enchufado y que Windows lo permita: "
    "Configuración → Privacidad y seguridad → Micrófono."
    if WINDOWS else "No se pudo usar el micrófono. Fijate que esté enchufado y elegido en Configuración → Sonido."
)


def nombre_nuevo(carpeta: Path) -> Path:
    """Nombre con fecha y hora, sin pisar ninguna grabación anterior."""
    base = f"Grabación {datetime.now():%Y-%m-%d %H.%M}"
    ruta, numero = carpeta / f"{base}.wav", 2
    while ruta.exists():
        ruta, numero = carpeta / f"{base} ({numero}).wav", numero + 1
    return ruta


class Grabadora:
    def __init__(self, carpeta: Path) -> None:
        self.pico = 0  # volumen más alto hasta ahora, de 0 a 32768
        self.mide_volumen = WINDOWS
        self._despierta = SinSuspender()
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            self.ruta = nombre_nuevo(carpeta)
            (self._abrir_windows if WINDOWS else self._abrir_linux)()
        except ErrorClaro:
            raise
        except OSError as error:
            raise ErrorClaro(f"No se puede guardar la grabación en {carpeta}.") from error
        self._comienzo = time.monotonic()
        self._despierta.__enter__()

    @property
    def segundos(self) -> float:
        return time.monotonic() - self._comienzo

    def detener(self) -> Path:
        """Cierra el archivo y devuelve su ruta."""
        self._despierta.__exit__()
        (self._cerrar_windows if WINDOWS else self._cerrar_linux)()
        if not self.ruta.exists() or self.ruta.stat().st_size <= 44:
            self.ruta.unlink(missing_ok=True)
            raise ErrorClaro(SIN_MICROFONO)
        return self.ruta

    # Windows: PortAudio entrega bloques y un hilo los escribe, para no perder sonido si el disco tarda.
    def _abrir_windows(self) -> None:
        import sounddevice

        self._cola: queue.SimpleQueue = queue.SimpleQueue()
        self._falla: OSError | None = None

        def recibir(datos, _cuadros, _tiempo, estado) -> None:
            if estado:
                registro.warning("Micrófono: %s", estado)
            self._cola.put(bytes(datos))

        try:
            self._entrada = sounddevice.RawInputStream(
                samplerate=FRECUENCIA, channels=1, dtype="int16", callback=recibir
            )
            self._entrada.start()
        except (sounddevice.PortAudioError, ValueError) as error:
            raise ErrorClaro(SIN_MICROFONO) from error
        self._hilo = threading.Thread(target=self._escribir, daemon=True)
        self._hilo.start()

    def _escribir(self) -> None:
        try:
            with wave.open(str(self.ruta), "wb") as salida:
                salida.setnchannels(1)
                salida.setsampwidth(2)
                salida.setframerate(FRECUENCIA)
                while (bloque := self._cola.get()) is not None:
                    # writeframes deja el archivo válido en cada paso: si se corta la luz, se salva.
                    salida.writeframes(bloque)
                    muestras = array.array("h", bloque)
                    self.pico = max(self.pico, max(muestras, default=0), -min(muestras, default=0))
        except OSError as error:
            self._falla = error

    def _cerrar_windows(self) -> None:
        self._entrada.close()
        self._cola.put(None)
        self._hilo.join(10)
        if self._falla:
            raise ErrorClaro("No se pudo guardar toda la grabación. Fijate si el disco está lleno.") from self._falla

    # Linux: el grabador del propio sistema, que ya sabe qué micrófono está elegido.
    def _abrir_linux(self) -> None:
        ruta = str(self.ruta)
        ordenes = [
            ["pw-record", f"--rate={FRECUENCIA}", "--channels=1", "--format=s16", ruta],
            ["parecord", f"--rate={FRECUENCIA}", "--channels=1", "--format=s16le", "--file-format=wav", ruta],
            ["arecord", "-q", "-f", "S16_LE", "-r", str(FRECUENCIA), "-c", "1", ruta],
        ]
        orden = next((o for o in ordenes if shutil.which(o[0])), None)
        if not orden:
            raise ErrorClaro("Falta un grabador en el sistema. Instalá el paquete pipewire-bin o alsa-utils.")
        self._proceso = subprocess.Popen(
            orden, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=entorno_externo(),
        )

    def _cerrar_linux(self) -> None:
        self._proceso.send_signal(signal.SIGINT)  # así cierra bien el archivo
        try:
            self._proceso.wait(5)
        except subprocess.TimeoutExpired:
            self._proceso.kill()
