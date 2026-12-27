import numpy as np
import pytest

from whisperlocal.motor import FRECUENCIA, _leer_audio, cortes
from whisperlocal.sistema import recurso


def test_audio_corto_no_se_corta():
    assert cortes(np.zeros(FRECUENCIA * 620, np.int16)) == [(0, FRECUENCIA * 620)]


def test_corta_en_el_silencio_y_no_pierde_nada():
    audio = np.random.default_rng(1).integers(-8000, 8000, FRECUENCIA * 1500, np.int16)
    silencio = slice(FRECUENCIA * 570, FRECUENCIA * 571)
    audio[silencio] = 0
    partes = cortes(audio)
    assert silencio.start < partes[0][1] < silencio.stop
    assert partes[0][0] == 0 and partes[-1][1] == len(audio)
    assert all(a[1] == b[0] for a, b in zip(partes, partes[1:]))


def test_lee_igual_que_faster_whisper():
    from faster_whisper.audio import decode_audio

    propio, original = _leer_audio(recurso("prueba.ogg")) / 32768, decode_audio(str(recurso("prueba.ogg")))
    assert len(propio) == pytest.approx(len(original), abs=400)
    n = min(len(propio), len(original))
    assert np.abs(propio[:n] - original[:n]).max() < 0.01
