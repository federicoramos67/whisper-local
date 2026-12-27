# PyInstaller: `uv run pyinstaller instalador/WhisperLocal.spec --noconfirm`
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

raiz = Path(SPECPATH).parent
analisis = Analysis(
    [str(raiz / "principal.py")],
    pathex=[str(raiz)],
    # Sin los datos de faster_whisper falta silero_vad_v6.onnx y falla recién al transcribir.
    datas=collect_data_files("faster_whisper") + [(str(raiz / "recursos"), "recursos")],
    excludes=["tkinter", "matplotlib", "PIL", "IPython", "pytest", "torch", "PySide6.QtNetwork",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf"],
)
pyz = PYZ(analisis.pure)
exe = EXE(
    pyz, analisis.scripts, exclude_binaries=True, name="WhisperLocal", console=False, upx=False,
    icon=str(raiz / "recursos" / "icono.ico"),
    version=str(raiz / "build" / "version.txt") if sys.platform == "win32" else None,
)
COLLECT(exe, analisis.binaries, analisis.datas, name="WhisperLocal", upx=False)
