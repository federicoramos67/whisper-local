# Whisper Local

Pasá audios y videos a texto y subtítulos **en tu propia computadora**. Gratis, sin cuentas y sin subir nada a internet.
Usa Whisper, el modelo de OpenAI, a través de [faster-whisper](https://github.com/SYSTRAN/faster-whisper).

![Ventana principal](docs/ventana-claro.png)

- Arrastrás archivos o carpetas (mp3, wav, m4a, ogg, opus, flac, mp4, mkv, mov, webm, avi y otros).
- O tocás **Grabar**: graba el micrófono y, al detener, lo pasa a texto. Queda en `Documentos\Whisper Local`.
- Salen subtítulos `.srt` y `.vtt`, y texto `.txt`, al lado del original. Nunca pisa un archivo que ya exista.
- Pasa a texto en el mismo idioma o traduce **al inglés**. Whisper no traduce al español.

## Instalar en Windows

1. Bajá `WhisperLocal-Setup-….exe` de la [última versión](https://github.com/federicoramos67/whisper-local/releases/latest).
2. Abrilo. Si aparece una pantalla azul que dice «Windows protegió su PC», tocá **Más información** y después
   **Ejecutar de todas formas**. Aparece porque el instalador no tiene una firma digital paga.
3. No pide permiso de administrador. Queda en el menú Inicio y en el escritorio.

La primera vez conviene tocar **Probar esta compu**: mide la velocidad y elige el mejor modo.

## Instalar en Linux (Debian 13 y parecidos)

Copiá todo este bloque y pegalo una sola vez en la Terminal. Baja la última versión, comprueba que haya llegado bien
y la instala solo para tu usuario:

```bash
(
set -e
carpeta="$(mktemp -d)"
cd "$carpeta"
base="https://github.com/federicoramos67/whisper-local/releases/latest/download"
wget -q "$base/SHA256SUMS.txt"
archivo="$(grep -o 'WhisperLocal-.*-linux-x86_64.tar.gz' SHA256SUMS.txt)"
wget --show-progress -q "$base/$archivo"
sha256sum --check --ignore-missing SHA256SUMS.txt
tar -xzf "$archivo"
bash whisper-local/instalar.sh
)
```

Después buscá «Whisper Local» en el menú de aplicaciones. Esta versión se prueba en Ubuntu, dentro de GitHub, y con un
procesador simulado sin AVX2; **no se probó en una ThinkPad L420 real**.

## En una PC con internet filtrado

1. En una PC donde ya funcione, copiá a un pendrive el instalador y la carpeta de modelos
   (en Opciones dice cuál es; por ejemplo `D:\WhisperLocal\modelos`).
2. En la otra PC, instalá el programa y elegí **Copiar modelo desde una carpeta…**
3. Para actualizarlo: **Opciones → Actualizar desde un archivo…**

![En modo oscuro](docs/ventana-oscuro.png)

## Modos de rendimiento

| Modo | Modelo | Una hora de audio en un i5-9400 |
|---|---|---|
| Liviano | `base` | 5 a 8 minutos |
| Equilibrado | `small` | 15 a 22 minutos |
| Calidad | `large-v3-turbo` | 30 a 38 minutos |

Tiempos medidos con narración en español: el menor con la PC libre, el mayor con el navegador y otros programas abiertos. Para traducir en modo Calidad se usa `medium`, porque `large-v3-turbo` no traduce.

## Desinstalar

En Windows, desde Configuración → Aplicaciones. En Linux, `bash instalar.sh --desinstalar`.
Los modelos, la configuración y tus textos no se borran.

## Créditos

Whisper (OpenAI), faster-whisper y CTranslate2 (SYSTRAN y OpenNMT), Qt/PySide6 (LGPL), PyAV y FFmpeg (con partes GPL, como x264 y x265), Inno Setup.
El audio de prueba es de [LibriVox](https://librivox.org/cuentos-de-hadas-vol-1-by-jacob-wilhelm-grimm/), de dominio público.
