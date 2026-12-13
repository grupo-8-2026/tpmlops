# API de recomendaciones

FastAPI + psycopg2. Lee la tabla `recomendaciones` que escribe el DAG de Airflow.

URL verificada el 12/12/2026:
https://gr-aa92267f53d14a098bbfb613b555102c.ecs.us-east-2.on.aws/

Servicio activo: `grupo-8-2026-api-v2`, API 2.0.0, una tarea. La URL anterior
del grupo dejó de resolver y no corresponde al servicio de reemplazo.

## Endpoints

| Ruta | Respuesta |
|---|---|
| `GET /recommendations/{adv}/{modelo}` | Ranking vigente hoy (hora de Buenos Aires) para `TopProduct` o `TopCTR` (sin distinguir mayúsculas). Si el pipeline todavía no generó el de hoy, devuelve el último disponible con `vigente_hoy: false`. 400 si el modelo no existe, 404 si el advertiser es desconocido o no tiene datos. |
| `GET /history/{adv}/` | Los dos modelos para cada día de vigencia de los últimos 7 días (hoy incluido), agrupados por día. 404 si el advertiser es desconocido. |
| `GET /stats/` | Totales, coincidencia entre modelos por advertiser (última vigencia) y variación diaria de los rankings (últimos 7 días). |
| `GET /health` | Comprobación liviana para el balanceador; no consulta la base. |
| `GET /docs` | Documentación interactiva (Swagger). |

`fecha_datos` es el día de los eventos procesados; `fecha_vigencia` es el día siguiente, en el que se sirven las recomendaciones. `puntuacion` es la cantidad de vistas (TopProduct) o el CTR (TopCTR).

Si la base no está configurada o no responde, la API devuelve 503 y registra el error en los logs del contenedor.

## Configuración

Variable principal: `DATABASE_URL`, cadena de conexión de psycopg2, por ejemplo

```
host=<endpoint-rds> port=5432 dbname=adtech user=<usuario> password=<contraseña> sslmode=verify-full sslrootcert=/app/rds-ca-bundle.pem
```

No guardar la contraseña en el repositorio. La imagen Docker ya incluye el certificado CA de RDS en `/app/rds-ca-bundle.pem`.

En el servicio de este grupo, la cadena no incluye la contraseña: PostgreSQL
la recibe por la variable privada `PGPASSWORD`. Hay que conservar **ambas** al
recrear el servicio. También se puede usar una cadena completa, sin publicar
su valor ni guardarlo en el código.

## Ejecutar

Local (desde la raíz del proyecto):

```
pip install -r api/requirements.txt
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Docker:

```
docker build -t grupo-8-api:2 api/
docker run --rm -p 8000:8000 -e DATABASE_URL="..." grupo-8-api:2
```

## Publicar una versión nueva en ECS

1. Construir la imagen con una etiqueta nueva (`grupo-8-api:2`).
2. Etiquetarla con la URI del repositorio ECR `grupo-8-2026-api` y hacer `docker push` (previo `aws ecr get-login-password | docker login ...`).
3. En ECS Express Mode, actualizar el servicio activo del grupo para que use la etiqueta nueva y esperar a que el despliegue quede estable. El reemplazo creado el 12/12 se llama `grupo-8-2026-api-v2`.
4. Probar `/health`, `/stats/` y un `/recommendations/...` sobre la URL pública.

Opcional: cambiar la ruta de health check del servicio de `/docs` a `/health`.

## Recreación del servicio del grupo

El servicio original `grupo-8-2026-api` quedó en `DRAINING`. La cátedra indicó
crear uno nuevo. `crear_servicio.py` conserva los roles, las subredes y las
variables de conexión del original, valida el digest de la imagen v2 y crea
`grupo-8-2026-api-v2` con puerto 8000, health check `/health`, 0,25 vCPU,
512 MiB y una tarea. No imprime los valores de las credenciales.

Desde una EC2 con boto3 y las credenciales del grupo ya configuradas:

```bash
python crear_servicio.py
python crear_servicio.py --apply
```

El primer comando solo muestra el plan. Si el nombre del nuevo servicio ya
existe, ambos comandos muestran su estado y no lo modifican. No se elimina
el servicio anterior. AWS crea el security group del nuevo servicio: permitir
en el security group de RDS el puerto 5432 **desde ese grupo**, conservando la
base privada. Después, comprobar los endpoints con `scripts/verificar_entrega.py`.

La recreación depende de que aún se pueda consultar la configuración original,
de que la imagen siga en ECR y de los permisos AWS del grupo. No es un script
para crear toda la infraestructura desde una cuenta vacía.
