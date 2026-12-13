"""Carga en PostgreSQL resultados CSV generados localmente por fecha."""
import argparse
import csv
import os
from datetime import date
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values


def cargar(fecha, carpeta):
    filas = []
    for modelo, archivo, puntuacion in [
        ('TopProduct', 'top_product', 'vistas'),
        ('TopCTR', 'top_ctr', 'ctr'),
    ]:
        ruta = carpeta / f'{archivo}_{fecha}.csv'
        with ruta.open(encoding='utf-8', newline='') as entrada:
            for fila in csv.DictReader(entrada):
                filas.append((fecha, fila['advertiser_id'], modelo, int(fila['posicion']),
                              fila['product_id'], float(fila[puntuacion])))
    return filas


def main():
    parser = argparse.ArgumentParser(description='Carga recomendaciones de un día en PostgreSQL')
    parser.add_argument('fecha', type=date.fromisoformat)
    parser.add_argument('--carpeta', type=Path, default=Path('resultados'))
    args = parser.parse_args()
    dsn = os.environ.get('DATABASE_URL')
    if not dsn:
        parser.error('Definí la variable de entorno DATABASE_URL para conectar con PostgreSQL')
    filas = cargar(args.fecha, args.carpeta)
    if not filas:
        parser.error('No hay recomendaciones para cargar; se conserva la información existente')
    with psycopg2.connect(dsn) as conexion:
        with conexion.cursor() as cursor:
            cursor.execute((Path(__file__).resolve().parent.parent / 'sql' / 'schema.sql').read_text(encoding='utf-8-sig'))
            # Sustituir el día completo evita conservar posiciones de una ejecución anterior.
            cursor.execute('DELETE FROM recomendaciones WHERE fecha = %s', (args.fecha,))
            execute_values(cursor, '''INSERT INTO recomendaciones
                (fecha, advertiser_id, modelo, posicion, product_id, puntuacion) VALUES %s''', filas)
    print(f'{args.fecha}: {len(filas)} recomendaciones cargadas')


if __name__ == '__main__':
    main()
