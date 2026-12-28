import sys
import types
import wave

import pytest

from whisperlocal import grabadora
from whisperlocal.errores import ErrorClaro

solo_windows = pytest.mark.skipif(not grabadora.WINDOWS, reason="usa PortAudio")


def poner_microfono(monkeypatch, bloques=(), falla=False):
    modulo = types.ModuleType("sounddevice")
    modulo.PortAudioError = type("PortAudioError", (Exception,), {})

    class Entrada:
        def __init__(self, callback, **opciones):
            assert (opciones["samplerate"], opciones["channels"], opciones["dtype"]) == (16000, 1, "int16")
            self.callback = callback

        def start(self):
            if falla:
                raise modulo.PortAudioError("sin micrófono")
            for bloque in bloques:
                self.callback(bloque, len(bloque) // 2, None, None)

        def close(self):
            pass

    modulo.RawInputStream = Entrada
    monkeypatch.setitem(sys.modules, "sounddevice", modulo)


@solo_windows
def test_graba_todo_y_no_pisa(monkeypatch, tmp_path):
    poner_microfono(monkeypatch, [b"\x10\x00" * 1600] * 20 + [b"\x00\x80" * 1600])
    primera = grabadora.Grabadora(tmp_path / "Grabación ñ")
    ruta = primera.detener()
    with wave.open(str(ruta)) as audio:
        assert (audio.getframerate(), audio.getnchannels(), audio.getnframes()) == (16000, 1, 1600 * 21)
    assert primera.pico == 32768
    assert grabadora.Grabadora(ruta.parent).detener() != ruta


@solo_windows
def test_sin_microfono_se_explica(monkeypatch, tmp_path):
    poner_microfono(monkeypatch, falla=True)
    with pytest.raises(ErrorClaro, match="Privacidad"):
        grabadora.Grabadora(tmp_path)
    poner_microfono(monkeypatch)  # abre, pero no manda nada
    with pytest.raises(ErrorClaro):
        grabadora.Grabadora(tmp_path).detener()
    assert not list(tmp_path.glob("*.wav"))


@pytest.mark.skipif(grabadora.WINDOWS, reason="usa el grabador del sistema")
def test_linux_usa_el_grabador_del_sistema(monkeypatch, tmp_path):
    falso = tmp_path / "bin" / "pw-record"
    falso.parent.mkdir()
    falso.write_text('#!/bin/bash\nfor r; do :; done\nhead -c 200 /dev/zero > "$r"\ntrap "echo fin >> \\"$r\\"; exit 0" INT\n'
                     "while :; do sleep 0.05; done\n")
    falso.chmod(0o755)
    monkeypatch.setenv("PATH", f"{falso.parent}:/usr/bin:/bin")
    g = grabadora.Grabadora(tmp_path / "salida")
    grabadora.time.sleep(0.5)
    assert g.detener().read_bytes().endswith(b"fin\n")
