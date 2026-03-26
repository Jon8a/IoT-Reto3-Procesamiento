import os
import asyncio
from fastapi import FastAPI, HTTPException, Depends, Header, Query
from pydantic import ValidationError
from datetime import datetime, timezone
from typing import Optional

from models import TurbineData
import influx

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
API_KEY               = os.getenv("API_KEY", "secreto123")
MAX_POWER_PER_TURBINE = 2200  # kW, para calcular eficiencia

app = FastAPI(
    title="Concentrador Parque Eólico",
    description="Recibe, valida y agrega datos de las 10 turbinas del parque",
    version="1.0.0",
)
@app.on_event("startup")
async def startup():
    """Al arrancar, nos aseguramos de que el bucket existe en InfluxDB."""
    try:
        influx.inicializar_buckets()
    except Exception as e:
        print(f"[Concentrador] ⚠️  No se pudieron inicializar los buckets: {e}")
    
    # Iniciar la tarea de agregación en background
    asyncio.create_task(loop_agregacion())

async def loop_agregacion():
    """Bucle en background que calcula los agregados cada 5 segundos y los guarda en wind_agg."""
    while True:
        await asyncio.sleep(5)
        if not ultimo_dato:
            continue
        try:
            activas  = [d for d in ultimo_dato.values() if not d.get("is_faulty")]
            fallidas = [d for d in ultimo_dato.values() if d.get("is_faulty")]

            potencia_total = sum(d.get("power_kw", 0) for d in activas)
            # Asumiendo 10 turbinas en total para la eficiencia del parque
            eficiencia = potencia_total / (10 * MAX_POWER_PER_TURBINE)

            punto = {
                "measurement": "park_aggregate",
                "fields": {
                    "sum_power_kw": potencia_total,
                    "park_efficiency": eficiencia,
                    "faulty_generators": len(fallidas)
                },
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            influx.guardar_agregado(punto)
        except Exception as e:
            print(f"[Concentrador] ❌ Error al calcular agregado: {e}")

# Almacén en memoria para el último dato de cada turbina
ultimo_dato: dict[int, dict] = {}


# ---------------------------------------------------------------------------
# Autenticación por API Key
# ---------------------------------------------------------------------------
def verificar_api_key(x_api_key: Optional[str] = Header(None)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=403, detail="API key inválida o no proporcionada")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/")
def raiz():
    return {"mensaje": "Concentrador del parque eólico operativo 🌬️"}


@app.post("/ingest", dependencies=[Depends(verificar_api_key)])
def ingest(raw: dict):
    """
    Recibe un dato de una turbina.
    - Si es válido: lo guarda en InfluxDB y actualiza el estado del parque.
    - Si es inválido: lo guarda igualmente marcado como faulty para análisis posterior.
    """
    # Intentamos validar con Pydantic
    try:
        data = TurbineData(**raw)
        dato_dict = data.model_dump()
        print(f"[Concentrador] ✅ Dato válido de turbina {data.generator_id} "
              f"| {data.power_kw} kW")

    except ValidationError as e:
        # Dato inválido → lo marcamos como faulty y lo guardamos igualmente
        print(f"[Concentrador] ⚠️  Dato inválido recibido: {e.error_count()} errores")
        
        # Aprovechamos el primer error descriptivo que lanza Pydantic
        error_msg = e.errors()[0]["msg"] if e.errors() else "validacion_fallida"
        
        # Si la turbina nos envía un tipo de error explícito (ej: "viento_absurdo") lo priorizamos;
        # si no, guardamos el motivo exacto por el que Pydantic ha rechazado el dato.
        motivo = raw.get("error_type") or error_msg
        
        dato_dict = {**raw, "is_faulty": True, "error_type": motivo}

        # Aseguramos campos mínimos para poder guardarlo
        dato_dict.setdefault("timestamp",      datetime.now(timezone.utc).isoformat())
        dato_dict.setdefault("generator_id",   -1)
        dato_dict.setdefault("wind_speed_ms",  0.0)
        dato_dict.setdefault("power_kw",       0.0)
        dato_dict.setdefault("rpm",            0.0)
        dato_dict.setdefault("gearbox_temp_c", 0.0)
        dato_dict.setdefault("vibration_mm_s", 0.0)

    # Guardamos en InfluxDB (tanto válidos como inválidos)
    try:
        influx.guardar_dato_crudo(dato_dict)
    except Exception as e:
        print(f"[Concentrador] ❌ Error al escribir en InfluxDB: {e}")

    # Actualizamos el estado en memoria
    gen_id = dato_dict.get("generator_id", -1)
    if gen_id != -1:
        ultimo_dato[gen_id] = dato_dict

    return {
        "status":       "aceptado" if not dato_dict.get("is_faulty") else "aceptado_con_errores",
        "generator_id": gen_id,
    }


@app.get("/metrics/park/current", dependencies=[Depends(verificar_api_key)])
def estado_actual():
    """Devuelve el estado actual del parque con el último dato de cada turbina."""
    if not ultimo_dato:
        return {"mensaje": "Todavía no hay datos disponibles"}

    activas  = [d for d in ultimo_dato.values() if not d.get("is_faulty")]
    fallidas = [d for d in ultimo_dato.values() if d.get("is_faulty")]

    potencia_total = sum(d.get("power_kw", 0) for d in activas)
    potencia_media = potencia_total / len(activas) if activas else 0
    eficiencia     = potencia_total / (len(activas) * MAX_POWER_PER_TURBINE) if activas else 0

    return {
        "timestamp":          datetime.now(timezone.utc).isoformat(),
        "turbinas_activas":   len(activas),
        "turbinas_con_error": len(fallidas),
        "potencia_total_kw":  round(potencia_total, 2),
        "potencia_media_kw":  round(potencia_media, 2),
        "eficiencia_parque":  round(eficiencia * 100, 1),  # en %
        "turbinas":           ultimo_dato,
    }


@app.get("/metrics/park/minute", dependencies=[Depends(verificar_api_key)])
def agregados_minutales(minutos: int = Query(30, description="Número de minutos hacia atrás a consultar", ge=1)):
    """Devuelve la media de potencia por turbina agrupada por minuto (por defecto últimos 30 min)."""
    try:
        datos = influx.obtener_agregados_minutales(minutos)
        return {"agregados": datos}
    except Exception as e:
        raise HTTPException(500, detail=f"Error al consultar InfluxDB: {e}")
