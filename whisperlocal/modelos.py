"""Catálogo de modelos, descarga que se retoma y copia desde una carpeta."""

from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path
from typing import Callable

from .errores import Cancelado, ErrorClaro
from .sistema import espacio_libre, recurso, registro

# Repositorio, revisión, tamaño y SHA256 reales de cada archivo, sacados de Hugging Face.
CATALOGO: dict = json.loads(recurso("modelos.json").read_text(encoding="utf-8"))

# Memoria máxima medida al transcribir, sin contar el audio (ver motor.memoria_del_audio).
MEMORIA = {
    "tiny": 0.35e9, "base": 0.4e9, "small": 0.8e9, "medium": 2.0e9, "large-v3-turbo": 2.1e9,
}

MODOS = ["automatico", "liviano", "equilibrado", "calidad"]
NOMBRE_MODO = {
    "automatico": "Automático", "liviano": "Liviano",
    "equilibrado": "Equilibrado", "calidad": "Calidad",
}
Avance = Callable[[int, int], None]
BLOQUE = 1024 * 256


def modelo_para(modo: str, tarea: str, liviano: str = "base") -> str:
    """`modo` ya resuelto (no "automatico"). El turbo no traduce: ahí va medium."""
    if modo == "calidad":
        return "medium" if tarea == "translate" else "large-v3-turbo"
    return "small" if modo == "equilibrado" else liviano


def recomendar(minutos: dict[str, float], memoria_total: float) -> tuple[str, str]:
    """(modo, modelo liviano) según los minutos que lleva una hora de audio con cada modelo."""
    liviano = "tiny" if minutos["base"] > 60 else "base"
    if minutos["large-v3-turbo"] <= 25 and memoria_total >= 7e9:
        return "calidad", liviano
    if minutos["small"] <= 60 and memoria_total >= 3.5e9:
        return "equilibrado", liviano
    return "liviano", liviano


def modo_inferior(modo: str) -> str | None:
    return {"calidad": "equilibrado", "equilibrado": "liviano"}.get(modo)


def tamano(modelo: str) -> int:
    return sum(a["bytes"] for a in CATALOGO[modelo]["archivos"].values())


def en_gb(cantidad: float) -> str:
    if cantidad < 1e9:
        return f"{cantidad / 1e6:.0f} MB"
    return f"{cantidad / 1e9:.1f} GB".replace(".", ",")


def _completo(carpeta: Path, modelo: str) -> bool:
    try:
        return all(
            (carpeta / nombre).stat().st_size == datos["bytes"]
            for nombre, datos in CATALOGO[modelo]["archivos"].items()
        )
    except OSError:
        return False


def buscar(raiz: Path, modelo: str) -> Path | None:
    """Carpeta del modelo si está completo. No importa cómo se llame la carpeta."""
    directa = raiz / modelo
    if _completo(directa, modelo):
        return directa
    for carpeta in _carpetas_con_modelo(raiz):
        if _completo(carpeta, modelo):
            return carpeta
    return None


def _carpetas_con_modelo(raiz: Path) -> list[Path]:
    encontradas = []
    # Cubre: la carpeta del modelo, la que contiene modelos y el formato de caché de Hugging Face.
    for patron in ("model.bin", "*/model.bin", "*/*/model.bin", "*/*/*/model.bin", "*/*/*/*/model.bin"):
        try:
            encontradas += [p.parent for p in raiz.glob(patron)]
        except OSError:
            break
    return encontradas


def instalados(raiz: Path) -> dict[str, Path]:
    return {m: ruta for m in CATALOGO if (ruta := buscar(raiz, m))}


def _verificar(ruta: Path, esperado: str) -> bool:
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").hexdigest() == esperado


def _revisar_espacio(raiz: Path, falta: int) -> None:
    libre = espacio_libre(raiz)
    if libre < falta + 200e6:
        raise ErrorClaro(
            f"No hay lugar para el modelo: hacen falta {en_gb(falta)} y quedan {en_gb(libre)}. "
            "Liberá espacio o elegí otra carpeta de modelos en Opciones."
        )


def descargar(raiz: Path, modelo: str, avance: Avance, cancelado: Callable[[], bool]) -> Path:
    """Baja lo que falte. Lo parcial queda en `.parcial` y la próxima vez sigue desde ahí.

    No se usa `snapshot_download`: huggingface_hub 2.8.0 borra lo parcial si se corta.
    """
    datos = CATALOGO[modelo]
    destino = raiz / modelo
    total = tamano(modelo)
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ErrorClaro(
            "No se puede escribir en la carpeta de modelos. Elegí otra en Opciones."
        ) from error

    def ya_bajado(nombre: str, info: dict) -> int:
        final, parcial = destino / nombre, destino / (nombre + ".parcial")
        if final.exists() and final.stat().st_size == info["bytes"]:
            return info["bytes"]
        return min(parcial.stat().st_size, info["bytes"]) if parcial.exists() else 0

    hecho = sum(ya_bajado(n, i) for n, i in datos["archivos"].items())
    _revisar_espacio(raiz, total - hecho)
    avance(hecho, total)

    for nombre, info in datos["archivos"].items():
        final, parcial = destino / nombre, destino / (nombre + ".parcial")
        if final.exists() and final.stat().st_size == info["bytes"]:
            continue
        url = f"https://huggingface.co/{datos['repo']}/resolve/{datos['revision']}/{nombre}"
        for intento in range(3):
            desde = ya_bajado(nombre, info)
            hecho -= desde  # se vuelve a sumar abajo, según lo que acepte el servidor
            try:
                hecho = _bajar_archivo(url, parcial, desde, info["bytes"], hecho, total, avance, cancelado)
                break
            except Cancelado:
                raise
            except OSError as error:  # incluye URLError, cortes y tiempos de espera
                registro.warning("Descarga de %s, intento %d: %r", url, intento + 1, error)
                if isinstance(error, OSError) and getattr(error, "errno", None) == 28:
                    raise ErrorClaro("Se llenó el disco. Liberá espacio y volvé a intentar.") from error
                if intento == 2:
                    raise ErrorClaro(
                        "Se cortó la descarga del modelo. Revisá internet y volvé a intentar: "
                        "sigue desde donde quedó. Si esta red la bloquea, copiá el modelo desde "
                        "un pendrive en Opciones."
                    ) from error
                hecho += ya_bajado(nombre, info)
        if not _verificar(parcial, info["sha256"]):
            parcial.unlink()
            raise ErrorClaro("El modelo llegó dañado y se descartó. Volvé a intentar la descarga.")
        parcial.replace(final)
    return destino


def _bajar_archivo(url, parcial, desde, esperado, hecho, total, avance, cancelado) -> int:
    if desde >= esperado:
        return hecho + desde
    pedido = urllib.request.Request(url, headers={"User-Agent": "whisper-local"})
    if desde:
        pedido.add_header("Range", f"bytes={desde}-")
    with urllib.request.urlopen(pedido, timeout=20) as respuesta:
        if respuesta.status != 206:
            desde = 0
        hecho += desde
        with parcial.open("ab" if desde else "wb") as salida:
            while bloque := respuesta.read(BLOQUE):
                salida.write(bloque)
                hecho += len(bloque)
                avance(hecho, total)
                if cancelado():
                    raise Cancelado
    if parcial.stat().st_size != esperado:
        raise ConnectionError(f"llegaron {parcial.stat().st_size} de {esperado} bytes")
    return hecho


def copiar_desde(origen: Path, raiz: Path, avance: Avance, cancelado: Callable[[], bool]) -> list[str]:
    """Copia los modelos completos que haya en `origen` (por ejemplo, un pendrive)."""
    encontrados = instalados(origen)
    if not encontrados:
        raise ErrorClaro(
            "En esa carpeta no hay ningún modelo completo. Elegí la carpeta \"modelos\" "
            "copiada de una PC donde el programa ya funcione."
        )
    nuevos = {m: ruta for m, ruta in encontrados.items() if not buscar(raiz, m)}
    total = sum(tamano(m) for m in nuevos)
    _revisar_espacio(raiz, total)
    hecho = 0
    for modelo, ruta in nuevos.items():
        destino = raiz / modelo
        destino.mkdir(parents=True, exist_ok=True)
        for nombre, info in CATALOGO[modelo]["archivos"].items():
            parcial = destino / (nombre + ".copia")
            suma = hashlib.sha256()
            try:
                with (ruta / nombre).open("rb") as entrada, parcial.open("wb") as salida:
                    while bloque := entrada.read(BLOQUE * 4):
                        salida.write(bloque)
                        suma.update(bloque)
                        hecho += len(bloque)
                        avance(hecho, total)
                        if cancelado():
                            raise Cancelado
                if suma.hexdigest() != info["sha256"]:
                    raise ErrorClaro(
                        f"El modelo {modelo} de esa carpeta está dañado. Volvé a copiarlo al pendrive."
                    )
                parcial.replace(destino / nombre)
            finally:
                parcial.unlink(missing_ok=True)
    return list(encontrados)

