import os
import socket
import random
import time
import requests
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Identidad de la turbina derivada del hostname del contenedor Docker
# Docker asigna hostnames tipo "parque-eolico-generator-3"
# ---------------------------------------------------------------------------
hostname = socket.gethostname()
try:
    generator_id = int(hostname.split("-")[-1])
except ValueError:
    # Fallback por si el hostname tiene un formato inesperado
    generator_id = abs(hash(hostname)) % 10 + 1

# ---------------------------------------------------------------------------
# Parámetros únicos por turbina usando la seed
# Cada turbina tiene características físicas diferentes pero reproducibles
# ---------------------------------------------------------------------------
seed = generator_id
rng = random.Random(seed)

base_power_kw     = 1800 + seed * 35        # entre 1835 kW y 2150 kW
wind_offset       = rng.uniform(-1.5, 1.5)  # desplazamiento de viento base
error_probability = 0.08 + seed * 0.002     # entre 8% y 10% según turbina

# ---------------------------------------------------------------------------
# Configuración desde variables de entorno
# ---------------------------------------------------------------------------
CONCENTRATOR_URL = os.getenv("CONCENTRATOR_URL", "http://concentrator:8000")
API_KEY          = os.getenv("API_KEY", "secreto123")
INTERVAL_S       = int(os.getenv("INTERVAL_S", "5"))

# ---------------------------------------------------------------------------
# Tipos de error realistas que puede mandar la turbina
# Cada lambda toma el dato correcto y devuelve una versión rota
# ---------------------------------------------------------------------------
ERROR_TYPES = [
    # Sensor de potencia roto
    lambda d: {**d, "power_kw": -50.0,
               "error_type": "potencia_negativa"},

    # Anemómetro roto → velocidad de viento imposible
    lambda d: {**d, "wind_speed_ms": 150.0,
               "error_type": "viento_absurdo"},

    # Inconsistencia física → mucha potencia con rpm casi cero
    lambda d: {**d, "rpm": 0.1, "power_kw": 2000.0,
               "error_type": "inconsistencia_fisica"},

    # Sensor de temperatura del engranaje disparado
    lambda d: {**d, "gearbox_temp_c": 250.0,
               "error_type": "temperatura_critica"},
]


def generate_data() -> dict:
    """Genera un dato sintético para esta turbina, con posibilidad de error."""

    # Velocidad de viento con variación gaussiana propia de cada turbina
    wind_speed = max(0.0, rng.gauss(9.5 + wind_offset, 1.5))

    # Potencia según la curva cúbica del viento (simplificada)
    power = base_power_kw * (wind_speed / 12.0) ** 3
    power = max(0.0, min(power, base_power_kw))  # clamp entre 0 y máximo

    data = {
        "timestamp":      datetime.now(timezone.utc).isoformat(),
        "generator_id":   generator_id,
        "wind_speed_ms":  round(wind_speed, 2),
        "power_kw":       round(power, 2),
        "rpm":            round(rng.gauss(15 + seed * 0.3, 0.5), 2),
        "gearbox_temp_c": round(rng.gauss(60 + seed * 0.5, 3.0), 2),
        "vibration_mm_s": round(rng.gauss(2.5 + seed * 0.05, 0.3), 2),
        "is_faulty":      False,
        "error_type":     None,
    }

    # Introducimos un error con probabilidad N
    if rng.random() < error_probability:
        error_fn = rng.choice(ERROR_TYPES)
        data = error_fn(data)
        data["is_faulty"] = True

    return data


def send_data(data: dict) -> None:
    """Envía el dato al concentrador con autenticación por API key."""
    try:
        response = requests.post(
            f"{CONCENTRATOR_URL}/ingest",
            json=data,
            headers={"X-API-Key": API_KEY},
            timeout=5,
        )

        if data["is_faulty"]:
            print(f"[Turbina {generator_id}] ⚠️  Dato erróneo enviado "
                  f"({data['error_type']}) → HTTP {response.status_code}")
        else:
            print(f"[Turbina {generator_id}] ✅ Dato OK "
                  f"| {data['power_kw']} kW "
                  f"| {data['wind_speed_ms']} m/s "
                  f"→ HTTP {response.status_code}")

    except requests.exceptions.ConnectionError:
        print(f"[Turbina {generator_id}] ❌ Concentrador no disponible, "
              f"reintentando en {INTERVAL_S}s...")
    except requests.exceptions.Timeout:
        print(f"[Turbina {generator_id}] ⏱️  Timeout al conectar con el concentrador")


# ---------------------------------------------------------------------------
# Bucle principal
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print(f"[Turbina {generator_id}] 🚀 Arrancando")
    print(f"  → Potencia base:      {base_power_kw} kW")
    print(f"  → Offset de viento:   {wind_offset:.2f} m/s")
    print(f"  → Prob. error:        {error_probability:.1%}")
    print(f"  → Intervalo de envío: {INTERVAL_S}s")
    print(f"  → Concentrador:       {CONCENTRATOR_URL}")
    print()

    # Pequeña espera aleatoria para que no arranquen todos a la vez
    startup_delay = rng.uniform(0, 3)
    time.sleep(startup_delay)

    while True:
        data = generate_data()
        send_data(data)
        time.sleep(INTERVAL_S)
