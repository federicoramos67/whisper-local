# Estado

**Próximo paso:** instalar la v1.0.0 publicada, publicar v1.0.1 y comprobar que la instalada se actualiza sola.

- [x] 1. PC revisada (i5-9400, 16 GB, D: con 440 GB libres). Inno Setup 7.1.1 instalado. Windows Sandbox no está activado.
- [x] 2. Motor por comando, con modelos reales.
- [x] 3. Ventana.
- [x] 4. Instalador probado en esta PC (instalación, `--transcribir` y ventana, sin internet).
- [ ] 5. Repositorio y Actions listos; falta v1.0.0 → v1.0.1.
- [ ] 6. Desinstalar y reinstalar, informe.

## Medido en FedeCentral1

| Modelo | Una hora de audio | Memoria del motor |
|---|---|---|
| base | 5 min | 0,4 GB |
| small | 15 min (37 min reales en 10) | 0,8 GB |
| large-v3-turbo | 30 min | 2,0 GB |
| medium | 33 min | 1,8 GB |

El audio suma hasta 0,8 GB (3 horas con `base`: pico de 1,2 GB).

## Decisiones

- `BatchedInferencePipeline` no se usa: con `small` ahorraba un tercio del tiempo, pero corría algunos tiempos hasta 1 s.
- La descarga es propia, no `snapshot_download`: la versión 2.8.0 borra lo parcial si se corta.
- El audio va en bloques de 10 minutos cortados en silencios: de una sola vez, 37 minutos pedían 2,7 GB.
- Frase inicial puntuada (`PISTA` en `motor.py`): sin ella el turbo a veces no puntúa y se saltea tramos.
- El turbo no transcribe el aviso de LibriVox del comienzo de sus grabaciones, y puede perder la frase pegada a ese aviso.
