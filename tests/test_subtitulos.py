import random

import pytest

from whisperlocal.subtitulos import ANCHO, Palabra, a_srt, a_txt, a_vtt, armar, guardar, partir_en_lineas, validar_srt


def hablar(texto, ritmo=0.3, pausa=0.0, desde=0.0):
    palabras, t = [], desde
    for p in texto.split():
        palabras.append(Palabra(t, t + ritmo, " " + p))
        t += ritmo + (pausa if p[-1] in ".," else 0)
    return palabras


def test_corta_en_puntuacion():
    subs = armar(hablar("Llegaron doce estudiantes nuevos a la escuela. La directora les mostró el salón y el patio.", pausa=0.3))
    assert [" ".join(s.lineas) for s in subs] == [
        "Llegaron doce estudiantes nuevos a la escuela.", "La directora les mostró el salón y el patio."]


def test_lineas_no_terminan_en_articulo():
    a, b = partir_en_lineas("Después cada uno contó de qué ciudad venía y qué quería aprender")
    assert len(a) <= ANCHO and len(b) <= ANCHO and a.split()[-1] not in {"de", "y", "qué"}


@pytest.mark.parametrize("semilla", range(60))
def test_siempre_dentro_de_los_limites(semilla):
    azar = random.Random(semilla)
    palabras, t = [], azar.random() * 3
    for _ in range(azar.randint(1, 250)):
        dura = azar.choice([0, 0.01, 0.05, 0.2, 0.4, 1, 9])
        texto = "x" * azar.choice([1, 2, 3, 5, 8, 12, 41, 42, 43, 120]) + azar.choice(["", "", "", ",", ".", "?"])
        # tiempos que retroceden: Whisper a veces los da
        inicio = max(0, t - azar.choice([0, 0, 0, 0.3]))
        palabras.append(Palabra(inicio, inicio + dura, azar.choice([" ", " ", ""]) + texto))
        t += dura + azar.choice([0, 0, 0.1, 0.7, 4])
    subs = armar(palabras)
    assert validar_srt(a_srt(subs)) == []
    unido = "".join("".join(s.lineas) for s in subs).replace(" ", "")
    assert unido == "".join(p.texto for p in palabras).replace(" ", "")


def test_japones_sin_espacios():
    palabras = [Palabra(i * 0.2, i * 0.2 + 0.2, c) for i, c in enumerate("これは長い文章です" * 12)]
    assert validar_srt(a_srt(armar(palabras))) == []


def test_vtt_y_txt():
    palabras = hablar("Dos < tres & cuatro.")
    assert a_vtt(armar(palabras)).startswith("WEBVTT\n\n00:00:00.000 --> ")
    assert "&lt; tres &amp;" in a_vtt(armar(palabras))
    assert a_txt(palabras) == "Dos < tres & cuatro.\n"


def test_nunca_pisa(tmp_path):
    origen = tmp_path / "año nuevo.mp3"
    (tmp_path / "año nuevo.txt").write_text("mío", encoding="utf-8")
    uno = guardar(origen, None, ["srt", "txt"], hablar("Hola, ¿cómo estás?"))
    dos = guardar(origen, None, ["srt", "txt"], hablar("Hola."))
    assert [r.name for r in uno] == ["año nuevo (2).srt", "año nuevo (2).txt"]
    assert [r.name for r in dos] == ["año nuevo (3).srt", "año nuevo (3).txt"]
    assert (tmp_path / "año nuevo.txt").read_text(encoding="utf-8") == "mío"
    assert uno[1].read_bytes().decode("utf-8") == "Hola, ¿cómo estás?\n"


def test_validador_detecta_errores():
    malo = "1\n00:00:01,000 --> 00:00:03,000\nHola\n\n3\n00:00:02,000 --> 00:00:02,500\n" + "x" * 50 + "\n"
    assert len(validar_srt(malo)) == 4
