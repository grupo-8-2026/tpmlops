"""API HTTP para consultar las recomendaciones precalculadas en PostgreSQL (RDS).

Las recomendaciones las escribe el DAG de Airflow. Cada fila tiene la fecha de los
eventos procesados (`fecha`) y la fecha en que la recomendación está vigente
(`fecha_vigencia` = fecha + 1, columna calculada por PostgreSQL).
"""
import logging
import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg2
from fastapi import FastAPI, HTTPException
from psycopg2.extras import RealDictCursor

app = FastAPI(title='Recomendaciones AdTech', version='2.0.0')
log = logging.getLogger('uvicorn.error')

MODELOS = {'topproduct': 'TopProduct', 'topctr': 'TopCTR'}
METRICA = {'TopProduct': 'vistas', 'TopCTR': 'ctr'}
DIAS_HISTORIAL = 7


def hoy():
    return datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()


@contextmanager
def base_de_datos():
    """Abre una conexión de solo lectura, entrega un cursor y la cierra siempre."""
    dsn = os.environ.get('DATABASE_URL')
    if not dsn:
        raise HTTPException(status_code=503, detail='Conexión a la base de datos no configurada')
    try:
        conexion = psycopg2.connect(dsn, connect_timeout=5)
        conexion.set_session(readonly=True, autocommit=True)
    except psycopg2.Error:
        log.exception('No se pudo conectar a PostgreSQL')
        raise HTTPException(status_code=503, detail='No se pudo conectar a la base de datos')
    try:
        with conexion.cursor(cursor_factory=RealDictCursor) as cursor:
            yield cursor
    except psycopg2.Error:
        log.exception('Error al consultar PostgreSQL')
        raise HTTPException(status_code=503, detail='No se pudo consultar la base de datos')
    finally:
        conexion.close()


def advertiser_existe(cursor, advertiser_id):
    cursor.execute('SELECT EXISTS (SELECT 1 FROM recomendaciones WHERE advertiser_id = %s) AS existe',
                   (advertiser_id,))
    return cursor.fetchone()['existe']


def no_encontrado(cursor, advertiser_id, detalle):
    if not advertiser_existe(cursor, advertiser_id):
        detalle = f'Advertiser desconocido: {advertiser_id}'
    raise HTTPException(status_code=404, detail=detalle)


@app.get('/')
def inicio():
    return {'servicio': 'Recomendaciones AdTech', 'modelos': list(METRICA),
            'endpoints': ['/recommendations/{advertiser_id}/{modelo}', '/history/{advertiser_id}/',
                          '/stats/', '/health', '/docs']}


@app.get('/health')
def salud():
    """Comprobación liviana para el balanceador: no consulta la base."""
    return {'estado': 'ok'}


@app.get('/recommendations/{advertiser_id}/{modelo}')
def recomendaciones(advertiser_id: str, modelo: str):
    """Recomendaciones del día para un advertiser y un modelo.

    Si el pipeline todavía no generó las de hoy, devuelve las más recientes
    disponibles e informa `vigente_hoy: false`.
    """
    nombre = MODELOS.get(modelo.lower())
    if nombre is None:
        raise HTTPException(status_code=400, detail='Modelo inválido. Valores posibles: TopProduct, TopCTR')
    fecha = hoy()
    with base_de_datos() as cursor:
        cursor.execute('''
            SELECT fecha_vigencia, fecha AS fecha_datos, posicion, product_id, puntuacion
            FROM recomendaciones
            WHERE advertiser_id = %(adv)s AND modelo = %(modelo)s
              AND fecha_vigencia = (SELECT MAX(fecha_vigencia) FROM recomendaciones
                                    WHERE advertiser_id = %(adv)s AND modelo = %(modelo)s
                                      AND fecha_vigencia <= %(hoy)s)
            ORDER BY posicion''', {'adv': advertiser_id, 'modelo': nombre, 'hoy': fecha})
        filas = cursor.fetchall()
        if not filas:
            no_encontrado(cursor, advertiser_id, 'No hay recomendaciones para este advertiser y modelo')
    return {
        'advertiser_id': advertiser_id,
        'modelo': nombre,
        'metrica': METRICA[nombre],
        'fecha_vigencia': filas[0]['fecha_vigencia'],
        'fecha_datos': filas[0]['fecha_datos'],
        'vigente_hoy': filas[0]['fecha_vigencia'] == fecha,
        'recomendaciones': [{'posicion': f['posicion'], 'product_id': f['product_id'],
                             'puntuacion': f['puntuacion']} for f in filas],
    }


@app.get('/history/{advertiser_id}/')
def historial(advertiser_id: str):
    """Recomendaciones de ambos modelos vigentes en los últimos 7 días (hoy incluido)."""
    hasta = hoy()
    desde = hasta - timedelta(days=DIAS_HISTORIAL - 1)
    with base_de_datos() as cursor:
        cursor.execute('''
            SELECT fecha_vigencia, fecha AS fecha_datos, modelo, posicion, product_id, puntuacion
            FROM recomendaciones
            WHERE advertiser_id = %s AND fecha_vigencia BETWEEN %s AND %s
            ORDER BY fecha_vigencia DESC, modelo, posicion''', (advertiser_id, desde, hasta))
        filas = cursor.fetchall()
        if not filas and not advertiser_existe(cursor, advertiser_id):
            raise HTTPException(status_code=404, detail=f'Advertiser desconocido: {advertiser_id}')
    dias = {}
    for f in filas:
        dia = dias.setdefault(f['fecha_vigencia'], {'fecha_vigencia': f['fecha_vigencia'],
                                                    'fecha_datos': f['fecha_datos'],
                                                    'TopProduct': [], 'TopCTR': []})
        dia[f['modelo']].append({'posicion': f['posicion'], 'product_id': f['product_id'],
                                 'puntuacion': f['puntuacion']})
    return {'advertiser_id': advertiser_id, 'desde': desde, 'hasta': hasta,
            'dias_con_datos': len(dias), 'historial': list(dias.values())}


@app.get('/stats/')
def estadisticas():
    """Resumen general, coincidencia entre modelos y variación diaria de los rankings."""
    fecha = hoy()
    desde = fecha - timedelta(days=DIAS_HISTORIAL - 1)
    with base_de_datos() as cursor:
        cursor.execute('''
            SELECT COUNT(*) AS total_recomendaciones,
                   COUNT(DISTINCT advertiser_id) AS advertisers,
                   COUNT(DISTINCT fecha_vigencia) AS dias_procesados,
                   MIN(fecha_vigencia) AS primera_vigencia,
                   MAX(fecha_vigencia) AS ultima_vigencia
            FROM recomendaciones''')
        general = cursor.fetchone()

        cursor.execute('SELECT MAX(fecha_vigencia) AS f FROM recomendaciones WHERE fecha_vigencia <= %s', (fecha,))
        vigencia = cursor.fetchone()['f']

        # Cuántos productos recomiendan ambos modelos a la vez, por advertiser.
        cursor.execute('''
            SELECT advertiser_id,
                   COUNT(*) FILTER (WHERE modelos = 2) AS productos_en_ambos,
                   COUNT(*) FILTER (WHERE modelos = 2)::float / COUNT(*) AS jaccard
            FROM (SELECT advertiser_id, product_id, COUNT(DISTINCT modelo) AS modelos
                  FROM recomendaciones WHERE fecha_vigencia = %s
                  GROUP BY advertiser_id, product_id) AS p
            GROUP BY advertiser_id
            ORDER BY productos_en_ambos DESC, advertiser_id''', (vigencia,))
        coincidencia = cursor.fetchall()

        # Proporción de productos del ranking que no estaban el día anterior,
        # promediada por advertiser y modelo en la ventana de 7 días.
        cursor.execute('''
            WITH r AS (
                SELECT fecha_vigencia, advertiser_id, modelo, product_id FROM recomendaciones
                WHERE fecha_vigencia BETWEEN %s::date - 1 AND %s),
            dias AS (
                SELECT hoy.fecha_vigencia, hoy.advertiser_id, hoy.modelo,
                       COUNT(*) FILTER (WHERE ayer.product_id IS NULL)::float / COUNT(*) AS proporcion_nuevos
                FROM r AS hoy
                LEFT JOIN r AS ayer ON ayer.advertiser_id = hoy.advertiser_id AND ayer.modelo = hoy.modelo
                                   AND ayer.product_id = hoy.product_id
                                   AND ayer.fecha_vigencia = hoy.fecha_vigencia - 1
                WHERE hoy.fecha_vigencia >= %s
                  AND EXISTS (SELECT 1 FROM r AS p WHERE p.advertiser_id = hoy.advertiser_id
                              AND p.modelo = hoy.modelo AND p.fecha_vigencia = hoy.fecha_vigencia - 1)
                GROUP BY hoy.fecha_vigencia, hoy.advertiser_id, hoy.modelo)
            SELECT modelo, advertiser_id, AVG(proporcion_nuevos) AS variacion_media, COUNT(*) AS comparaciones
            FROM dias GROUP BY modelo, advertiser_id
            ORDER BY modelo, variacion_media DESC, advertiser_id''', (desde, fecha, desde))
        variacion = cursor.fetchall()

    por_modelo = {}
    for f in variacion:
        por_modelo.setdefault(f['modelo'], []).append(
            {'advertiser_id': f['advertiser_id'], 'variacion_media': round(f['variacion_media'], 3),
             'comparaciones': f['comparaciones']})
    return {
        **general,
        'coincidencia_entre_modelos': {
            'fecha_vigencia': vigencia,
            'descripcion': 'Productos recomendados por TopProduct y TopCTR a la vez. '
                           'jaccard = en ambos / productos distintos entre los dos rankings.',
            'promedio_productos_en_ambos': round(sum(f['productos_en_ambos'] for f in coincidencia)
                                                 / len(coincidencia), 2) if coincidencia else None,
            'por_advertiser': [{**f, 'jaccard': round(f['jaccard'], 3)} for f in coincidencia],
        },
        'variacion_diaria': {
            'desde': desde, 'hasta': fecha,
            'descripcion': 'Proporción media de productos del ranking que no estaban el día anterior '
                           '(0 = ranking estable, 1 = ranking totalmente nuevo).',
            'advertisers_que_mas_varian': {m: filas[:5] for m, filas in por_modelo.items()},
            'promedio_por_modelo': {m: round(sum(f['variacion_media'] for f in filas) / len(filas), 3)
                                    for m, filas in por_modelo.items()},
        },
    }
