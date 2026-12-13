"""Verifica la API v2 publicada y sus siete días de historial, sin credenciales.

Ejecutar desde cualquier carpeta con Python 3.10 o superior. Solo usa la
biblioteca estándar. No escribe datos ni cambia recursos AWS.
"""
import argparse
from datetime import date, timedelta
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import urlopen


MODELOS = ("TopProduct", "TopCTR")


def consultar(base, ruta):
    try:
        with urlopen(base + ruta, timeout=20) as respuesta:
            return respuesta.status, json.load(respuesta)
    except HTTPError as error:
        return error.code, {}
    except (URLError, TimeoutError, OSError, ValueError):
        # No imprimir cuerpos HTTP, tokens ni detalles de configuración.
        return None, {}


def verificar(base, advertiser, fecha):
    fallos = []

    def comprobar(condicion, mensaje):
        print(("OK: " if condicion else "PENDIENTE: ") + mensaje)
        if not condicion:
            fallos.append(mensaje)

    def get(ruta):
        estado, datos = consultar(base, ruta)
        comprobar(estado == 200, f"{ruta}: HTTP {estado if estado else 'sin respuesta JSON verificable'}")
        return datos if isinstance(datos, dict) else {}

    spec = get("/openapi.json")
    comprobar(spec.get("info", {}).get("version") == "2.0.0", "API publicada: versión 2.0.0")
    health = get("/health")
    comprobar(health.get("estado") == "ok", "Health check correcto (no comprueba RDS)")

    adv = quote(advertiser, safe="")
    for modelo in MODELOS:
        ranking = get(f"/recommendations/{adv}/{modelo}")
        comprobar(ranking.get("fecha_vigencia") == fecha.isoformat()
                  and ranking.get("vigente_hoy") is True,
                  f"{modelo}: recomendaciones vigentes el {fecha}")
        comprobar(ranking.get("fecha_datos") == (fecha - timedelta(days=1)).isoformat(),
                  f"{modelo}: datos del día anterior")
        filas = ranking.get("recomendaciones")
        comprobar(isinstance(filas, list) and 1 <= len(filas) <= 20,
                  f"{modelo}: entre 1 y 20 recomendaciones")

    historial = get(f"/history/{adv}/")
    esperadas = {(fecha - timedelta(days=i)).isoformat() for i in range(7)}
    dias = historial.get("historial")
    dias = dias if isinstance(dias, list) else []
    fechas = {d.get("fecha_vigencia") for d in dias if isinstance(d, dict)}
    comprobar(len(dias) == 7 and fechas == esperadas
              and historial.get("dias_con_datos") == 7,
              "Historial: siete días exactos, incluido el día de la verificación")
    faltantes = sorted(esperadas - fechas)
    if faltantes:
        print("Fechas de vigencia faltantes: " + ", ".join(faltantes))
    for modelo in MODELOS:
        comprobar(len(dias) == 7 and all(
            isinstance(d, dict) and isinstance(d.get(modelo), list)
            and 1 <= len(d[modelo]) <= 20 for d in dias),
            f"Historial: {modelo} tiene recomendaciones en cada día")

    stats = get("/stats/")
    comprobar(isinstance(stats.get("total_recomendaciones"), int)
              and stats["total_recomendaciones"] > 0,
              "Estadísticas: la base devuelve recomendaciones")
    estado, _ = consultar(base, f"/recommendations/{adv}/ModeloInvalido")
    comprobar(estado == 400, "Modelo inválido: HTTP 400")
    estado, _ = consultar(base, "/history/advertiser-inexistente-verificacion/")
    comprobar(estado == 404, "Advertiser inexistente: HTTP 404")

    print(f"\nResultado: {len(fallos)} comprobaciones pendientes.")
    print("Alcance: API y datos del advertiser indicado; el login y las corridas de Airflow se verifican aparte.")
    return 1 if fallos else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", required=True, help="URL pública de ECS, sin credenciales")
    parser.add_argument("--advertiser", default="2WPF1NXECF3G6NUMWDO7")
    parser.add_argument("--fecha", required=True, type=date.fromisoformat,
                        help="Fecha actual en Argentina (AAAA-MM-DD); para la corrección: 2026-12-17")
    args = parser.parse_args()
    url = urlsplit(args.api_url)
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password or url.query or url.fragment:
        parser.error("La URL debe ser http/https y no contener credenciales, parámetros ni fragmentos")
    return verificar(args.api_url.rstrip("/"), args.advertiser, args.fecha)


if __name__ == "__main__":
    sys.exit(main())
