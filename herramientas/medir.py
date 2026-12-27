"""Mide todo como el botón "Probar esta compu", con otro audio si se quiere:

    uv run python herramientas/medir.py [audio]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from whisperlocal import modelos, motor  # noqa: E402
from whisperlocal.sistema import carpeta_modelos_sugerida  # noqa: E402

if len(sys.argv) > 1:
    motor.recurso = lambda _nombre: Path(sys.argv[1])
rutas = {m: str(r) for m, r in modelos.instalados(carpeta_modelos_sugerida()).items()}
motor.Motor().medir({"modelos": rutas}, lambda tipo, datos: tipo != "etapa" and print(tipo, datos, flush=True))
