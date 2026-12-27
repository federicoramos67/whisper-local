"""Configuración del usuario en un archivo .json."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields

from .sistema import carpeta_config, registro


@dataclass
class Config:
    carpeta_modelos: str = ""  # vacío: todavía no se hizo el primer arranque
    carpeta_salida: str = ""  # vacío: al lado del original
    idioma: str = ""  # vacío: automático
    tarea: str = "transcribe"
    modo: str = "automatico"
    formatos: list[str] = field(default_factory=lambda: ["srt", "txt"])
    recomendado: str = ""  # modo que salió de "Probar esta compu"
    liviano: str = "base"  # tiny si base no llega a tiempo real
    minutos_por_hora: dict[str, float] = field(default_factory=dict)
    ultima_busqueda: str = ""

    @classmethod
    def leer(cls) -> Config:
        ruta = carpeta_config() / "config.json"
        nueva = cls()
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            for campo in fields(cls):
                # Un valor de otro tipo (archivo tocado a mano) se ignora.
                if type(datos.get(campo.name)) is type(getattr(nueva, campo.name)):
                    setattr(nueva, campo.name, datos[campo.name])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError) as error:
            registro.warning("No se pudo leer la configuración: %r", error)
        return nueva

    def guardar(self) -> None:
        ruta = carpeta_config() / "config.json"
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            temporal = ruta.with_suffix(".tmp")
            temporal.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
            temporal.replace(ruta)
        except OSError as error:
            registro.warning("No se pudo guardar la configuración: %r", error)
