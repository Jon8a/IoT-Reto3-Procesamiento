from pydantic import BaseModel, field_validator
from datetime import datetime
from typing import Optional


class TurbineData(BaseModel):
    """Dato crudo enviado por una turbina."""
    timestamp:      datetime
    generator_id:   int
    wind_speed_ms:  float
    power_kw:       float
    rpm:            float
    gearbox_temp_c: float
    vibration_mm_s: float
    is_faulty:      bool
    error_type:     Optional[str] = None

    # --- Validaciones de negocio ---

    @field_validator("generator_id")
    @classmethod
    def id_en_rango(cls, v):
        if not 1 <= v <= 10:
            raise ValueError("generator_id debe estar entre 1 y 10")
        return v

    @field_validator("wind_speed_ms")
    @classmethod
    def viento_realista(cls, v):
        if not 0 <= v <= 50:
            raise ValueError(f"wind_speed_ms fuera de rango: {v}")
        return v

    @field_validator("power_kw")
    @classmethod
    def potencia_positiva(cls, v):
        if v < 0:
            raise ValueError(f"power_kw no puede ser negativo: {v}")
        return v

    @field_validator("rpm")
    @classmethod
    def rpm_positivas(cls, v):
        if v < 0:
            raise ValueError(f"rpm no puede ser negativo: {v}")
        return v

    @field_validator("gearbox_temp_c")
    @classmethod
    def temperatura_realista(cls, v):
        if not 0 <= v <= 150:
            raise ValueError(f"gearbox_temp_c fuera de rango: {v}")
        return v

    @field_validator("vibration_mm_s")
    @classmethod
    def vibracion_realista(cls, v):
        if v < 0:
            raise ValueError(f"vibration_mm_s no puede ser negativo: {v}")
        return v



