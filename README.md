# 🌬️ Parque Eólico IoT — Procesamiento de Datos

Proyecto de la asignatura **IoT Industrial** — Facultad de Ingeniería, Universidad de Deusto.

---

## 👥 Miembros del equipo


- Jon Ochoa
- Oier Martinez

---

## 📐 Arquitectura

```
10 generadores (Docker --scale) → concentrador FastAPI → InfluxDB → Grafana
```

Cada generador es una instancia del mismo contenedor Docker que se autoidentifica
por su hostname. El concentrador valida los datos y los persiste en InfluxDB (bucket `wind_raw`). Además, el concentrador ejecuta una tarea en segundo plano que calcula datos agregados del parque (eficiencia, potencia total) y los guarda en un bucket paralelo (`wind_agg`).
Grafana visualiza tanto los datos crudos individuales como las métricas agregadas en tiempo real.

---

## 🚀 Instrucciones de uso

### Requisitos

- Docker Desktop instalado
- Docker Compose v2

### Levantar el sistema completo

```bash
# Clonar el repositorio
git clone https://github.com/Jon8a/IoT-Reto3-Procesamiento
cd IoT-Reto3-Procesamiento

# Levantar todo (10 generadores + concentrador + InfluxDB + Grafana)
docker-compose up --scale generator=10

# O en segundo plano
docker-compose up --scale generator=10 -d
```

### Acceder a los servicios

| Servicio       | URL                        | Usuario | Contraseña   |
|----------------|----------------------------|---------|--------------|
| Grafana        | http://localhost:3000      | admin   | secreto123   |
| FastAPI docs   | http://localhost:8000/docs | —       | —            |
| InfluxDB UI    | http://localhost:8086      | admin   | secreto123   |

### Ver logs

```bash
# Logs de todos los servicios
docker-compose logs -f

# Solo los generadores
docker-compose logs -f generator

# Solo el concentrador
docker-compose logs -f concentrator
```

### Parar el sistema

```bash
docker-compose down

# Parar y borrar volúmenes (borra los datos de InfluxDB)
docker-compose down -v
```

---

## 📁 Estructura del proyecto

```
parque-eolico/
├── docker-compose.yml
├── generator/
│   ├── Dockerfile
│   ├── generator.py        # Generador de datos sintéticos
│   └── requirements.txt
├── concentrator/
│   ├── Dockerfile
│   ├── main.py             # API FastAPI: /ingest, /metrics/ y agregación en background
│   ├── models.py           # Modelos Pydantic con validación
│   ├── influx.py           # Cliente InfluxDB
│   └── requirements.txt
└── grafana/
    └── provisioning/       # Datasource y dashboard preconfigurados
```

---

## 🔧 Pasos seguidos

1. Diseño del modelo de datos para turbinas eólicas reales
2. Implementación de los generadores con datos sintéticos y errores tipados
3. Implementación del concentrador con FastAPI y validación Pydantic en dos niveles:
   - Validación de esquema (tipos y campos obligatorios)
   - Validación de negocio (rangos físicos coherentes)
4. Integración con InfluxDB para persistencia de series temporales
5. Configuración de Grafana con dashboard preconfigurado
6. Dockerización completa con docker-compose

---

## ⚠️ Problemas y retos encontrados

- **Sincronización de arranque**: InfluxDB tarda en estar listo, resuelto con `healthcheck` en docker-compose
- **Identificación de instancias**: usar el hostname de Docker para derivar el ID de turbina de forma determinista
- **Estandarización de tags DDBB**: solucionar la interferencia entre los booleanos de Python (`"True"`) y las queries de Grafana (`"true"`) aplicando `.lower()` antes de guardar.
- **Métricas agregadas**: calcular los promedios y el rendimiento global asumiendo las 10 turbinas, ejecutándose en segundo plano para poblar el bucket `wind_agg`.

---

## 💡 Posibles vías de mejora

- **mTLS**: autenticación mutua con certificados entre generadores y concentrador
- **Alertas en Grafana**: notificaciones cuando la eficiencia del parque baje del umbral
- **Mantenimiento predictivo**: modelo de ML sobre vibración y temperatura para predecir fallos
- **Segundo parque**: escalar la arquitectura a múltiples parques con un concentrador central
- **MQTT**: sustituir HTTP por MQTT para comunicación más ligera entre dispositivos IoT

---

## 🔄 Alternativas consideradas

| Decisión                  | Elegido              | Alternativa            | Motivo                              |
|---------------------------|----------------------|------------------------|-------------------------------------|
| Escalado de generadores   | `--scale` + hostname | 10 servicios explícitos | Más limpio y mantenible             |
| Base de datos             | InfluxDB             | PostgreSQL / SQLite    | Optimizada para series temporales   |
| Visualización             | Grafana              | Dashboard nativo Influx | Más potente y estándar en industria |
| Seguridad                 | API Key + red Docker | mTLS                   | Balance entre seguridad y complejidad|
| Datos erróneos            | Errores tipados      | Valores random rotos   | Más realista y analizable           |

---

## 🔐 Seguridad implementada

- **Red interna Docker**: los servicios se comunican en una red privada, solo Grafana y FastAPI están expuestos al exterior
- **API Key**: cada generador se autentica con una API Key en el header `X-API-Key`
- **InfluxDB**: no está expuesto al exterior en producción (comentar el puerto en docker-compose)
