"""Mide velocidad y memoria de cada modelo, cada uno en su propio proceso."""
import multiprocessing as mp
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from whisperlocal.modelos import buscar  # noqa: E402
from whisperlocal.sistema import carpeta_modelos_sugerida  # noqa: E402


def uno(nombre):
    from whisperlocal.motor import Motor
    t = time.monotonic()
    Motor().medir({"modelos": {nombre: str(buscar(carpeta_modelos_sugerida(), nombre))}},
                  lambda tipo, d: tipo == "medido" and print(
                      f"{nombre}: 1 h de audio = {d['relacion'] * 60:.1f} min, pico {d['memoria'] / 1e9:.2f} GB, "
                      f"{d['letras']} letras, total con carga {time.monotonic() - t:.0f} s", flush=True))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        p = mp.get_context("spawn").Process(target=uno, args=(n,))
        p.start()
        p.join()
