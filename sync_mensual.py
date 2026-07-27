#!/usr/bin/env python3
"""
sync_mensual.py — Descarga los datos del mes más reciente publicado por SUGEF.

Ejecutar manualmente:
    python sync_mensual.py

Programar con cron (día 5 de cada mes a las 8am):
    0 8 5 * * cd /ruta/al/proyecto && python sync_mensual.py >> data/sync.log 2>&1
"""
import sys
import hashlib
import json
import time
import warnings
from calendar import monthrange
from datetime import date
from pathlib import Path

import requests

warnings.filterwarnings("ignore", message="Unverified HTTPS request")

# Agregar el directorio del proyecto al path de Python
sys.path.insert(0, str(Path(__file__).parent))
from api.db import init_db, db_get, db_set, log_sync, get_synced, sync_stats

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
            "codigoEntidad": "", "codigoTipoEntidad": "",
            "periodos": p, "normativa": "",
        }},
    },
    {
        "key": "cartera_categoria_riesgo",
        "url": API_BASE + "ReporteCrediticio/MAPI/ReporteCategoriaRiesgo",
        "payload_fn": lambda p: {"parametrosCrediticio": {
            "codigoEntidad": "", "codigoTipoEntidad": "",
            "periodos": p, "normativa": "",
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


def _periodo_objetivo():
    """Retorna el período fin-de-mes más reciente que SUGEF probablemente ya publicó.
    SUGEF publica datos con ~5 días de retraso, así que si estamos antes del día 7
    tomamos el mes anterior al actual; si no, tomamos el mes actual."""
    hoy = date.today()
    if hoy.day < 7:
        if hoy.month == 1:
            return _fin_de_mes(hoy.year - 1, 12)
        return _fin_de_mes(hoy.year, hoy.month - 1)
    return _fin_de_mes(hoy.year, hoy.month)


def sync_periodo(periodo):
    synced_sets = {t["key"]: get_synced(t["key"]) for t in SYNC_TARGETS}
    ok = 0
    errores = 0

    for target in SYNC_TARGETS:
        nombre = target["key"]

        if periodo in synced_sets[nombre]:
            print(f"  ✓  {nombre:<30} {periodo}  (ya en sync_log)")
            ok += 1
            continue

        payload = target["payload_fn"](periodo)
        key = _cache_key(target["url"], payload)

        if db_get(key) is not None:
            log_sync(nombre, periodo, "ok")
            print(f"  ✓  {nombre:<30} {periodo}  (ya en base de datos)")
            ok += 1
            continue

        try:
            print(f"  ↓  {nombre:<30} {periodo}  descargando...", end="", flush=True)
            resp = requests.post(target["url"], json=payload, verify=False, timeout=60)
            resp.raise_for_status()
            db_set(key, target["url"], payload, resp.json())
            log_sync(nombre, periodo, "ok")
            print("  OK")
            ok += 1
            time.sleep(0.5)  # pausa gentil para no saturar la API de SUGEF
        except Exception as e:
            log_sync(nombre, periodo, "error", str(e)[:300])
            print(f"  ERROR: {e}")
            errores += 1

    return ok, errores


def main():
    print("=" * 55)
    print("  SUGEF Dashboard — Sincronización Mensual")
    print("=" * 55)

    init_db()
    periodo = _periodo_objetivo()
    print(f"\nPeríodo objetivo: {periodo}\n")

    ok, errores = sync_periodo(periodo)

    stats = sync_stats()
    print(f"\n{'─'*55}")
    print(f"  Resultado: {ok} OK · {errores} errores")
    print(f"  Base de datos: {stats['cached_entries']:,} entradas totales")
    print(f"  Último sync:   {stats['last_sync']}")
    print(f"{'─'*55}\n")

    if errores:
        sys.exit(1)


if __name__ == "__main__":
    main()
