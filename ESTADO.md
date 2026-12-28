# Estado

**Próximo paso:** ninguno pendiente. Versión publicada: 1.2.0 (estética en blanco y negro).

- [x] 1. PC revisada (i5-9400, 16 GB, D: con 440 GB libres). Inno Setup 7.1.1 instalado.
- [x] 2. Motor por comando, con modelos reales.
- [x] 3. Ventana.
- [x] 4. Instalador probado: instalar, desinstalar y reinstalar conservan modelos y configuración.
- [x] 5. v1.0.0 y v1.0.1 publicadas. La instalada se actualizó sola con el botón, en 38 segundos.
- [x] 6. README e informe.

## Sin probar

- Windows Sandbox (no está activado; activarlo pide reiniciar) y una PC sin permisos de administrador.
- La ThinkPad de verdad. En GitHub, el paquete de Linux transcribió con un procesador simulado sin AVX2.
- Grabar en Linux con un micrófono real: solo con un grabador simulado.
- La actualización con el botón en Linux: solo se probó `instalar.sh`.
- "Actualizar desde un archivo" con clics: solo con pruebas automáticas de la verificación.

## Medido en FedeCentral1

| Modelo | Una hora de audio | Memoria del motor |
|---|---|---|
| base | 5 a 8 min | 0,4 GB |
| small | 15 a 22 min (37 min reales en 10 a 12) | 0,8 GB |
| large-v3-turbo | 30 a 38 min | 2,0 GB |
| medium | 33 min | 1,8 GB |

El audio suma hasta 0,8 GB (3 horas con `base`: pico de 1,2 GB).

## Decisiones

- `BatchedInferencePipeline` no se usa: con `small` ahorraba un tercio del tiempo, pero corría algunos tiempos hasta 1 s.
- La descarga es propia, no `snapshot_download`: la versión 2.8.0 borra lo parcial si se corta.
- El audio va en bloques de 10 minutos cortados en silencios: de una sola vez, 37 minutos pedían 2,7 GB.
- Frase inicial puntuada (`PISTA` en `motor.py`): sin ella el turbo a veces no puntúa y se saltea tramos.
- El turbo no transcribe el aviso de LibriVox del comienzo de sus grabaciones, y puede perder la frase pegada a ese aviso.
