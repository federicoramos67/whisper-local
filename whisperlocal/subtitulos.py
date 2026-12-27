"""Arma subtítulos prolijos con los tiempos por palabra y escribe .srt, .vtt y .txt."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .errores import ErrorClaro

ANCHO = 42
LINEAS = 2
MINIMO, MAXIMO = 1.0, 7.0
PAUSA_LARGA = 1.5  # una pausa así siempre corta
LETRAS_POR_SEGUNDO = 17  # velocidad de lectura cómoda

FIN_ORACION = re.compile(r"[.!?…。！？][\"'”’»)\]]*$")
FIN_FRASE = re.compile(r"[,;:—،、，][\"'”’»)\]]*$")
# Palabras que quedan mal al final de una línea o de un subtítulo.
NO_AL_FINAL = set(
    "a al ante con de del desde e el en entre es la las lo los mi mis muy no o para pero por que se si sin "
    "su sus tan te tu un una unas unos y ya the an of to in on at and or but for with my your his her its "
    "their our is are was were i you he she we they not if as by from that o os as um uma do da dos das em "
    "no na nos nas com e que não por qué cuál cómo cuándo dónde quién más muy".split()
)


@dataclass
class Palabra:
    inicio: float
    fin: float
    texto: str  # como la da Whisper: con el espacio adelante si corresponde


@dataclass
class Subtitulo:
    inicio: float
    fin: float
    lineas: list[str]


def _unir(palabras: list[Palabra]) -> str:
    return " ".join("".join(p.texto for p in palabras).split())


def partir_en_lineas(texto: str) -> list[str] | None:
    """Una línea si entra; si no, dos parejas y cortadas donde menos molesta. None si no entra."""
    if len(texto) <= ANCHO:
        return [texto]
    if len(texto) > ANCHO * LINEAS + 1:
        return None
    mejor, mejor_costo = None, float("inf")
    for i, letra in enumerate(texto):
        if letra != " ":
            continue
        a, b = texto[:i], texto[i + 1:]
        if len(a) > ANCHO or len(b) > ANCHO:
            continue
        costo = abs(len(a) - len(b)) + (4 if len(a) > len(b) else 0)
        if FIN_ORACION.search(a) or FIN_FRASE.search(a):
            costo -= 14
        elif a.rsplit(" ", 1)[-1].lower() in NO_AL_FINAL:
            costo += 12
        if costo < mejor_costo:
            mejor, mejor_costo = [a, b], costo
    if mejor is None and " " not in texto and len(texto) <= ANCHO * LINEAS:
        return [texto[:ANCHO], texto[ANCHO:]]  # chino, japonés: no hay espacios
    return mejor


def _limpiar(palabras: list[Palabra]) -> list[Palabra]:
    """Ordena los tiempos y parte lo que no entra ni solo en una línea."""
    limpias: list[Palabra] = []
    anterior = 0.0
    for p in palabras:
        if not p.texto.strip():
            continue
        inicio = max(p.inicio, anterior)
        fin = max(p.fin, inicio + 0.01)
        if fin - inicio > MAXIMO:  # Whisper a veces estira una palabra sobre un silencio
            inicio = fin - MINIMO
        texto = p.texto
        if len(texto.strip()) > ANCHO:
            espacio = " " if texto[0].isspace() else ""
            crudo = texto.strip()
            trozos = [crudo[i:i + ANCHO] for i in range(0, len(crudo), ANCHO)]
            paso = (fin - inicio) / len(trozos)
            for n, trozo in enumerate(trozos):
                limpias.append(Palabra(inicio + n * paso, inicio + (n + 1) * paso, (espacio if n == 0 else " ") + trozo))
        else:
            limpias.append(Palabra(inicio, fin, texto))
        anterior = fin
    return limpias


def _costo(grupo: list[Palabra], texto: str, siguiente: Palabra | None) -> float:
    dura = grupo[-1].fin - grupo[0].inicio
    costo = 10.0  # cada subtítulo de más cuesta: evita picar el texto
    if dura < MINIMO:
        disponible = (siguiente.inicio if siguiente else float("inf")) - grupo[0].inicio
        costo += 5 if disponible >= MINIMO else 60
    if len(texto) < 20:
        costo += (20 - len(texto)) * 1.5
    ultima = grupo[-1].texto.strip()
    if FIN_ORACION.search(ultima):
        costo -= 6
    elif FIN_FRASE.search(ultima):
        costo += 5
    elif siguiente:
        costo += 22 if siguiente.inicio - grupo[-1].fin < 0.35 else 10
        if ultima.lower() in NO_AL_FINAL:
            costo += 15
    for a, b in zip(grupo, grupo[1:]):
        if FIN_ORACION.search(a.texto.strip()):
            costo += 7  # mejor no mezclar dos oraciones
        if b.inicio - a.fin > 0.6:
            costo += 12
    return costo


def armar(palabras: list[Palabra]) -> list[Subtitulo]:
    palabras = _limpiar(palabras)
    grupos: list[list[Palabra]] = []
    tramo: list[Palabra] = []
    for p in palabras:
        if tramo and p.inicio - tramo[-1].fin > PAUSA_LARGA:
            grupos += _dividir(tramo)
            tramo = []
        tramo.append(p)
    if tramo:
        grupos += _dividir(tramo)
    return _ajustar_tiempos(grupos)


def _dividir(palabras: list[Palabra]) -> list[list[Palabra]]:
    """Elige los cortes de menor costo total (programación dinámica)."""
    n = len(palabras)
    costo = [0.0] + [float("inf")] * n
    desde = [0] * (n + 1)
    for fin in range(1, n + 1):
        siguiente = palabras[fin] if fin < n else None
        for inicio in range(fin - 1, -1, -1):
            grupo = palabras[inicio:fin]
            texto = _unir(grupo)
            solo = inicio == fin - 1
            if not solo and (
                len(texto) > ANCHO * LINEAS + 1 or grupo[-1].fin - grupo[0].inicio > MAXIMO
            ):
                break
            if partir_en_lineas(texto) is None:
                continue
            total = costo[inicio] + _costo(grupo, texto, siguiente)
            if total < costo[fin]:
                costo[fin], desde[fin] = total, inicio
    grupos, fin = [], n
    while fin:
        grupos.append(palabras[desde[fin]:fin])
        fin = desde[fin]
    return grupos[::-1]


def _ajustar_tiempos(grupos: list[list[Palabra]]) -> list[Subtitulo]:
    """Entre 1 y 7 segundos, sin superponer. Trabaja en milisegundos enteros."""
    salida: list[Subtitulo] = []
    minimo, maximo = int(MINIMO * 1000), int(MAXIMO * 1000)
    previo = 0
    for i, grupo in enumerate(grupos):
        texto = _unir(grupo)
        inicio = max(round(grupo[0].inicio * 1000), previo)
        fin = round(grupo[-1].fin * 1000)
        limite = round(grupos[i + 1][0].inicio * 1000) if i + 1 < len(grupos) else fin + minimo
        # Si se lee apurado y después hay silencio, se queda un poco más en pantalla.
        comodo = inicio + round(len(texto) / LETRAS_POR_SEGUNDO * 1000)
        fin = max(fin, min(comodo, limite), min(inicio + minimo, limite))
        if fin - inicio < minimo:
            inicio = max(previo, fin - minimo)
        if fin - inicio < minimo:
            fin = inicio + minimo  # corre apenas el comienzo del que sigue
        fin = min(fin, inicio + maximo)
        salida.append(Subtitulo(inicio / 1000, fin / 1000, partir_en_lineas(texto) or [texto]))
        previo = fin
    return salida


def _marca(segundos: float, separador: str) -> str:
    ms = round(segundos * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{separador}{ms % 1000:03}"


def a_srt(subtitulos: list[Subtitulo]) -> str:
    return "\n".join(
        f"{n}\n{_marca(s.inicio, ',')} --> {_marca(s.fin, ',')}\n" + "\n".join(s.lineas) + "\n"
        for n, s in enumerate(subtitulos, 1)
    )


def a_vtt(subtitulos: list[Subtitulo]) -> str:
    def seguro(linea: str) -> str:
        return linea.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    return "WEBVTT\n\n" + "\n".join(
        f"{_marca(s.inicio, '.')} --> {_marca(s.fin, '.')}\n" + "\n".join(map(seguro, s.lineas)) + "\n"
        for s in subtitulos
    )


def a_txt(palabras: list[Palabra]) -> str:
    """Texto corrido en párrafos: corta en fin de oración si hubo pausa o ya es largo."""
    parrafos: list[str] = []
    actual: list[Palabra] = []
    largo = 0
    for p in palabras:
        if actual and FIN_ORACION.search(actual[-1].texto.strip()):
            pausa = p.inicio - actual[-1].fin
            if largo > 600 or (largo > 200 and pausa > 1.0) or pausa > 3.0:
                parrafos.append(_unir(actual))
                actual, largo = [], 0
        actual.append(p)
        largo += len(p.texto)
    if actual:
        parrafos.append(_unir(actual))
    return "\n\n".join(filter(None, parrafos)) + "\n"


def validar_srt(texto: str) -> list[str]:
    """Problemas encontrados; lista vacía si está perfecto."""
    problemas, previo = [], 0
    patron = re.compile(r"(\d+):(\d\d):(\d\d),(\d{3}) --> (\d+):(\d\d):(\d\d),(\d{3})")
    for n, bloque in enumerate(filter(None, texto.strip().split("\n\n")), 1):
        lineas = bloque.split("\n")
        if lineas[0] != str(n):
            problemas.append(f"{n}: numeración {lineas[0]!r}")
        if not (m := patron.fullmatch(lineas[1])):
            problemas.append(f"{n}: tiempo mal escrito")
            continue
        h1, m1, s1, x1, h2, m2, s2, x2 = map(int, m.groups())
        inicio = ((h1 * 60 + m1) * 60 + s1) * 1000 + x1
        fin = ((h2 * 60 + m2) * 60 + s2) * 1000 + x2
        if inicio < previo:
            problemas.append(f"{n}: se superpone con el anterior")
        if not MINIMO * 1000 <= fin - inicio <= MAXIMO * 1000:
            problemas.append(f"{n}: dura {fin - inicio} ms")
        cuerpo = lineas[2:]
        if not 1 <= len(cuerpo) <= LINEAS or any(not 1 <= len(x) <= ANCHO for x in cuerpo):
            problemas.append(f"{n}: líneas {[len(x) for x in cuerpo]}")
        previo = fin
    return problemas


def guardar(origen: Path, carpeta: Path | None, formatos: list[str], palabras: list[Palabra]) -> list[Path]:
    """Escribe los formatos pedidos sin pisar nada: si hay uno con ese nombre, agrega un número."""
    carpeta = carpeta or origen.parent
    subtitulos = armar(palabras)
    contenido = {"srt": lambda: a_srt(subtitulos), "vtt": lambda: a_vtt(subtitulos), "txt": lambda: a_txt(palabras)}
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        numero = 1
        while True:
            nombre = origen.stem if numero == 1 else f"{origen.stem} ({numero})"
            rutas = [carpeta / f"{nombre}.{f}" for f in formatos]
            numero += 1
            if any(r.exists() for r in rutas):
                continue
            escritos: list[Path] = []
            try:
                for ruta, formato in zip(rutas, formatos):
                    with ruta.open("x", encoding="utf-8", newline="\n") as archivo:
                        escritos.append(ruta)
                        archivo.write(contenido[formato]())
                return rutas
            except BaseException as error:
                for ruta in escritos:
                    ruta.unlink(missing_ok=True)
                if not isinstance(error, FileExistsError):
                    raise
    except OSError as error:
        raise ErrorClaro(
            f"No se pudo guardar en {carpeta}. Elegí otra carpeta de salida en Opciones."
        ) from error
