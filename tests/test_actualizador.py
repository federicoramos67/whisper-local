import hashlib
import json

import pytest

from whisperlocal import actualizador
from whisperlocal.errores import ErrorClaro

NOMBRE = "WhisperLocal-Setup-9.0.0.exe" if actualizador.WINDOWS else "WhisperLocal-9.0.0-linux-x86_64.tar.gz"


@pytest.fixture
def publicada(tmp_path, monkeypatch):
    (tmp_path / NOMBRE).write_bytes(b"instalador")
    (tmp_path / "SHA256SUMS.txt").write_text(f"{hashlib.sha256(b'instalador').hexdigest()}  {NOMBRE}\n")

    def publicar(version="v9.0.0"):
        (tmp_path / "latest").write_text(json.dumps({"tag_name": version, "body": "Cambios", "assets": [
            {"name": n, "browser_download_url": (tmp_path / n).as_uri()} for n in (NOMBRE, "SHA256SUMS.txt")]}))

    publicar()
    monkeypatch.setattr(actualizador, "API", (tmp_path / "latest").as_uri())
    return tmp_path, publicar


def test_encuentra_y_baja(publicada):
    novedad = actualizador.buscar()
    assert (novedad.version, novedad.nombre) == ("9.0.0", NOMBRE)
    assert actualizador.bajar(novedad, lambda *_: None, lambda: False).read_bytes() == b"instalador"


def test_no_ofrece_versiones_viejas(publicada):
    publicada[1]("v0.9.0")
    assert actualizador.buscar() is None
    assert actualizador.numero("1.10.0") > actualizador.numero("1.9.9")


def test_rechaza_descarga_alterada(publicada):
    novedad = actualizador.buscar()
    (publicada[0] / NOMBRE).write_bytes(b"otra cosa")
    with pytest.raises(ErrorClaro, match="dañada"):
        actualizador.bajar(novedad, lambda *_: None, lambda: False)


def test_desde_archivo(publicada, tmp_path):
    assert actualizador.revisar_archivo(publicada[0] / NOMBRE) == ("9.0.0", True)
    (publicada[0] / NOMBRE).write_bytes(b"otra cosa")
    with pytest.raises(ErrorClaro, match="dañado"):
        actualizador.revisar_archivo(publicada[0] / NOMBRE)
    with pytest.raises(ErrorClaro, match="no es una actualización"):
        actualizador.revisar_archivo(tmp_path / "foto.jpg")
