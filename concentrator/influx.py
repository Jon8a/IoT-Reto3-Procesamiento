import os
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

# ---------------------------------------------------------------------------
# Configuración desde variables de entorno
# ---------------------------------------------------------------------------
INFLUX_URL   = os.getenv("INFLUX_URL",        "http://influxdb:8086")
INFLUX_TOKEN = os.getenv("INFLUX_TOKEN",       "mi_token_secreto")
INFLUX_ORG   = os.getenv("INFLUX_ORG",         "deusto")
BUCKET_RAW   = os.getenv("INFLUX_BUCKET_RAW",  "wind_raw")

client    = InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG)
write_api = client.write_api(write_options=SYNCHRONOUS)
query_api = client.query_api()

BUCKET_AGG   = os.getenv("INFLUX_BUCKET_AGG",  "wind_agg")

def inicializar_buckets() -> None:
    """Crea los buckets wind_raw y wind_agg si no existen."""
    buckets_api = client.buckets_api()
    orgs_api    = client.organizations_api()

    org = orgs_api.find_organizations(org=INFLUX_ORG)[0]
    buckets_existentes = [b.name for b in buckets_api.find_buckets().buckets]

    if BUCKET_RAW not in buckets_existentes:
        buckets_api.create_bucket(bucket_name=BUCKET_RAW, org_id=org.id)
        print(f"[InfluxDB] ✅ Bucket '{BUCKET_RAW}' creado")
    else:
        print(f"[InfluxDB] ℹ️  Bucket '{BUCKET_RAW}' ya existe")

    if BUCKET_AGG not in buckets_existentes:
        buckets_api.create_bucket(bucket_name=BUCKET_AGG, org_id=org.id)
        print(f"[InfluxDB] ✅ Bucket '{BUCKET_AGG}' creado")
    else:
        print(f"[InfluxDB] ℹ️  Bucket '{BUCKET_AGG}' ya existe")

def guardar_dato_crudo(data: dict) -> None:
    """Escribe un dato de turbina en InfluxDB."""
    point = (
        Point("turbine_reading")
        .tag("generator_id", str(data["generator_id"]))
        .tag("is_faulty",    str(data["is_faulty"]).lower())
        .tag("error_type",   data["error_type"] or "none")
        .field("wind_speed_ms",  data["wind_speed_ms"])
        .field("power_kw",       data["power_kw"])
        .field("rpm",            data["rpm"])
        .field("gearbox_temp_c", data["gearbox_temp_c"])
        .field("vibration_mm_s", data["vibration_mm_s"])
        .time(data["timestamp"])
    )
    write_api.write(bucket=BUCKET_RAW, record=point)


def guardar_agregado(data: dict) -> None:
    """Escribe las métricas agregadas en el bucket wind_agg."""
    point = (
        Point(data["measurement"])
        .field("sum_power_kw", float(data["fields"]["sum_power_kw"]))
        .field("park_efficiency", float(data["fields"]["park_efficiency"]))
        .field("faulty_generators", int(data["fields"]["faulty_generators"]))
        .time(data["timestamp"])
    )
    write_api.write(bucket=BUCKET_AGG, record=point)


def obtener_agregados_minutales(minutos: int = 30) -> list:
    """
    Calcula agregados minutales de los últimos N minutos directamente
    desde wind_raw, agrupando por ventanas de 1 minuto.
    Se descarta el minuto actual incompleto para tener medias exactas.
    Devuelve los datos agrupados por minuto.
    """
    query = f'''
        import "date"
        from(bucket: "{BUCKET_RAW}")
          |> range(start: -{minutos}m, stop: date.truncate(t: now(), unit: 1m))
          |> filter(fn: (r) => r._measurement == "turbine_reading")
          |> filter(fn: (r) => r._field == "power_kw")
          |> filter(fn: (r) => r.is_faulty == "false")
          |> aggregateWindow(every: 1m, fn: mean, createEmpty: false)
          |> yield(name: "media_por_minuto")
    '''
    tables = query_api.query(query)
    
    agrupado = {}
    for table in tables:
        for record in table.records:
            # Manejamos el timestamp como string ISO para que pydantic/fastapi lo serialice bien
            ts = record.get_time().isoformat()
            if ts not in agrupado:
                agrupado[ts] = {}
            
            gen_id = str(int(record.values.get("generator_id")))
            agrupado[ts][gen_id] = round(record.get_value(), 2)

    # Convertimos el diccionario a la lista agrupada y ordenada
    resultados = []
    for ts in sorted(agrupado.keys()):
        resultados.append({
            "timestamp": ts,
            "turbinas": agrupado[ts]
        })
        
    return resultados
