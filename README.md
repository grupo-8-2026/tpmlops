# Recomendaciones AdTech — TP final MLOps 2026 (Grupo 8)

Sistema que calcula todas las noches recomendaciones de productos por advertiser y las sirve mediante una API HTTP:

- **Pipeline:** Airflow en EC2. Lee los datos crudos de S3, escribe ahí los resultados intermedios y vuelca los rankings finales en PostgreSQL (RDS).
- **Modelos:** TopProduct (productos más vistos) y TopCTR (mejor click-through rate), hasta 20 productos por advertiser.
- **API:** FastAPI dockerizada en ECS Express Mode. Lee de PostgreSQL con psycopg2.

- **Repositorio:** https://github.com/grupo-8-2026/tpmlops
- **API:** https://gr-aa92267f53d14a098bbfb613b555102c.ecs.us-east-2.on.aws/ (Swagger en `/docs`)
- **Airflow:** la URL se confirma el 17/12 al levantar la EC2 (su IP pública cambia al reiniciarla). Credenciales por campus.

## Estado de entrega — 13/12/2026

El 12/12 se verificó el sistema completo: la API v2 en el servicio ECS
`grupo-8-2026-api-v2`, Airflow por HTTPS con el usuario `docentes` de solo
lectura y siete días de historial para los 20 advertisers. La URL del servicio
ECS original dejó de resolver y no debe usarse.

Para minimizar costos, desde el 13/12 la EC2 y la RDS están detenidas. Se
levantan el **17/12** en el horario coordinado con el corrector, siguiendo la
sección [Levantar los servicios el 17 de diciembre](#levantar-los-servicios-el-17-de-diciembre).
Ese día se informa la URL de Airflow, porque la IP pública de la EC2 cambia al
reiniciarla.

## Estructura

```
dags/                  DAG de Airflow y las cuatro tareas del pipeline
  recomendaciones_diarias.py   FiltrarDatos >> [TopCTR, TopProduct] >> DBWriting, 02:00 ART
  pipeline_tareas.py           lógica de cada tarea (S3 + psycopg2)
api/                   API FastAPI + Dockerfile (ver api/README.md)
airflow/               dependencias e instalación de Airflow en EC2 (ver airflow/README.md)
  https/               proxy Nginx y renovación automática del certificado
sql/                   esquema de la tabla recomendaciones y migración
local/                 prototipo local de los modelos y carga manual a PostgreSQL
scripts/               comprobación de la API publicada y sus siete días de historial
GenerateTPData.ipynb   generador de datos de la cátedra (semilla fija)
.env.example           variables de entorno necesarias (sin valores reales)
```

## Reproducir

1. **Datos.** Ejecutar `GenerateTPData.ipynb`, que crea `advertiser_ids`, `product_views` y `ads_views`, y subirlos a `s3://<bucket>/datos-crudos/`.
2. **Base.** En la base `adtech` de RDS ejecutar `sql/schema.sql`.
3. **Configuración.** Copiar `.env.example` y completar la conexión a RDS, el bucket y las credenciales de AWS.
4. **Pipeline.** Seguir [airflow/README.md](airflow/README.md): instalar Airflow, copiar `dags/` y levantar los servicios.
5. **API.** Seguir [api/README.md](api/README.md): construir la imagen, publicarla en ECR y desplegarla en ECS Express Mode.

Para probar los modelos sin AWS, desde la raíz del proyecto y con los datos generados:

```
python local/recomendaciones.py 2026-12-08      # escribe resultados/*.csv
```

## Endpoints

```
GET /recommendations/{advertiser_id}/{TopProduct|TopCTR}
GET /history/{advertiser_id}/
GET /stats/
GET /health
GET /docs
```

## Seguridad

El repositorio no contiene credenciales. La contraseña de RDS y las claves de AWS se configuran como variables de entorno: en un archivo protegido de la EC2 y en la configuración del servicio de ECS.

## Levantar los servicios el 17 de diciembre

1. Iniciar la RDS y, cuando esté *Available*, la EC2.
2. Con la nueva IP pública, emitir el certificado y actualizar Nginx según
   [airflow/https/README.md](airflow/https/README.md). Probar el login de `docentes`.
3. Backfill de `recomendaciones_diarias` del **13/12/2026 05:00 UTC al
   17/12/2026 05:00 UTC**, con una corrida activa como máximo
   (ver [airflow/README.md](airflow/README.md)).
4. Verificar la API, con Python y desde la raíz del repositorio:

```bash
python scripts/verificar_entrega.py --api-url https://gr-aa92267f53d14a098bbfb613b555102c.ecs.us-east-2.on.aws --fecha 2026-12-17
```

El comando consulta la API sin modificarla y termina con código 1 si hay
comprobaciones pendientes. Revisa un advertiser de ejemplo; se puede repetir
con `--advertiser` para otros. Incluye las respuestas 400/404 esperadas para
entradas inválidas. El historial debe contener vigencias **11 a 17/12**
(datos del 10 al 16/12) con ambos modelos, y cada corrida debe tener sus
cuatro tareas en `success`.

5. Enviar al corrector la URL de Airflow y, al terminar la corrección,
   detener la EC2 y la RDS.
