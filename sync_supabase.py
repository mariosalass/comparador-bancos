#!/usr/bin/env python3
"""
sync_supabase.py — Sincroniza datos de SUGEF directamente a Supabase.
No requiere SQLite local. Usado por GitHub Actions.

Requiere: DATABASE_URL en variables de entorno.
"""
import hashlib
import json
import os
import sys
import time
import warnings
from calendar import monthrange
from datetime import date

import requests

warnings.filterwarnings("ignore", message="Unverified HTTPS request")

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    print("ERROR: DATABASE_URL no definida.")
    sys.exit(1)

try:
    import psycopg2
except ImportError:
    os.system("pip install psycopg2-binary -q")
    import psycopg2

API_BASE = "https://www.sugef.fi.cr/Bccr.Sugef.Reportes_SitioWeb.API/"

SYNC_TARGETS = [
    {
        "key": "balance_total",
        "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroTotal",
        "payload_fn": lambda p: {"parametrosTotal": {"periodos": p, "codigoCuenta": ""}},
    },
    {
        "key": "resultados_total",
        "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroTotal",
        "payload_fn": lambda p: {"parametrosTotal": {"periodos": p, "codigoCuenta": ""}},
    },
    {
        "key": "balance_entidades",
        "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroEntidad",
        "payload_fn": lambda p: {"parametrosEntidad": {"codigoEntidad": "", "periodos": p, "codigoCuenta": ""}},
    },
    {
        "key": "resultados_entidades",
        "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroEntidad",
        "payload_fn": lambda p: {"parametrosEntidad": {"codigoEntidad": "", "periodos": p, "codigoCuenta": ""}},
    },
    {
        "key": "cartera_actividad",
        "url": API_BASE + "ReporteCrediticio/MAPI/ReporteActividadEconomica",
        "payload_fn": lambda p: {"parametrosCrediticio": {
            "codigoEntidad": "", "codigoTipoEntidad": "", "periodos": p, "normativa": "",
        }},
    },
    {
        "key": "cartera_categoria_riesgo",
        "url": API_BASE + "ReporteCrediticio/MAPI/ReporteCategoriaRiesgo",
        "payload_fn": lambda p: {"parametrosCrediticio": {
            "codigoEntidad": "", "codigoTipoEntidad": "", "periodos": p, "normativa": "",
        }},
    },
    {
        "key": "indicadores_total",
        "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteIndicadoresFinancierosTotal",
        "payload_fn": lambda p: {"parametrosTotal": {"periodos": p, "codigoCuenta": ""}},
    },
]


def _cache_key(url, payload):
    return hashlib.md5((url + json.dumps(payload, sort_keys=True)).encode()).hexdigest()


def _fin_de_mes(year, month):
    return f"{year}{month:02d}{monthrange(year, month)[1]:02d}"


def _es_respuesta_vacia(data) -> bool:
    """True si SUGEF respondió sin registros (período aún no publicado)."""
    if not isinstance(data, dict):
        return not data
    if data.get("tieneError"):
        return True
    listas = [v for v in data.values() if isinstance(v, list)]
    if listas and not any(len(v) > 0 for v in listas):
        return True
    return False


def _periodo_objetivo():
    """SUGEF publica con rezago y los meses más recientes llegan incompletos;
    por eso se ignoran los 2 meses más recientes (MESES_REZAGO) y se busca el
    último período estable retrocediendo mes a mes (máx. 6) con un sondeo."""
    MESES_REZAGO = 2
    probe = next(t for t in SYNC_TARGETS if t["key"] == "indicadores_total")
    hoy = date.today()
    y, m = hoy.year, hoy.month
    for _ in range(MESES_REZAGO):  # arrancar 2 meses atrás
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    for _ in range(6):
        p = _fin_de_mes(y, m)
        try:
            r = requests.post(probe["url"], json=probe["payload_fn"](p), verify=False, timeout=60)
            r.raise_for_status()
            if not _es_respuesta_vacia(r.json()):
                return p
        except Exception:
            pass
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return None


def main():
    print("=" * 55)
    print("  SUGEF → Supabase — Sincronización Mensual")
    print("=" * 55)

    pg = psycopg2.connect(DATABASE_URL, connect_timeout=10)
    cur = pg.cursor()

    # Crear tabla si no existe
    cur.execute("""
        CREATE TABLE IF NOT EXISTS api_cache (
            key TEXT PRIMARY KEY, url TEXT NOT NULL,
            params_json TEXT NOT NULL, data_json TEXT NOT NULL,
            fetched_at DOUBLE PRECISION NOT NULL
        );
    """)
    pg.commit()

    periodo = _periodo_objetivo()
    if periodo is None:
        print("\nSUGEF no devolvió datos en los últimos 6 meses. Nada que sincronizar.")
        cur.close()
        pg.close()
        return
    print(f"\nPeríodo objetivo: {periodo}\n")

    ok = errores = 0

    for target in SYNC_TARGETS:
        nombre  = target["key"]
        payload = target["payload_fn"](periodo)
        key     = _cache_key(target["url"], payload)

        # Saltar solo si ya hay datos REALES; un blob vacío se vuelve a bajar.
        cur.execute("SELECT data_json FROM api_cache WHERE key = %s", (key,))
        row = cur.fetchone()
        if row and not _es_respuesta_vacia(json.loads(row[0])):
            print(f"  ✓  {nombre:<30} {periodo}  (ya en Supabase)")
            ok += 1
            continue

        try:
            print(f"  ↓  {nombre:<30} {periodo}  descargando...", end="", flush=True)
            resp = requests.post(target["url"], json=payload, verify=False, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            if _es_respuesta_vacia(data):
                print("  VACÍO (omitido)")
                errores += 1
                continue
            data_json = json.dumps(data)
            cur.execute("""
                INSERT INTO api_cache (key, url, params_json, data_json, fetched_at)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (key) DO UPDATE SET data_json = EXCLUDED.data_json, fetched_at = EXCLUDED.fetched_at
            """, (key, target["url"], json.dumps(payload, sort_keys=True), data_json, time.time()))
            pg.commit()
            print("  OK")
            ok += 1
            time.sleep(0.5)
        except Exception as e:
            pg.rollback()
            print(f"  ERROR: {e}")
            errores += 1

    cur.execute("SELECT COUNT(*) FROM api_cache")
    total = cur.fetchone()[0]
    cur.close()
    pg.close()

    print(f"\n{'─'*55}")
    print(f"  Resultado: {ok} OK · {errores} errores")
    print(f"  Total en Supabase: {total:,} entradas")
    print(f"{'─'*55}\n")

    if errores:
        sys.exit(1)


if __name__ == "__main__":
    main()
