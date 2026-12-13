"""Filtra eventos diarios y calcula recomendaciones por advertiser."""
import argparse
from pathlib import Path
import pandas as pd


def calcular(fecha, directorio=Path('.')):
    activos = pd.read_csv(directorio / 'advertiser_ids', dtype=str)['advertiser_id']
    productos = pd.read_csv(directorio / 'product_views', dtype=str)
    anuncios = pd.read_csv(directorio / 'ads_views', dtype=str)
    productos = productos[productos['date'].eq(fecha) & productos['advertiser_id'].isin(activos)]
    anuncios = anuncios[anuncios['date'].eq(fecha) & anuncios['advertiser_id'].isin(activos)]

    top_product = (productos.groupby(['advertiser_id', 'product_id']).size()
                   .reset_index(name='vistas')
                   .sort_values(['advertiser_id', 'vistas', 'product_id'], ascending=[True, False, True]))
    top_product = top_product.groupby('advertiser_id', sort=False).head(20).copy()
    top_product['posicion'] = top_product.groupby('advertiser_id').cumcount() + 1

    conteos = (anuncios.groupby(['advertiser_id', 'product_id', 'type']).size()
               .unstack(fill_value=0).reindex(columns=['impression', 'click'], fill_value=0)
               .reset_index().rename_axis(None, axis=1))
    # El CTR no está definido cuando no hay impresiones.
    conteos = conteos[conteos['impression'] > 0].copy()
    conteos['ctr'] = conteos['click'] / conteos['impression']
    top_ctr = conteos.sort_values(['advertiser_id', 'ctr', 'product_id'], ascending=[True, False, True])
    top_ctr = top_ctr.groupby('advertiser_id', sort=False).head(20).copy()
    top_ctr['posicion'] = top_ctr.groupby('advertiser_id').cumcount() + 1
    return productos, anuncios, top_product, top_ctr


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Calcula recomendaciones para una fecha AAAA-MM-DD')
    parser.add_argument('fecha')
    parser.add_argument('--salida', type=Path, default=Path('resultados'))
    args = parser.parse_args()
    pd.Timestamp(args.fecha)  # Validar que la fecha sea interpretable.
    productos, anuncios, top_product, top_ctr = calcular(args.fecha)
    args.salida.mkdir(parents=True, exist_ok=True)
    for nombre, tabla in [('productos_filtrados', productos), ('anuncios_filtrados', anuncios),
                          ('top_product', top_product), ('top_ctr', top_ctr)]:
        ruta = args.salida / f'{nombre}_{args.fecha}.csv'
        tabla.to_csv(ruta, index=False)
        print(f'{ruta}: {len(tabla)} filas')
