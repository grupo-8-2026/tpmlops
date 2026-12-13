# Airflow en EC2

Airflow 3.2.1 corre en una EC2 `t2.small` (Ubuntu) dentro de `~/airflow-venv`. La base de metadatos es la base `airflow` de RDS, no el SQLite que viene por defecto.

## Instalación

1. Crear el entorno e instalar las dependencias de `requirements.txt`, usando el archivo de constraints de Airflow.
2. Preparar el archivo privado `~/.airflow-entorno`, con permisos 600, usando [`../.env.example`](../.env.example) como referencia. La unidad lo carga con `source`: debe ser sintaxis válida de Bash y usar `export` para que las variables lleguen a Airflow. No subir el archivo privado al repositorio.
3. Cargar ese archivo en la terminal y ejecutar `airflow db migrate`; después, `airflow db check` para verificar la conexión.
4. Copiar `dags/recomendaciones_diarias.py` y `dags/pipeline_tareas.py` a `~/airflow/dags/`.

## Servicios

En lugar de lanzar los procesos con `airflow ... -D`, los tres componentes corren como servicios de systemd usando la [plantilla recuperada de la EC2](airflow-tp@.service). La unidad ejecuta Bash, carga `/home/ubuntu/.airflow-entorno` con `source` y luego ejecuta `/home/ubuntu/airflow-venv/bin/airflow %i` como `ubuntu`. Para instalar la plantilla en la misma ubicación que usamos en EC2:

```bash
sudo cp /home/ubuntu/airflow-tp@.service /etc/systemd/system/airflow-tp@.service
sudo systemctl daemon-reload
```

El comando anterior supone que primero se copió el archivo del repositorio a `/home/ubuntu/airflow-tp@.service`. Después se habilitan los tres servicios:

```
sudo systemctl enable --now airflow-tp@api-server airflow-tp@scheduler airflow-tp@dag-processor
systemctl status 'airflow-tp@*'
journalctl -u airflow-tp@scheduler -f
```

Así arrancan solos al encender la instancia y systemd los reinicia si se caen. La interfaz web queda en el puerto 8080.

## Acceso de los docentes — configurado el 12/12/2026

URL actual: **https://13.184.246.194/**. Usuario: `docentes`, rol `viewer`.
La contraseña se entrega por campus, fuera del repositorio. Se comprobó desde
otra computadora el inicio de sesión en un navegador, el acceso al DAG y el
rechazo del acceso a la configuración administrativa. Los archivos de
[https/](https/) contienen la configuración del proxy y del timer de renovación.

Al iniciar EC2, anotar su IPv4 pública actual y esperar a que RDS esté disponible.
La prueba local del puerto 8080 no demuestra que el sitio sea accesible desde
Internet. Hay que verificar también el security group de **esa EC2**, la URL
externa y el inicio de sesión desde otra computadora.

Primero, dentro de la EC2 y con el entorno cargado, consultar únicamente estas
opciones (no muestran contraseñas):

```bash
source /home/ubuntu/.airflow-entorno
/home/ubuntu/airflow-venv/bin/airflow version
/home/ubuntu/airflow-venv/bin/airflow config get-value core auth_manager
/home/ubuntu/airflow-venv/bin/airflow config get-value core simple_auth_manager_all_admins
/home/ubuntu/airflow-venv/bin/airflow config get-value scheduler create_cron_data_intervals
systemctl is-active airflow-tp@api-server airflow-tp@scheduler airflow-tp@dag-processor
```

Si está activo **SimpleAuthManager**, los usuarios se configuran con
`AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS`. Conservar los usuarios del grupo y
agregar `docentes:viewer`; no reemplazar los usuarios existentes ni habilitar
`simple_auth_manager_all_admins`. El rol `viewer` permite consultar los DAGs.
Las contraseñas se guardan en el archivo privado definido por
`core.simple_auth_manager_passwords_file`. No publicar ese archivo ni copiar
su contenido a notas, logs de diagnóstico o al repositorio.

Validar el login real y que `docentes` pueda ver `recomendaciones_diarias` y sus
corridas. Compartir las credenciales por el campus, separadas del código. Para
el acceso público, usar HTTPS para proteger el inicio de sesión; HTTP en 8080
no cifra las credenciales. El Simple auth manager está pensado para desarrollo
y pruebas, según la [documentación de Airflow 3.2.1](https://airflow.apache.org/docs/apache-airflow/3.2.1/core-concepts/auth-manager/simple/index.html).

Revisar nuevamente la URL si se detiene y vuelve a iniciar EC2: su IP pública
puede cambiar. Repetir la prueba externa si cambia la IP o la configuración.

## Reprocesar días (backfill)

El DAG tiene `catchup=False`: no recupera automáticamente todas las fechas
perdidas durante el apagado. En la configuración utilizada, la corrida del día N
procesa los datos del día N-1. Esto supone que
`scheduler.create_cron_data_intervals=False`, el valor predeterminado de esta
versión; comprobarlo antes de reprocesar. La semántica de `ds` depende del
timetable, no solamente de la versión mayor de Airflow.

Antes de copiar un comando de backfill, consultar la ayuda **de la instalación**:

```
/home/ubuntu/airflow-venv/bin/airflow backfill create --help
```

En la instalación verificada el 12/12, la ayuda confirma `--from-date`,
`--to-date`, `--reprocess-behavior`, `--max-active-runs` y `--dry-run`. Por
ejemplo, **el 17/12** se puede previsualizar la recuperación de las siete
vigencias necesarias, sin ejecutar fechas futuras:

```bash
airflow backfill create --dag-id recomendaciones_diarias --from-date 2026-12-11T05:00:00+00:00 --to-date 2026-12-17T05:00:00+00:00 --reprocess-behavior failed --max-active-runs 1 --dry-run
```

Revisar las fechas y los estados antes de ejecutar el mismo comando sin
`--dry-run`. No hace falta crear backfills para fechas que ya terminaron bien
y tienen los datos completos.

Las opciones de fechas y reprocesamiento varían entre versiones. También se
puede crear el backfill desde la interfaz del DAG, en **Trigger → Backfill**.
Para recuperar datos del 10 al 15/12, elegir fechas lógicas del
**11/12/2026 05:00 UTC al 16/12/2026 05:00 UTC**, con máximo **1** corrida activa
en el backfill. Elegir corridas faltantes y fallidas, y comprobar las fechas
propuestas antes de confirmar. Si ya hay una corrida exitosa con datos
incompletos, revisarla antes de reprocesarla.

No ejecutar fechas futuras: si se trabaja el 12/12, recuperar solo hasta la
corrida del 12/12. Dejar el scheduler funcionando para las siguientes fechas o
recuperarlas después. El 17/12, verificar que la corrida de las 05:00 UTC haya
procesado el 16/12. Si faltó, incluirla en la recuperación de ese día.

El historial esperado el 17/12 tiene vigencias **11 a 17/12** y datos **10 a
16/12**, con los dos modelos en cada fecha. Confirmar las cuatro tareas en
`success`, la salida en PostgreSQL y la respuesta de la API. DBWriting reemplaza
la fecha completa en una transacción; repetir una fecha no agrega duplicados.
