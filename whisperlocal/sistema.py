"""Carpetas, memoria, procesador y suspensión, en Windows y en Linux."""

from __future__ import annotations

import ctypes
import logging
import logging.handlers
import os
import shutil
import subprocess
import sys
from pathlib import Path

import psutil

WINDOWS = sys.platform == "win32"
EMPAQUETADO = bool(getattr(sys, "frozen", False))

registro = logging.getLogger("whisperlocal")


def recurso(nombre: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "recursos" / nombre


def _entorno(variable: str, alternativa: Path) -> Path:
    valor = os.environ.get(variable)
    return Path(valor) if valor else alternativa


def carpeta_config() -> Path:
    # WHISPERLOCAL_PERFIL permite probar sin tocar la configuración real.
    if perfil := os.environ.get("WHISPERLOCAL_PERFIL"):
        return Path(perfil)
    if WINDOWS:
        return _entorno("APPDATA", Path.home() / "AppData/Roaming") / "WhisperLocal"
    return _entorno("XDG_CONFIG_HOME", Path.home() / ".config") / "whisper-local"


def carpeta_datos() -> Path:
    if perfil := os.environ.get("WHISPERLOCAL_PERFIL"):
        return Path(perfil)
    if WINDOWS:
        return _entorno("LOCALAPPDATA", Path.home() / "AppData/Local") / "WhisperLocal"
    return _entorno("XDG_DATA_HOME", Path.home() / ".local/share") / "whisper-local"


def archivo_registro() -> Path:
    return carpeta_datos() / "registro.log"


def iniciar_registro() -> None:
    if registro.handlers:
        return
    registro.setLevel(logging.INFO)
    try:
        carpeta_datos().mkdir(parents=True, exist_ok=True)
        manejador: logging.Handler = logging.handlers.RotatingFileHandler(
            archivo_registro(), maxBytes=1_000_000, backupCount=2, encoding="utf-8"
        )
    except OSError:
        manejador = logging.NullHandler()
    manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    registro.addHandler(manejador)


def carpeta_modelos_sugerida() -> Path:
    """El disco D: si es un disco fijo (sobrevive a un formateo de C:); si no, la del usuario."""
    if WINDOWS:
        DISCO_FIJO = 3
        if ctypes.windll.kernel32.GetDriveTypeW("D:\\") == DISCO_FIJO:
            carpeta = Path("D:/WhisperLocal/modelos")
            try:
                carpeta.mkdir(parents=True, exist_ok=True)
                if os.access(carpeta, os.W_OK):
                    return carpeta
            except OSError:
                pass
    return carpeta_datos() / "modelos"


def nucleos_fisicos() -> int:
    return psutil.cpu_count(logical=False) or max(1, (os.cpu_count() or 2) // 2)


def memoria_libre() -> int:
    return psutil.virtual_memory().available


def espacio_libre(carpeta: Path) -> int:
    while not carpeta.exists() and carpeta != carpeta.parent:
        carpeta = carpeta.parent
    return shutil.disk_usage(carpeta).free


def bajar_prioridad() -> None:
    """Para que la PC siga cómoda de usar mientras transcribe."""
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if WINDOWS else 5)
    except (psutil.Error, OSError):
        pass


class SinSuspender:
    """Evita la suspensión mientras dura el bloque. Si el proceso muere, se libera solo."""

    def __enter__(self):
        self._ayudante = None
        if WINDOWS:
            CONTINUO, SISTEMA = 0x80000000, 0x00000001
            ctypes.windll.kernel32.SetThreadExecutionState(CONTINUO | SISTEMA)
            return self
        espera = ["tail", f"--pid={os.getpid()}", "-f", "/dev/null"]
        opciones = [
            ["gnome-session-inhibit", "--inhibit", "suspend", "--reason", "Transcribiendo", *espera],
            ["systemd-inhibit", "--what=sleep:idle", "--why=Transcribiendo", *espera],
        ]
        for orden in opciones:
            if shutil.which(orden[0]):
                try:
                    self._ayudante = subprocess.Popen(
                        orden, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, env=entorno_externo(),
                    )
                    break
                except OSError:
                    continue
        return self

    def __exit__(self, *_):
        if WINDOWS:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        elif self._ayudante:
            self._ayudante.terminate()


def entorno_externo() -> dict[str, str]:
    """Entorno para lanzar otros programas sin arrastrar lo propio del paquete."""
    entorno = dict(os.environ)
    if EMPAQUETADO:
        entorno["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if EMPAQUETADO and not WINDOWS:
        original = entorno.pop("LD_LIBRARY_PATH_ORIG", None)
        entorno.pop("LD_LIBRARY_PATH", None)
        if original:
            entorno["LD_LIBRARY_PATH"] = original
    return entorno


def abrir(ruta: Path) -> None:
    if WINDOWS:
        os.startfile(ruta)  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(ruta)], env=entorno_externo())
