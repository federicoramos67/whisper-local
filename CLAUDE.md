# Whisper Local

Programa de escritorio (Python 3.12, PySide6, faster-whisper) para Windows y Linux. Lo usa Fede.
Leé `ESTADO.md` para saber en qué quedó todo. Hablale en español rioplatense, simple, y decidí vos lo técnico.

## "Cambiá tal cosa y publicá una versión nueva"

1. Hacé el cambio y probalo: `uv sync --locked` y `uv run pytest -q tests`. Las pruebas de la ventana usan el
   modelo `base` de `D:\WhisperLocal\modelos`; si no está, se saltean (no lo des por probado).
2. Subí `VERSION` en `whisperlocal/__init__.py` (único lugar): arreglo → 1.0.X, función nueva → 1.X.0.
3. Agregá la sección `## X.Y.Z` arriba en `CAMBIOS.md`. Es lo que ve Fede en el aviso: frases simples.
4. `git status` y `git diff --cached`: que no se suban audios, textos, modelos, rutas personales ni claves.
5. Commit, y después `git tag vX.Y.Z && git push origin main vX.Y.Z`. GitHub Actions prueba, construye
   Windows y Linux y publica. Seguilo con `gh run watch`.
6. Comprobá `gh release view vX.Y.Z`: tienen que estar el `.exe`, el `.tar.gz` y `SHA256SUMS.txt`.
   Los programas instalados avisan solos (miran una vez por día).

No reutilices una etiqueta ya publicada: si algo salió mal, sacá una versión más. No cambies los nombres de los
archivos de la release ni el `AppId` de `WhisperLocal.iss`: las versiones instaladas dejarían de actualizarse.

Para construir el instalador en esta PC: `uv run python herramientas/construir.py`.

## Mapa

- `motor.py`: transcripción, en un proceso aparte. Cancelar = matar el proceso. `trabajador.py`: el puente con la ventana.
- `subtitulos.py`: cortes con tiempos por palabra; `validar_srt` es el control que usan las pruebas.
- `grabadora.py`: micrófono. Windows con `sounddevice`; Linux con el grabador del sistema (`pw-record` y parecidos).
- `modelos.py` y `recursos/modelos.json`: catálogo con tamaño y SHA256 reales, descarga que se retoma, copia de pendrive.
- `actualizador.py`, `ventana.py`, `dialogos.py`, `estilo.py`, `config.py`, `sistema.py`.
- `comando.py`: `WhisperLocal.exe --transcribir archivo --modelo base --informe x.json`, útil para probar lo instalado.
- `WHISPERLOCAL_PERFIL=carpeta` usa otra configuración, para probar sin tocar la de Fede.

## Trampas

- Versiones fijas en `pyproject.toml`. `av` 19 rompe `faster-whisper` 1.2.1.
- `huggingface_hub` 2.8.0 borra las descargas cortadas: por eso la descarga es propia.
- `large-v3-turbo` no traduce: en Calidad se usa `medium`. Whisper solo traduce al inglés.
