import hashlib
import http.server
import threading

import pytest

from whisperlocal import modelos
from whisperlocal.errores import Cancelado, ErrorClaro

CONTENIDO = {"config.json": b"{}", "model.bin": bytes(range(256)) * 8000}


class Servidor(http.server.BaseHTTPRequestHandler):
    cortar_en = None
    pedidos: list = []

    def do_GET(self):
        datos = CONTENIDO[self.path.rsplit("/", 1)[-1]]
        desde = int(self.headers.get("Range", "bytes=0-")[6:-1])
        Servidor.pedidos.append((self.path.rsplit("/", 1)[-1], desde))
        self.send_response(206 if desde else 200)
        self.send_header("Content-Length", str(len(datos) - desde))
        self.end_headers()
        fin = Servidor.cortar_en or len(datos)
        self.wfile.write(datos[desde:max(fin, desde)])

    def log_message(self, *_):
        pass


@pytest.fixture
def servidor(monkeypatch):
    http_local = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=http_local.serve_forever, daemon=True).start()
    Servidor.cortar_en, Servidor.pedidos = None, []
    catalogo = {"base": {"repo": "x/y", "revision": "z", "archivos": {
        n: {"bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in CONTENIDO.items()}}}
    monkeypatch.setattr(modelos, "CATALOGO", catalogo)
    original = modelos.urllib.request.Request
    monkeypatch.setattr(modelos.urllib.request, "Request", lambda url, **k: original(
        url.replace("https://huggingface.co", f"http://127.0.0.1:{http_local.server_port}"), **k))
    yield
    http_local.shutdown()


def nada(*_):
    return False


def test_descarga_cortada_se_retoma(servidor, tmp_path):
    raiz = tmp_path / "módelos con ñ"
    Servidor.cortar_en = 1_000_000
    with pytest.raises(ErrorClaro, match="sigue desde donde quedó"):
        modelos.descargar(raiz, "base", nada, nada)
    assert modelos.buscar(raiz, "base") is None
    Servidor.cortar_en, Servidor.pedidos = None, []
    avances = []
    modelos.descargar(raiz, "base", lambda a, b: avances.append((a, b)), nada)
    assert Servidor.pedidos == [("model.bin", 1_000_000)]  # solo lo que faltaba
    assert avances[0][0] == 1_000_002 and avances[-1][0] == avances[-1][1] == 2_048_002
    assert modelos.buscar(raiz, "base") == raiz / "base"


def test_cancelar_conserva_lo_bajado(servidor, tmp_path):
    with pytest.raises(Cancelado):
        modelos.descargar(tmp_path, "base", nada, lambda: True)
    assert list(tmp_path.rglob("*.parcial"))


def test_archivo_danado_se_descarta(servidor, tmp_path):
    carpeta = tmp_path / "base"
    carpeta.mkdir()
    (carpeta / "model.bin.parcial").write_bytes(b"x" * 1000)
    with pytest.raises(ErrorClaro, match="dañado"):
        modelos.descargar(tmp_path, "base", nada, nada)
    modelos.descargar(tmp_path, "base", nada, nada)
    assert modelos.buscar(tmp_path, "base")


def test_copiar_desde_pendrive(servidor, tmp_path):
    pendrive = tmp_path / "pendrive" / "cualquier nombre"
    pendrive.mkdir(parents=True)
    for nombre, datos in CONTENIDO.items():
        (pendrive / nombre).write_bytes(datos)
    destino = tmp_path / "destino"
    assert modelos.copiar_desde(pendrive.parent, destino, nada, nada) == ["base"]
    assert modelos.buscar(destino, "base") == destino / "base"
    (pendrive / "model.bin").write_bytes(b"y" + CONTENIDO["model.bin"][1:])
    with pytest.raises(ErrorClaro, match="dañado"):
        modelos.copiar_desde(pendrive.parent, tmp_path / "otro", nada, nada)
    with pytest.raises(ErrorClaro, match="ningún modelo"):
        modelos.copiar_desde(tmp_path / "destino" / "nada", tmp_path / "otro", nada, nada)


def test_turbo_no_traduce():
    assert modelos.modelo_para("calidad", "translate") == "medium"
    assert modelos.modelo_para("calidad", "transcribe") == "large-v3-turbo"


@pytest.mark.parametrize("base, memoria, esperado", [
    (2, 16e9, ("calidad", "base")), (6, 16e9, ("equilibrado", "base")),
    (40, 8e9, ("liviano", "base")), (80, 8e9, ("liviano", "tiny")), (6, 2e9, ("liviano", "base")),
])
def test_recomendacion(base, memoria, esperado):
    minutos = {"base": base, "small": base * 2.7, "large-v3-turbo": base * 10}
    assert modelos.recomendar(minutos, memoria) == esperado
