"""Uso por comando, sin ventana. Sirve para las pruebas automáticas y para el programa instalado."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .errores import ErrorClaro
from .modelos import CATALOGO, buscar
from .motor import Motor
from .sistema import SinSuspender, carpeta_modelos_sugerida


def principal(argumentos: list[str]) -> int:
    lector = argparse.ArgumentParser(prog="whisper-local --transcribir")
    lector.add_argument("archivos", nargs="*", type=Path)
    lector.add_argument("--modelo", default="base", choices=list(CATALOGO))
    lector.add_argument("--modelos", type=Path, help="carpeta de modelos")
    lector.add_argument("--idioma")
    lector.add_argument("--traducir", action="store_true")
    lector.add_argument("--salida", type=Path)
    lector.add_argument("--formatos", default="srt,vtt,txt")
    lector.add_argument("--informe", type=Path, help="guarda los avisos en un .json")
    op = lector.parse_args(argumentos)

    avisos: list = []

    def avisar(tipo: str, datos: dict) -> None:
        avisos.append([tipo, datos])
        if sys.stdout:
            print(tipo, json.dumps(datos, ensure_ascii=True), flush=True)

    motor, fallas = Motor(), 0
    ruta = buscar(op.modelos or carpeta_modelos_sugerida(), op.modelo)
    for archivo in op.archivos:
        try:
            if not ruta:
                raise ErrorClaro(f"Falta el modelo {op.modelo}.")
            with SinSuspender():
                motor.transcribir({
                    "archivo": str(archivo.resolve()), "modelo": str(ruta), "idioma": op.idioma,
                    "tarea": "translate" if op.traducir else "transcribe",
                    "carpeta": str(op.salida.resolve()) if op.salida else None,
                    "formatos": op.formatos.split(","),
                }, avisar)
        except ErrorClaro as error:
            fallas += 1
            avisar("error", {"archivo": str(archivo), "mensaje": str(error)})
    if op.informe:
        op.informe.write_text(json.dumps(avisos, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if fallas else 0
