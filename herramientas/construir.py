"""Construye el programa y su instalador para este sistema.

    uv run python herramientas/construir.py

Deja en dist/ el .exe instalador (Windows) o el .tar.gz (Linux).
"""
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from whisperlocal import NOMBRE, VERSION  # noqa: E402

DIST = RAIZ / "dist"
PROGRAMA = DIST / "WhisperLocal"


def datos_de_version() -> None:
    n = tuple(int(x) for x in VERSION.split(".")) + (0,)
    campos = {
        "CompanyName": "federicoramos67", "FileDescription": NOMBRE, "FileVersion": VERSION,
        "InternalName": "WhisperLocal", "OriginalFilename": "WhisperLocal.exe",
        "ProductName": NOMBRE, "ProductVersion": VERSION,
    }
    textos = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in campos.items())
    (RAIZ / "build").mkdir(exist_ok=True)
    (RAIZ / "build" / "version.txt").write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={n}, prodvers={n}, mask=0x3f, flags=0, OS=0x40004, "
        f"fileType=1, subtype=0, date=(0, 0)), kids=[StringFileInfo([StringTable('0C0A04B0', [{textos}])]), "
        "VarFileInfo([VarStruct('Translation', [3082, 1200])])])", encoding="utf-8")


def revisar_paquete() -> None:
    hay = {p.name.lower() for p in PROGRAMA.rglob("*")}
    necesarios = {"silero_vad_v6.onnx", "modelos.json", "prueba.ogg"}
    if sys.platform == "win32":
        necesarios |= {"msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "ctranslate2.dll", "libportaudio64bit.dll"}
    if faltan := necesarios - hay:
        sys.exit(f"Al paquete le falta: {', '.join(sorted(faltan))}")


def buscar_inno() -> str:
    if hallado := shutil.which("ISCC"):
        return hallado
    for base in (os.environ.get("LOCALAPPDATA", "") + r"\Programs", r"C:\Program Files", r"C:\Program Files (x86)"):
        for version in (7, 6):
            if (ruta := Path(base) / f"Inno Setup {version}" / "ISCC.exe").exists():
                return str(ruta)
    sys.exit("Falta Inno Setup: winget install --id JRSoftware.InnoSetup.7 -e -s winget")


def principal() -> None:
    shutil.rmtree(PROGRAMA, ignore_errors=True)
    datos_de_version()
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level=WARN",
                    str(RAIZ / "instalador" / "WhisperLocal.spec")], cwd=RAIZ, check=True)
    revisar_paquete()
    if sys.platform == "win32":
        subprocess.run([buscar_inno(), "/Qp", f"/DVersion={VERSION}", str(RAIZ / "instalador" / "WhisperLocal.iss")], check=True)
        salida = DIST / f"WhisperLocal-Setup-{VERSION}.exe"
    else:
        salida = DIST / f"WhisperLocal-{VERSION}-linux-x86_64.tar.gz"
        with tarfile.open(salida, "w:gz") as paquete:
            paquete.add(PROGRAMA, "whisper-local/WhisperLocal")
            paquete.add(RAIZ / "instalador" / "instalar.sh", "whisper-local/instalar.sh")
    print(f"{salida} ({salida.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    principal()
