"""Pipeline diario: corre a las 02:00 (hora de Argentina) y procesa los datos del día anterior.

Con scheduler.create_cron_data_intervals=False (valor predeterminado de la
instalación Airflow 3), el cron usa CronTriggerTimetable: ds corresponde al día
lógico de la corrida. Las tareas reciben ds - 1, el día de datos anterior.
Si cambia esa configuración, hay que revisar esta correspondencia.
"""
from datetime import datetime, timedelta, timezone

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator
from pipeline_tareas import filtrar_datos, top_product, top_ctr, db_writing

FECHA_A_PROCESAR = '{{ macros.ds_add(ds, -1) }}'

with DAG(
    dag_id='recomendaciones_diarias',
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule='0 5 * * *',  # 05:00 UTC = 02:00 en Argentina
    catchup=False,
    max_active_runs=1,
    default_args={'retries': 2, 'retry_delay': timedelta(minutes=5)},
) as dag:
    filtro = PythonOperator(task_id='FiltrarDatos', python_callable=filtrar_datos, op_args=[FECHA_A_PROCESAR])
    ctr = PythonOperator(task_id='TopCTR', python_callable=top_ctr, op_args=[FECHA_A_PROCESAR])
    producto = PythonOperator(task_id='TopProduct', python_callable=top_product, op_args=[FECHA_A_PROCESAR])
    escritura = PythonOperator(task_id='DBWriting', python_callable=db_writing, op_args=[FECHA_A_PROCESAR])
    filtro >> [ctr, producto] >> escritura
