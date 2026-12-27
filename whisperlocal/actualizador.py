"""Busca versiones nuevas en GitHub, las baja, comprueba el SHA256 y las instala."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import REPOSITORIO, VERSION
from .errores import Cancelado, ErrorClaro
from .sistema import WINDOWS, entorno_externo, registro

# WHISPERLOCAL_API permite probar contra un servidor local.
API = os.environ.get("WHISPERLOCAL_API", f"https://api.github.com/repos/{REPOSITORIO}/releases/latest")
PATRON = re.compile(
    r"WhisperLocal-Setup-(\d+\.\d+\.\d+)\.exe" if WINDOWS else r"WhisperLocal-(\d+\.\d+\.\d+)-linux-x86_64\.tar\.gz"
)


@dataclass
class Novedad:
    version: str
    cambios: str
    nombre: str
    url: str
    url_sumas: str


def numero(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def _pedir(url: str, espera: float = 10):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": "whisper-local"}), timeout=espera
    )


def _consultar() -> dict:
    with _pedir(API) as respuesta:
        return json.load(respuesta)


def buscar() -> Novedad | None:
    """None si ya está al día. Lanza OSError/ValueError si no hay internet o la respuesta no sirve."""
    datos = _consultar()
    version = datos["tag_name"].lstrip("v")
    if numero(version) <= numero(VERSION):
        return None
    urls = {a["name"]: a["browser_download_url"] for a in datos["assets"]}
    nombre = next((n for n in urls if PATRON.fullmatch(n)), None)
    if not nombre or "SHA256SUMS.txt" not in urls:
        return None  # todavía se está publicando
    return Novedad(version, datos.get("body") or "", nombre, urls[nombre], urls["SHA256SUMS.txt"])


def _suma_en(texto: str, nombre: str) -> str | None:
    for linea in texto.splitlines():
        partes = linea.split()
        if len(partes) == 2 and partes[1].lstrip("*") == nombre:
            return partes[0].lower()
    return None


def _suma_de(ruta: Path) -> str:
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").hexdigest()


def bajar(novedad: Novedad, avance: Callable[[int, int], None], cancelado: Callable[[], bool]) -> Path:
    destino = Path(tempfile.mkdtemp(prefix="whisperlocal-")) / novedad.nombre
    try:
        with _pedir(novedad.url_sumas) as respuesta:
            esperada = _suma_en(respuesta.read().decode("utf-8"), novedad.nombre)
        with _pedir(novedad.url, 30) as respuesta, destino.open("wb") as salida:
            total, hecho = int(respuesta.headers.get("Content-Length") or 0), 0
            while bloque := respuesta.read(1024 * 256):
                salida.write(bloque)
                hecho += len(bloque)
                avance(hecho, total)
                if cancelado():
                    raise Cancelado
    except OSError as error:
        raise ErrorClaro("No se pudo bajar la actualización. Revisá internet y probá de nuevo.") from error
    if not esperada or _suma_de(destino) != esperada:
        destino.unlink()
        raise ErrorClaro("La actualización llegó dañada y no se instaló. Probá de nuevo.")
    return destino


def revisar_archivo(ruta: Path) -> tuple[str, bool]:
    """(versión, comprobado) de un instalador elegido a mano, por ejemplo desde un pendrive."""
    if not (m := PATRON.fullmatch(ruta.name)):
        ejemplo = "WhisperLocal-Setup-1.2.3.exe" if WINDOWS else "WhisperLocal-1.2.3-linux-x86_64.tar.gz"
        raise ErrorClaro(f"Ese archivo no es una actualización. Tiene que llamarse como {ejemplo}.")
    esperada = None
    try:
        esperada = _suma_en((ruta.parent / "SHA256SUMS.txt").read_text(encoding="utf-8"), ruta.name)
    except (OSError, ValueError):
        try:
            datos = _consultar()
            urls = {a["name"]: a["browser_download_url"] for a in datos["assets"]}
            if ruta.name in urls:
                with _pedir(urls["SHA256SUMS.txt"]) as respuesta:
                    esperada = _suma_en(respuesta.read().decode("utf-8"), ruta.name)
        except (OSError, ValueError, KeyError) as error:
            registro.info("Sin SHA256 para comparar: %r", error)
    if esperada and _suma_de(ruta) != esperada:
        raise ErrorClaro("El archivo está dañado: no coincide con el original. Volvé a copiarlo.")
    return m.group(1), bool(esperada)


def instalar(ruta: Path) -> None:
    """Lanza la instalación silenciosa. Después de esto el programa se tiene que cerrar."""
    registro.info("Instalando %s", ruta.name)
    if WINDOWS:
        subprocess.Popen(
            [str(ruta), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/REABRIR=1"],
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
            close_fds=True, env=entorno_externo(),
        )
        return
    carpeta = Path(tempfile.mkdtemp(prefix="whisperlocal-"))
    try:
        with tarfile.open(ruta) as paquete:
            paquete.extractall(carpeta, filter="data")
        guion = next(carpeta.glob("*/instalar.sh"))
    except (tarfile.TarError, OSError, StopIteration) as error:
        raise ErrorClaro("El archivo de actualización está dañado. Bajalo de nuevo.") from error
    subprocess.Popen(
        ["bash", str(guion), "--esperar", str(os.getpid()), "--reabrir"],
        start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, env=entorno_externo(),
    )
