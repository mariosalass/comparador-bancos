"""
Background sync: descarga todos los períodos disponibles de la API de SUGEF
y los guarda en SQLite. Corre en un hilo separado al iniciar el servidor.
El servidor arranca de inmediato; el sync llena la DB en segundo plano.
"""

import hashlib
import json
import threading
import time
import warnings
from calendar import monthrange
from datetime import date

import requests

warnings.filterwarnings("ignore", message="Unverified HTTPS request")

API_BASE = "https://www.sugef.fi.cr/Bccr.Sugef.Reportes_SitioWeb.API/"

# Reportes que se pre-cargan (los más pesados / más consultados)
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

# Estado del sync (compartido entre hilo y endpoints)
_state: dict = {
    "running":  False,
    "done":     0,
    "total":    0,
    "errors":   0,
    "current":  "",
    "started":  None,
}
_lock = threading.Lock()


def sync_status() -> dict:
    with _lock:
        s = dict(_state)
    pct = round(s["done"] / s["total"] * 100, 1) if s["total"] else 0
    s["pct"] = pct
    return s


def _cache_key(url: str, payload: dict) -> str:
    raw = url + json.dumps(payload, sort_keys=True)
    return hashlib.md5(raw.encode()).hexdigest()


def _all_periods(start_year: int = 2010) -> list[str]:
    """Genera todos los períodos fin-de-mes desde start_year hasta hoy, más reciente primero."""
    today = date.today()
    periods = []
    y, m = start_year, 1
    while (y < today.year) or (y == today.year and m <= today.month):
        last_day = monthrange(y, m)[1]
        periods.append(f"{y}{m:02d}{last_day:02d}")
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return periods[::-1]  # más reciente primero


def _fetch_one(target, periodo, synced_sets, db_get, db_set, log_sync):
    """Descarga un (target, periodo) si no está ya en DB. Retorna True si hizo fetch real."""
    if periodo in synced_sets[target["key"]]:
        return False

    payload = target["payload_fn"](periodo)
    key     = _cache_key(target["url"], payload)

    if db_get(key) is not None:
        log_sync(target["key"], periodo, "ok")
        return False

    try:
        resp = requests.post(target["url"], json=payload, verify=False, timeout=45)
        resp.raise_for_status()
        db_set(key, target["url"], payload, resp.json())
        log_sync(target["key"], periodo, "ok")
    except Exception as e:
        log_sync(target["key"], periodo, "error", str(e)[:300])
        return None  # error

    return True


def _run_sync():
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from .db import db_get, db_set, log_sync, get_synced

    all_periods = _all_periods(start_year=2010)
    # Prioridad: últimos 6 períodos primero, luego el resto
    priority = all_periods[:6]
    rest     = all_periods[6:]
    periods  = priority + rest
    total    = len(periods) * len(SYNC_TARGETS)

    with _lock:
        _state["running"] = True
        _state["done"]    = 0
        _state["errors"]  = 0
        _state["total"]   = total
        _state["started"] = time.strftime("%Y-%m-%d %H:%M:%S")

    synced_sets = {t["key"]: get_synced(t["key"]) for t in SYNC_TARGETS}

    # Fase 1: los 6 períodos más recientes en paralelo (4 workers)
    priority_tasks = [(t, p) for p in priority for t in SYNC_TARGETS]
    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = {
            ex.submit(_fetch_one, t, p, synced_sets, db_get, db_set, log_sync): (t, p)
            for t, p in priority_tasks
        }
        for f in as_completed(futures):
            result = f.result()
            with _lock:
                _state["done"] += 1
                if result is None:
                    _state["errors"] += 1
                t, p = futures[f]
                _state["current"] = f"{t['key']} · {p}"

    # Fase 2: el resto, secuencial con pausa gentil
    for periodo in rest:
        for target in SYNC_TARGETS:
            with _lock:
                _state["current"] = f"{target['key']} · {periodo}"
            result = _fetch_one(target, periodo, synced_sets, db_get, db_set, log_sync)
            with _lock:
                _state["done"] += 1
                if result is None:
                    _state["errors"] += 1
            if result is True:
                time.sleep(0.2)

    with _lock:
        _state["running"] = False
        _state["current"] = "Completado"


def start_background_sync():
    """Arranca el sync en un hilo daemon. Se llama al iniciar el servidor."""
    t = threading.Thread(target=_run_sync, daemon=True, name="sugef-sync")
    t.start()
    return t
