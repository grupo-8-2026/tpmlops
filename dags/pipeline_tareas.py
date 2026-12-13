"""Tareas del pipeline: S3 para archivos y PostgreSQL para resultados."""
import io
import os

import pandas as pd

BUCKET = os.environ.get('TP_S3_BUCKET', 'grupo-8-2026-tp-mlops')


def _leer(clave):
    import boto3
    objeto = boto3.client('s3', region_name='us-east-2').get_object(Bucket=BUCKET, Key=clave)
    return pd.read_csv(objeto['Body'], dtype=str)


def _guardar(clave, tabla):
    import boto3
    datos = tabla.to_csv(index=False).encode('utf-8')
    boto3.client('s3', region_name='us-east-2').put_object(Bucket=BUCKET, Key=clave, Body=datos)


def _clave(fecha, nombre):
    return f'intermedios/{fecha}/{nombre}.csv'


def filtrar_datos(fecha):
    activos = _leer('datos-crudos/advertiser_ids')['advertiser_id']
    for entrada, salida in [('product_views', 'productos_filtrados'), ('ads_views', 'anuncios_filtrados')]:
        tabla = _leer(f'datos-crudos/{entrada}')
        filtrada = tabla[tabla['date'].eq(fecha) & tabla['advertiser_id'].isin(activos)]
        _guardar(_clave(fecha, salida), filtrada)


def top_product(fecha):
    tabla = _leer(_clave(fecha, 'productos_filtrados'))
    ranking = (tabla.groupby(['advertiser_id', 'product_id']).size().reset_index(name='vistas')
               .sort_values(['advertiser_id', 'vistas', 'product_id'], ascending=[True, False, True]))
    ranking = ranking.groupby('advertiser_id', sort=False).head(20).copy()
    ranking['posicion'] = ranking.groupby('advertiser_id').cumcount() + 1
    _guardar(_clave(fecha, 'top_product'), ranking)


def top_ctr(fecha):
    tabla = _leer(_clave(fecha, 'anuncios_filtrados'))
    conteos = (tabla.groupby(['advertiser_id', 'product_id', 'type']).size().unstack(fill_value=0)
               .reindex(columns=['impression', 'click'], fill_value=0).reset_index().rename_axis(None, axis=1))
    conteos = conteos[conteos['impression'] > 0].copy()
    conteos['ctr'] = conteos['click'] / conteos['impression']
    ranking = conteos.sort_values(['advertiser_id', 'ctr', 'product_id'], ascending=[True, False, True])
    ranking = ranking.groupby('advertiser_id', sort=False).head(20).copy()
    ranking['posicion'] = ranking.groupby('advertiser_id').cumcount() + 1
    _guardar(_clave(fecha, 'top_ctr'), ranking)


def db_writing(fecha):
    import psycopg2
    from psycopg2.extras import execute_values
    filas = []
    for modelo, nombre, puntuacion in [('TopProduct', 'top_product', 'vistas'), ('TopCTR', 'top_ctr', 'ctr')]:
        tabla = _leer(_clave(fecha, nombre))
        for fila in tabla.to_dict('records'):
            filas.append((fecha, fila['advertiser_id'], modelo, int(fila['posicion']), fila['product_id'], float(fila[puntuacion])))
    if not filas:
        raise ValueError('No hay recomendaciones; se conserva la información existente')
    with psycopg2.connect(os.environ['DATABASE_URL']) as conexion:
        with conexion.cursor() as cursor:
            cursor.execute('DELETE FROM recomendaciones WHERE fecha = %s', (fecha,))
            execute_values(cursor, 'INSERT INTO recomendaciones (fecha, advertiser_id, modelo, posicion, product_id, puntuacion) VALUES %s', filas)
