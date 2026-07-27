import warnings
import hashlib
import json
import os
import secrets as _secrets
import time
import requests
from calendar import monthrange as _monthrange
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from .db import init_db, db_get, db_set, sync_stats

warnings.filterwarnings("ignore", message="Unverified HTTPS request")

# Inicializar la base de datos al arrancar
init_db()

app = FastAPI(title="SUGEF Dashboard API")


def _verificar_cron_secret(request: Request):
    """Protege endpoints de sincronización contra invocación pública.

    Si la env var CRON_SECRET está definida, exige `Authorization: Bearer <secret>`.
    Vercel envía ese header automáticamente en las invocaciones de Cron Jobs
    cuando CRON_SECRET existe en el proyecto. Si no está definida (p. ej.
    desarrollo local), no se exige nada — comportamiento previo intacto.
    """
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return
    auth = request.headers.get("authorization", "")
    if not _secrets.compare_digest(auth, f"Bearer {secret}"):
        raise HTTPException(status_code=401, detail="No autorizado")


CACHE: dict = {}
CACHE_TTL = 30 * 60  # 30 minutos


def _cache_key(url: str, payload: dict) -> str:
    raw = url + json.dumps(payload, sort_keys=True)
    return hashlib.md5(raw.encode()).hexdigest()


def _range_to_periods(periodos_str: str) -> list[str]:
    """'20240101-20241231' → ['20240131','20240229',...,'20241231'] (end-of-month per period)."""
    # If it's a single date (no dash after position 8) return as-is
    if len(periodos_str) < 17 or periodos_str[8] != "-":
        return [periodos_str]
    start, end = periodos_str[:8], periodos_str[9:]
    sy, sm = int(start[:4]), int(start[4:6])
    ey, em = int(end[:4]), int(end[4:6])
    out = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        last = _monthrange(y, m)[1]
        out.append(f"{y}{m:02d}{last:02d}")
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


def _cache_get(key: str):
    entry = CACHE.get(key)
    if entry and (time.time() - entry["ts"]) < CACHE_TTL:
        return entry["data"]
    return None


def _cache_set(key: str, data):
    CACHE[key] = {"ts": time.time(), "data": data}


ALLOWED_ORIGINS = os.environ.get(
    "ALLOWED_ORIGINS",
    "*"
).split(",")

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_BASE = "https://www.sugef.fi.cr/Bccr.Sugef.Reportes_SitioWeb.API/"

REPORT_TYPES = {
    "actividad_economica": {
        "label": "Por Actividad Económica",
        "endpoint": "ReporteCrediticio/MAPI/ReporteActividadEconomica",
        "payload_type": "normal",
        "response_key": "listaActividadEconomica",
    },
    "actividad_economica_categoria_riesgo": {
        "label": "Por Actividad Económica y Categoría de Riesgo",
        "endpoint": "ReporteCrediticio/MAPI/ReporteActividadEconomicaCategoriaRiesgo",
        "payload_type": "normal",
        "response_key": "listaActividadEconomicaCategoriaRiesgo",
    },
    "actividad_economica_dias_atraso": {
        "label": "Por Actividad Económica y Días de Atraso",
        "endpoint": "ReporteCrediticio/MAPI/ReporteActividadEconomicaDiasAtraso",
        "payload_type": "dias_atraso",
        "response_key": "listaActividadEconomicaDiasAtraso",
    },
    "categoria_riesgo": {
        "label": "Por Categoría de Riesgo",
        "endpoint": "ReporteCrediticio/MAPI/ReporteCategoriaRiesgo",
        "payload_type": "normal",
        "response_key": "listaCategoriaRiesgo",
    },
    "categoria_riesgo_dias_atraso": {
        "label": "Por Categoría de Riesgo y Días de Atraso",
        "endpoint": "ReporteCrediticio/MAPI/ReporteCategoriaRiesgoDiasAtraso",
        "payload_type": "dias_atraso",
        "response_key": "listaCategoriaRiesgoDiasAtraso",
    },
    "dias_atraso": {
        "label": "Por Días de Atraso",
        "endpoint": "ReporteCrediticio/MAPI/ReporteDiasAtraso",
        "payload_type": "dias_atraso",
        "response_key": "listaDiasAtraso",
    },
    "tipo_moneda_cartera_persona": {
        "label": "Por Tipo Moneda, Cartera y Persona",
        "endpoint": "ReporteCrediticio/MAPI/ReporteTipoMonedaCarteraPersona",
        "payload_type": "normal",
        "response_key": "listaTipoMonedaCarteraPersona",
    },
}

FINANCIAL_REPORT_TYPES = {
    "balanza_entidad": {
        "label": "Balanza de Comprobación por Entidad",
        "group": "Balanza de Comprobación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanzaComprobacionEntidad",
        "payload_type": "entidad",
        "response_key": "listaBalanzaComprobacionEntidad",
    },
    "balanza_entidad_total": {
        "label": "Balanza de Comprobación por Entidad (Totalizado)",
        "group": "Balanza de Comprobación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanzaComprobacionTotalEntidad",
        "payload_type": "entidad",
        "response_key": "listaBalanzaComprobacionEntidad",
    },
    "balanza_sector": {
        "label": "Balanza de Comprobación por Sector",
        "group": "Balanza de Comprobación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanzaComprobacionSector",
        "payload_type": "sector",
        "response_key": "listaBalanzaComprobacionSector",
    },
    "balanza_sector_total": {
        "label": "Balanza de Comprobación por Sector (Totalizado)",
        "group": "Balanza de Comprobación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanzaComprobacionTotalSector",
        "payload_type": "sector",
        "response_key": "listaBalanzaComprobacionSector",
    },
    "balanza_total": {
        "label": "Balanza de Comprobación Total",
        "group": "Balanza de Comprobación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanzaComprobacion",
        "payload_type": "total",
        "response_key": "listaBalanzaComprobacionTotal",
    },
    "balanza_total_totalizado": {
        "label": "Balanza de Comprobación Total (Totalizado)",
        "group": "Balanza de Comprobación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanzaComprobacionTotal",
        "payload_type": "total",
        "response_key": "listaBalanzaComprobacionTotal",
    },
    "balance_af_entidad": {
        "label": "Balance de Situación — Análisis Financiero por Entidad",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroEntidad",
        "payload_type": "entidad",
        "response_key": "listaBalanceSituacionAnalisisFinancieroEntidad",
    },
    "balance_af_sector": {
        "label": "Balance de Situación — Análisis Financiero por Sector",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroSector",
        "payload_type": "sector",
        "response_key": "listaBalanceSituacionAnalisisFinancieroSector",
    },
    "balance_af_total": {
        "label": "Balance de Situación — Análisis Financiero Total",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroTotal",
        "payload_type": "total",
        "response_key": "listaBalanceSituacionAnalisisFinancieroTotal",
    },
    "balance_contable_entidad": {
        "label": "Balance de Situación — Contable por Entidad",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionContableEntidad",
        "payload_type": "entidad",
        "response_key": "listaBalanceSituacionContableEntidad",
    },
    "balance_contable_sector": {
        "label": "Balance de Situación — Contable por Sector",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionContableSector",
        "payload_type": "sector",
        "response_key": "listaBalanceSituacionContableSector",
    },
    "balance_contable_total": {
        "label": "Balance de Situación — Contable Total",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionContableTotal",
        "payload_type": "total",
        "response_key": "listaBalanceSituacionContableTotal",
    },
    "balance_contable2020_entidad": {
        "label": "Balance de Situación — Contable (desde mar-2020) por Entidad",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionContableDespuesMarzo2020Entidad",
        "payload_type": "entidad",
        "response_key": "listaBalanceSituacionContableEntidad",
    },
    "balance_contable2020_sector": {
        "label": "Balance de Situación — Contable (desde mar-2020) por Sector",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionContableDespuesMarzo2020Sector",
        "payload_type": "sector",
        "response_key": "listaBalanceSituacionContableSector",
    },
    "balance_contable2020_total": {
        "label": "Balance de Situación — Contable (desde mar-2020) Total",
        "group": "Balance de Situación",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionContableDespuesMarzo2020Total",
        "payload_type": "total",
        "response_key": "listaBalanceSituacionContableTotal",
    },
    "resultados_af_entidad": {
        "label": "Estado de Resultados — Análisis Financiero por Entidad",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroEntidad",
        "payload_type": "entidad",
        "response_key": "listaEstadoResultadosAnalisisFinancieroEntidad",
    },
    "resultados_af_sector": {
        "label": "Estado de Resultados — Análisis Financiero por Sector",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroSector",
        "payload_type": "sector",
        "response_key": "listaEstadoResultadosAnalisisFinancieroSector",
    },
    "resultados_af_total": {
        "label": "Estado de Resultados — Análisis Financiero Total",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroTotal",
        "payload_type": "total",
        "response_key": "listaEstadoResultadosAnalisisFinancieroTotal",
    },
    "resultados_contable_entidad": {
        "label": "Estado de Resultados — Contable por Entidad",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosContableEntidad",
        "payload_type": "entidad",
        "response_key": "listaEstadoResultadosContableEntidad",
    },
    "resultados_contable_sector": {
        "label": "Estado de Resultados — Contable por Sector",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosContableSector",
        "payload_type": "sector",
        "response_key": "listaEstadoResultadosContableSector",
    },
    "resultados_contable_total": {
        "label": "Estado de Resultados — Contable Total",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosContableTotal",
        "payload_type": "total",
        "response_key": "listaEstadoResultadosContableTotal",
    },
    "resultados_contable2020_entidad": {
        "label": "Estado de Resultados — Contable (desde mar-2020) por Entidad",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosContableDespuesMarzo2020Entidad",
        "payload_type": "entidad",
        "response_key": "listaEstadoResultadosContableEntidad",
    },
    "resultados_contable2020_sector": {
        "label": "Estado de Resultados — Contable (desde mar-2020) por Sector",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosContableDespuesMarzo2020Sector",
        "payload_type": "sector",
        "response_key": "listaEstadoResultadosContableSector",
    },
    "resultados_contable2020_total": {
        "label": "Estado de Resultados — Contable (desde mar-2020) Total",
        "group": "Estado de Resultados",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosContableDespuesMarzo2020Total",
        "payload_type": "total",
        "response_key": "listaEstadoResultadosContableTotal",
    },
    "indicadores_entidad": {
        "label": "Indicadores Financieros por Entidad",
        "group": "Indicadores Financieros",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteIndicadoresFinancierosEntidad",
        "payload_type": "entidad",
        "response_key": "listaIndicadoresFinancierosEntidad",
    },
    "indicadores_sector": {
        "label": "Indicadores Financieros por Sector",
        "group": "Indicadores Financieros",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteIndicadoresFinancierosSector",
        "payload_type": "sector",
        "response_key": "listaIndicadoresFinancierosSector",
    },
    "indicadores_total": {
        "label": "Indicadores Financieros Total",
        "group": "Indicadores Financieros",
        "endpoint": "ReportesFinancieraContable/MAPI/ReporteIndicadoresFinancierosTotal",
        "payload_type": "total",
        "response_key": "listaIndicadoresFinancierosTotal",
    },
}


class ReportRequest(BaseModel):
    report_type: str
    periodos: str
    codigoEntidad: Optional[str] = ""
    codigoTipoEntidad: Optional[str] = ""
    normativa: Optional[str] = ""
    diasAtraso: Optional[str] = ""


class FinancialReportRequest(BaseModel):
    report_type: str
    periodos: str
    codigoEntidad: Optional[str] = ""
    codigoTipoEntidad: Optional[str] = ""
    codigoCuenta: Optional[str] = ""


def _es_respuesta_vacia(data) -> bool:
    """True si SUGEF respondió sin registros (p. ej. período aún no publicado).
    Esas respuestas NO deben cachearse: si se guardan, nunca se reintentan."""
    if not isinstance(data, dict):
        return not data
    if data.get("tieneError"):
        return True
    listas = [v for v in data.values() if isinstance(v, list)]
    if listas and not any(len(v) > 0 for v in listas):
        return True
    return False


def _call_api(url: str, payload: dict) -> dict:
    key = _cache_key(url, payload)

    # L1: caché en memoria (30 min TTL). Se ignoran los blobs vacíos.
    cached = _cache_get(key)
    if cached is not None and not _es_respuesta_vacia(cached):
        return cached

    # L2: base de datos (Supabase/SQLite). Se ignoran los blobs vacíos cacheados
    # antes de que SUGEF publicara el período: así se vuelven a bajar.
    db_data = db_get(key)
    if db_data is not None and not _es_respuesta_vacia(db_data):
        _cache_set(key, db_data)
        return db_data

    # L3: API externa de SUGEF
    try:
        response = requests.post(url, json=payload, verify=False, timeout=45)
        response.raise_for_status()
        data = response.json()
        # No persistir respuestas vacías: el período aún no existe; reintentar luego.
        if not _es_respuesta_vacia(data):
            _cache_set(key, data)
            db_set(key, url, payload, data)
        return data
    except requests.exceptions.Timeout:
        raise HTTPException(status_code=504, detail="Timeout al consultar la API de SUGEF")
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Error al consultar la API de SUGEF: {str(e)}")


@app.get("/api/sync/status")
def get_sync_status():
    from .sync import sync_status
    return {**sync_status(), **sync_stats(), "memory_entries": len(CACHE)}


@app.get("/api/sync/run")
def run_sync_cron(request: Request):
    """Endpoint llamado por Vercel Cron Jobs el día 5 de cada mes."""
    _verificar_cron_secret(request)
    import hashlib, time, warnings
    from calendar import monthrange
    from datetime import date

    warnings.filterwarnings("ignore", message="Unverified HTTPS request")

    def _periodo(y, m):
        return f"{y}{m:02d}{monthrange(y, m)[1]:02d}"

    TARGETS = [
        {"key": "balance_total",       "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroTotal",    "payload": lambda p: {"parametrosTotal":    {"periodos": p, "codigoCuenta": ""}}},
        {"key": "resultados_total",    "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroTotal",    "payload": lambda p: {"parametrosTotal":    {"periodos": p, "codigoCuenta": ""}}},
        {"key": "balance_entidades",   "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroEntidad",  "payload": lambda p: {"parametrosEntidad":  {"codigoEntidad": "", "periodos": p, "codigoCuenta": ""}}},
        {"key": "resultados_entidades","url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroEntidad",  "payload": lambda p: {"parametrosEntidad":  {"codigoEntidad": "", "periodos": p, "codigoCuenta": ""}}},
        {"key": "cartera_actividad",   "url": API_BASE + "ReporteCrediticio/MAPI/ReporteActividadEconomica",                                 "payload": lambda p: {"parametrosCrediticio": {"codigoEntidad": "", "codigoTipoEntidad": "", "periodos": p, "normativa": ""}}},
        {"key": "cartera_categoria",   "url": API_BASE + "ReporteCrediticio/MAPI/ReporteCategoriaRiesgo",                                    "payload": lambda p: {"parametrosCrediticio": {"codigoEntidad": "", "codigoTipoEntidad": "", "periodos": p, "normativa": ""}}},
        {"key": "indicadores_total",   "url": API_BASE + "ReportesFinancieraContable/MAPI/ReporteIndicadoresFinancierosTotal",                "payload": lambda p: {"parametrosTotal":    {"periodos": p, "codigoCuenta": ""}}},
    ]

    # SUGEF publica con rezago y, además, los meses más recientes llegan
    # INCOMPLETOS (se completan durante el mes), lo que distorsiona los ratios.
    # Por eso se ignoran los 2 meses más recientes (MESES_REZAGO) y se busca el
    # último período estable retrocediendo mes a mes con un sondeo (máx. 6 meses).
    MESES_REZAGO = 2
    hoy = date.today()
    probe = TARGETS[-1]  # indicadores_total
    periodo = None
    y, m = hoy.year, hoy.month
    for _ in range(MESES_REZAGO):  # arrancar 2 meses atrás
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    for _ in range(6):
        p = _periodo(y, m)
        try:
            r = requests.post(probe["url"], json=probe["payload"](p), verify=False, timeout=60)
            r.raise_for_status()
            if not _es_respuesta_vacia(r.json()):
                periodo = p
                break
        except Exception:
            pass
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    if periodo is None:
        return {"periodo": None, "ok": 0, "skipped": 0, "errores": 0,
                "detalle": "SUGEF no devolvió datos en los últimos 6 meses"}

    ok, errores, skipped = 0, 0, 0
    for t in TARGETS:
        pl  = t["payload"](periodo)
        key = hashlib.md5((t["url"] + json.dumps(pl, sort_keys=True)).encode()).hexdigest()
        cached = db_get(key)
        # Solo se salta si ya hay datos REALES; un blob vacío cacheado se rebaja.
        if cached is not None and not _es_respuesta_vacia(cached):
            skipped += 1
            continue
        try:
            resp = requests.post(t["url"], json=pl, verify=False, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            if _es_respuesta_vacia(data):
                errores += 1
                continue
            _cache_set(key, data)
            db_set(key, t["url"], pl, data)
            ok += 1
            time.sleep(0.3)
        except Exception as e:
            errores += 1

    return {"periodo": periodo, "ok": ok, "skipped": skipped, "errores": errores}


@app.post("/api/sync/start")
def trigger_sync(request: Request):
    _verificar_cron_secret(request)
    from .sync import start_background_sync, sync_status
    if sync_status()["running"]:
        return {"message": "Sync ya está en progreso", "status": sync_status()}
    start_background_sync()
    return {"message": "Sync iniciado en segundo plano. Consultá /api/sync/status para ver el progreso."}


@app.delete("/api/cache")
def clear_cache():
    CACHE.clear()
    return {"message": "Caché en memoria limpiada"}


@app.get("/api/cache/status")
def cache_status():
    now = time.time()
    entries = [
        {"age_min": round((now - v["ts"]) / 60, 1), "expires_min": round((CACHE_TTL - (now - v["ts"])) / 60, 1)}
        for v in CACHE.values()
    ]
    return {"entries": len(CACHE), "ttl_min": CACHE_TTL // 60, "detail": entries}


@app.get("/api/report-types")
def get_report_types():
    return [{"id": k, "label": v["label"]} for k, v in REPORT_TYPES.items()]


@app.post("/api/report")
def get_report(req: ReportRequest):
    if req.report_type not in REPORT_TYPES:
        raise HTTPException(status_code=400, detail="Tipo de reporte inválido")

    config = REPORT_TYPES[req.report_type]
    url    = API_BASE + config["endpoint"]

    def make_payload(p: str) -> dict:
        if config["payload_type"] == "normal":
            return {"parametrosCrediticio": {
                "codigoEntidad": req.codigoEntidad,
                "codigoTipoEntidad": req.codigoTipoEntidad,
                "periodos": p, "normativa": req.normativa,
            }}
        return {"parametrosCrediticioDiasAtraso": {
            "codigoEntidad": req.codigoEntidad,
            "codigoTipoEntidad": req.codigoTipoEntidad,
            "periodos": p, "normativa": req.normativa,
            "diasAtraso": req.diasAtraso,
        }}

    periods = _range_to_periods(req.periodos)

    def fetch_period(p: str) -> list:
        data = _call_api(url, make_payload(p))
        return data.get(config["response_key"], [])

    with ThreadPoolExecutor(max_workers=min(6, len(periods))) as ex:
        results = list(ex.map(fetch_period, periods))

    all_rows = [row for batch in results for row in batch]
    return {
        "data": all_rows,
        "total": len(all_rows),
        "columns": list(all_rows[0].keys()) if all_rows else [],
        "cached": True,
    }


@app.get("/api/download-catalog")
def get_download_catalog():
    """Catálogo unificado de TODOS los reportes descargables (crediticios + financieros).
    Lo consume el Centro de Descargas del frontend."""
    catalog = []
    for k, v in REPORT_TYPES.items():
        catalog.append({
            "id": k,
            "label": v["label"],
            "family": "credito",
            "group": "Cartera Crediticia",
            "payload_type": v["payload_type"],
        })
    for k, v in FINANCIAL_REPORT_TYPES.items():
        catalog.append({
            "id": k,
            "label": v["label"],
            "family": "financiero",
            "group": v["group"],
            "payload_type": v["payload_type"],
        })
    return catalog


@app.get("/api/financial-report-types")
def get_financial_report_types():
    groups = {}
    for k, v in FINANCIAL_REPORT_TYPES.items():
        g = v["group"]
        if g not in groups:
            groups[g] = []
        groups[g].append({"id": k, "label": v["label"], "payload_type": v["payload_type"]})
    return groups


@app.post("/api/financial-report")
def get_financial_report(req: FinancialReportRequest):
    if req.report_type not in FINANCIAL_REPORT_TYPES:
        raise HTTPException(status_code=400, detail="Tipo de reporte financiero inválido")

    config = FINANCIAL_REPORT_TYPES[req.report_type]
    url    = API_BASE + config["endpoint"]

    def make_payload(p: str) -> dict:
        if config["payload_type"] == "entidad":
            return {"parametrosEntidad": {"codigoEntidad": req.codigoEntidad, "periodos": p, "codigoCuenta": req.codigoCuenta}}
        elif config["payload_type"] == "sector":
            return {"parametrosSector": {"codigoTipoEntidad": req.codigoTipoEntidad, "periodos": p, "codigoCuenta": req.codigoCuenta}}
        return {"parametrosTotal": {"periodos": p, "codigoCuenta": req.codigoCuenta}}

    periods = _range_to_periods(req.periodos)

    def fetch_period(p: str) -> list:
        data = _call_api(url, make_payload(p))
        return data.get(config["response_key"], [])

    with ThreadPoolExecutor(max_workers=min(6, len(periods))) as ex:
        results = list(ex.map(fetch_period, periods))

    all_rows = [row for batch in results for row in batch]
    return {
        "data": all_rows,
        "total": len(all_rows),
        "columns": list(all_rows[0].keys()) if all_rows else [],
        "cached": True,
    }


BCCR_BASE = "https://apim.bccr.fi.cr/SDDE/api/Bccr.GE.SDDE.Publico.Indicadores.API"
BCCR_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJCQ0NSLVNEREUiLCJzdWIiOiJhYWJvbmlsbGFyb0BnbWFpbC5jb20iLCJhdWQiOiJTRERFLVNpdGlvRXh0ZXJubyIsImV4cCI6MjUzNDAyMzAwODAwLCJuYmYiOjE3NzY5ODM1MDYsImlhdCI6MTc3Njk4MzUwNiwianRpIjoiYjNkY2JmYWYtNGQ5Ni00NjQ5LWIzMjQtMzVmZTYzMTY2NzVlIiwiZW1haWwiOiJhYWJvbmlsbGFyb0BnbWFpbC5jb20ifQ"
    ".3_LehIN_Ucb--r1Qio3sTUeThrfD1R5YCWcgxVdNqD4"
)
BCCR_HEADERS = {
    "Authorization": f"Bearer {BCCR_TOKEN}",
    "Content-Type": "application/json",
    "User-Agent": "SUGEF-Dashboard/1.0",
}

BCCR_INDICADORES = [
    {"id": 317,   "nombre": "Tipo de cambio compra",                   "grupo": "Tipo de Cambio",   "periodicidad": "Diaria",    "unidad": "₡/USD"},
    {"id": 318,   "nombre": "Tipo de cambio venta",                    "grupo": "Tipo de Cambio",   "periodicidad": "Diaria",    "unidad": "₡/USD"},
    {"id": 319,   "nombre": "TC interbancario promedio mensual",        "grupo": "Tipo de Cambio",   "periodicidad": "Mensual",   "unidad": "₡/USD"},
    {"id": 3541,  "nombre": "Tasa de política monetaria (TPM)",        "grupo": "Tasas de Interés", "periodicidad": "Diaria",    "unidad": "%"},
    {"id": 446,   "nombre": "Tasa de redescuento",                     "grupo": "Tasas de Interés", "periodicidad": "Mensual",   "unidad": "%"},
    {"id": 22208, "nombre": "Tasa de interés mínima (mercado)",        "grupo": "Tasas de Interés", "periodicidad": "Diaria",    "unidad": "%"},
    {"id": 25483, "nombre": "IPC — Variación mensual (J2015=100)",     "grupo": "Inflación / IPC",  "periodicidad": "Mensual",   "unidad": "%"},
    {"id": 25485, "nombre": "IPC — Variación interanual (J2015=100)",  "grupo": "Inflación / IPC",  "periodicidad": "Mensual",   "unidad": "%"},
    {"id": 22287, "nombre": "Meta de inflación del BCCR",              "grupo": "Inflación / IPC",  "periodicidad": "Mensual",   "unidad": "%"},
    {"id": 22796, "nombre": "Tasa de desempleo abierto",               "grupo": "Mercado Laboral",  "periodicidad": "Trimestral","unidad": "%"},
    {"id": 23630, "nombre": "Tasa de desempleo (ENAHO)",               "grupo": "Mercado Laboral",  "periodicidad": "Mensual",   "unidad": "%"},
]


def _iso_to_bccr(iso_date: str) -> str:
    return iso_date.replace("-", "/")


def _bccr_get(path: str, params: dict) -> dict:
    try:
        resp = requests.get(
            BCCR_BASE + path,
            params=params,
            headers=BCCR_HEADERS,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        if not data.get("estado"):
            raise HTTPException(status_code=502, detail=data.get("mensaje", "Error BCCR"))
        return data
    except HTTPException:
        raise
    except requests.exceptions.Timeout:
        raise HTTPException(status_code=504, detail="Timeout al consultar la API del BCCR")
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Error de red BCCR: {str(e)}")


@app.get("/api/bccr/indicadores")
def get_bccr_indicadores():
    return BCCR_INDICADORES


@app.get("/api/bccr/indicador")
def get_bccr_indicador(
    id: int = Query(..., description="Código del indicador BCCR"),
    fechaInicio: str = Query(..., description="Fecha inicio yyyy-mm-dd"),
    fechaFinal: str = Query(..., description="Fecha final  yyyy-mm-dd"),
):
    bkey = f"bccr2_{id}_{fechaInicio}_{fechaFinal}"
    cached = _cache_get(bkey)
    if cached is not None:
        return {**cached, "cached": True}

    data = _bccr_get(
        f"/indicadoresEconomicos/{id}/series",
        {"fechaInicio": _iso_to_bccr(fechaInicio), "fechaFin": _iso_to_bccr(fechaFinal), "idioma": "es"},
    )

    rows = []
    for bloque in data.get("datos", []):
        for s in bloque.get("series", []):
            rows.append({"fecha": s["fecha"], "valor": s.get("valorDatoPorPeriodo")})

    meta = next((i for i in BCCR_INDICADORES if i["id"] == id), {})
    result = {"data": rows, "total": len(rows), "indicador": meta, "cached": False}
    _cache_set(bkey, result)
    return result


@app.get("/api/bccr/tipo-de-cambio")
def get_tipo_de_cambio_hoy():
    from datetime import date, timedelta
    today = date.today()
    fecha_fin = today.strftime("%Y-%m-%d")
    fecha_ini = (today - timedelta(days=7)).strftime("%Y-%m-%d")

    bkey = f"bccr2_tc_{fecha_fin}"
    cached = _cache_get(bkey)
    if cached is not None:
        return cached

    data = _bccr_get(
        "/indicadoresEconomicos/318/series",
        {"fechaInicio": _iso_to_bccr(fecha_ini), "fechaFin": _iso_to_bccr(fecha_fin), "idioma": "es"},
    )

    rows = []
    for bloque in data.get("datos", []):
        for s in bloque.get("series", []):
            rows.append({"fecha": s["fecha"], "valor": s.get("valorDatoPorPeriodo")})

    if not rows:
        raise HTTPException(status_code=404, detail="Sin datos de tipo de cambio")

    ultimo = rows[-1]
    result = {"fecha": ultimo["fecha"], "valor": ultimo["valor"], "indicador": 318}
    _cache_set(bkey, result)
    return result



# ── Helpers para Árbol ROE ─────────────────────────────────────────────────

def _extract_saldos(rows: list) -> dict:
    result = {}
    for row in rows:
        cuenta = int(row["cuentaIASEF"])
        result[cuenta] = row["saldoIASEF"]
    return result


def _compute_roe(balance: dict, resultados: dict):
    ta  = balance.get(10000)   # Activo Total
    eq  = balance.get(25000)   # Patrimonio
    ni  = resultados.get(30000) # Resultado Final

    raw = {
        "net_income":      ni,
        "total_assets":    ta,
        "total_equity":    eq,
        "total_revenue":   (resultados.get(31100) or 0) + (resultados.get(31400) or 0),
        "total_expenses":  (resultados.get(31200) or 0) + (resultados.get(32000) or 0) + (resultados.get(34100) or 0),
        "interest_expense":  resultados.get(31200),
        "gasto_publico":     resultados.get(31201),
        "gasto_bccr":        resultados.get(31202),
        "gasto_entidades":   resultados.get(31203),
        "gastos_admin":      resultados.get(32000),
        "gastos_personal":   resultados.get(32100),
        "gastos_generales":  resultados.get(32200),
        "estimaciones":      resultados.get(34100),
        "impuestos":         resultados.get(36000),
        "interest_income":   resultados.get(31100),
        "ing_inversiones":   resultados.get(31101),
        "ing_creditos":      resultados.get(31102),
        "ing_comisiones":    resultados.get(31400),
        "ing_comis_cont":    resultados.get(31401),
        "ing_servicios":     resultados.get(31402),
    }

    def pct(n, d):
        if n is None or not d:
            return None
        return (n / d) * 100

    def mult(n, d):
        if n is None or not d:
            return None
        return n / d

    ratios = {
        "roe":                       pct(ni, eq),
        "roa":                       pct(ni, ta),
        "equity_multiplier":         mult(ta, eq),
        "expense_ratio":             pct(raw["total_expenses"],      ta),
        "interest_expense_ratio":    pct(raw["interest_expense"],    ta),
        "gasto_publico_ratio":       pct(raw["gasto_publico"],       ta),
        "gasto_bccr_ratio":          pct(raw["gasto_bccr"],          ta),
        "gasto_entidades_ratio":     pct(raw["gasto_entidades"],     ta),
        "noninterest_expense_ratio": pct(raw["gastos_admin"],        ta),
        "gastos_personal_ratio":     pct(raw["gastos_personal"],     ta),
        "gastos_generales_ratio":    pct(raw["gastos_generales"],    ta),
        "provisions_ratio":          pct(raw["estimaciones"],        ta),
        "tax_ratio":                 pct(raw["impuestos"],           ta),
        "asset_utilization":         pct(raw["total_revenue"],       ta),
        "interest_income_ratio":     pct(raw["interest_income"],     ta),
        "ing_inversiones_ratio":     pct(raw["ing_inversiones"],     ta),
        "ing_creditos_ratio":        pct(raw["ing_creditos"],        ta),
        "noninterest_income_ratio":  pct(raw["ing_comisiones"],      ta),
        "ing_comis_cont_ratio":      pct(raw["ing_comis_cont"],      ta),
        "ing_servicios_ratio":       pct(raw["ing_servicios"],       ta),
    }

    patrimonio_negativo = eq is not None and eq < 0

    # Guardrail: detecta datos incompletos (p. ej. el balance del mes más reciente
    # aún sin publicar por completo). Si el Activo Total llega parcial/minúsculo,
    # los ratios flujo/activo explotan (ROE/ROA de miles de %). En ese caso se
    # marca el período como incompleto para no mostrar valores absurdos.
    roe_v, roa_v, em_v = ratios["roe"], ratios["roa"], ratios["equity_multiplier"]
    datos_incompletos = (
        not ta or ta <= 0
        or eq is None
        or (roe_v is not None and abs(roe_v) > 150)
        or (roa_v is not None and abs(roa_v) > 50)
        or (em_v is not None and (em_v < 1.05 or em_v > 80))
    )

    return ratios, raw, patrimonio_negativo, datos_incompletos


class RoeRequest(BaseModel):
    periodos: str
    codigoEntidad: Optional[str] = ""
    codigoTipoEntidad: Optional[str] = ""


# ── Entidades ──────────────────────────────────────────────────────────────

# Snapshot estático de entidades del sistema financiero (46 al 2024-09).
# La consulta en vivo a SUGEF para esta lista tarda ~44s y, en serverless (sin
# caché de memoria entre invocaciones), colgaba el selector de bancos en cada
# cold start. La lista cambia muy de vez en cuando, así que se sirve fija.
# Para regenerarla: GET /api/entidades-refresh (consulta en vivo y devuelve el
# arreglo actualizado para pegar aquí).
ENTIDADES_SNAPSHOT = [
    {"codigo": "4000000019", "alias": "Banco de Costa Rica", "sector": "Bancos Comerciales Del Estado"},
    {"codigo": "4000001021", "alias": "Banco Nacional de Costa Rica", "sector": "Bancos Comerciales Del Estado"},
    {"codigo": "4000042152", "alias": "Banco Popular y de Desarrollo Comunal", "sector": "Bancos Creados Por Leyes Especiales"},
    {"codigo": "3007078890", "alias": "Banco Hipotecario de la Vivienda", "sector": "Bancos Creados Por Leyes Especiales"},
    {"codigo": "3101012009", "alias": "Banco BAC San José (Costa Rica) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101048587", "alias": "Banco BCT S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101216492", "alias": "Banco Cathay (Costa Rica) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101692649", "alias": "Banco CMB (Costa Rica) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101046008", "alias": "Banco Davivienda (Costa Rica) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101484559", "alias": "Banco General (Costa Rica) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101079006", "alias": "Banco Improsa S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101023155", "alias": "Banco Lafise S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101127487", "alias": "Banco Promerica (Costa Rica) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101046536", "alias": "DAVIBANK- DAVIBANK (COSTA RICA) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101089984", "alias": "Prival Bank (Costa Rica) S.A.", "sector": "Bancos Privados Y Cooperativos"},
    {"codigo": "3101052431", "alias": "Financiera Cafsa S.A.", "sector": "Empresas Financieras No Bancarias"},
    {"codigo": "3101192928", "alias": "Financiera Comeca S.A.", "sector": "Empresas Financieras No Bancarias"},
    {"codigo": "3101135871", "alias": "Financiera Desyfin S.A.", "sector": "Empresas Financieras No Bancarias"},
    {"codigo": "3101591259", "alias": "Financiera Monge S.A.", "sector": "Empresas Financieras No Bancarias"},
    {"codigo": "3101059618", "alias": "Financiera Multimoney S.A.", "sector": "Empresas Financieras No Bancarias"},
    {"codigo": "3007002820", "alias": "Caja de Ahorro y Préstamos de la Asociación Nacional de Educadores", "sector": "Otras Entidades Financieras"},
    {"codigo": "3004045290", "alias": "Cooperativa de Ahorro y Crédito de la Comunidad de Ciudad Quesada R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004075890", "alias": "Cooperativa de Ahorro y Crédito Antonio Vega Granados R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045138", "alias": "Cooperativa de Ahorro y Crédito Alianza de Pérez Zeledón R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045347", "alias": "Cooperativa de Servicios Múltiples La Amistad R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045027", "alias": "Cooperativa de Ahorro y Crédito ANDE No. 1 R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004092063", "alias": "Cooperativa de Ahorro y Crédito de los Empleados del Instituto Costarricense de Acueductos y Alcantarillados R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004056856", "alias": "Cooperativa de Ahorro y Crédito de los Empleados del Banco Popular y de Desarrollo Comunal R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045110", "alias": "Cooperativa de Ahorro y Crédito de las Personas Físicas y Jurídicas R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004051626", "alias": "Cooperativa de Ahorro y Crédito Refaccionario de Alfaro Ruiz R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004204661", "alias": "Cooperativa de Ahorro y Crédito de los Empleados del Sector Público e Independiente R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045236", "alias": "Cooperativa de Ahorro y Crédito de la Comunidad de Grecia R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045564", "alias": "Cooperativa de Ahorro y Crédito de los Servidores Judiciales R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004071101", "alias": "Cooperativa de Ahorro y Crédito y Servicios Múltiples de los Médicos R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004078670", "alias": "Cooperativa de Ahorro y Crédito de los Empleados del Ministerio de Educación Pública R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045205", "alias": "Coperativa Nacional de Educadores R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004061271", "alias": "Cooperativa de Ahorro y Crédito de San Marcos de Tarrazú R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004045710", "alias": "Cooperativa de Ahorro y Crédito Refaccionario de la Comunidad de San Ramón R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004066984", "alias": "Cooperativa Universitaria de Ahorro y Crédito R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3004161481", "alias": "Cooperativa de Ahorro y Crédito para el Desarrollo R.L.", "sector": "Organizaciones Cooperativas De Ahorro Y Crédito"},
    {"codigo": "3009045021", "alias": "Grupo Mutual Alajuela – La Vivienda de Ahorro y Préstamo", "sector": "Entidades Autorizadas Sistema Financiero Nacional Vivienda"},
    {"codigo": "3009045143", "alias": "Mutual Cartago de Ahorro y Préstamo", "sector": "Entidades Autorizadas Sistema Financiero Nacional Vivienda"},
    {"codigo": "3101799797", "alias": "Airpak Casa de Cambio Sociedad Anónima", "sector": "Casas De Cambio"},
    {"codigo": "3101795689", "alias": "ARI CASA DE CAMBIO INTERNACIONAL SOCIEDAD ANONIMA", "sector": "Casas De Cambio"},
    {"codigo": "3101201601", "alias": "CASA DE CAMBIO TELEDOLAR SOCIEDAD ANONIMA", "sector": "Casas De Cambio"},
    {"codigo": "3101346229", "alias": "Global Exchange Casa de Cambio S A", "sector": "Casas De Cambio"},
]


def _entidades_en_vivo():
    """Consulta en vivo la lista de entidades a SUGEF (lenta, ~44s). Usada por el
    endpoint de refresco y como respaldo si el snapshot estuviera vacío."""
    url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroEntidad"
    payload = {"parametrosEntidad": {"codigoEntidad": "", "periodos": "20240930", "codigoCuenta": "10000"}}
    data = _call_api(url, payload)
    rows = data.get("listaBalanceSituacionAnalisisFinancieroEntidad", [])
    seen = set()
    entidades = []
    for row in rows:
        codigo = row["codigoEntidad"]
        if codigo in seen:
            continue
        seen.add(codigo)
        nombre = row["nombreEntidad"]
        alias = nombre.split(" - ", 1)[1].strip() if " - " in nombre else nombre.strip()
        sector = row["descripcionSector"].title()
        entidades.append({"codigo": codigo, "alias": alias, "sector": sector})
    return entidades


@app.get("/api/entidades")
def get_entidades():
    # Respuesta instantánea desde el snapshot. Sin llamadas externas en el path.
    return ENTIDADES_SNAPSHOT


@app.get("/api/entidades-refresh")
def refresh_entidades():
    """Consulta en vivo (lenta) y devuelve la lista actual para actualizar el
    snapshot manualmente si entró/salió alguna entidad."""
    return _entidades_en_vivo()


# ── Árbol ROE ──────────────────────────────────────────────────────────────

@app.post("/api/roe-tree")
def get_roe_tree(req: RoeRequest):
    if req.codigoEntidad:
        scope = "entidad"
        bal_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroEntidad"
        res_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroEntidad"
        bal_p   = {"parametrosEntidad": {"codigoEntidad": req.codigoEntidad, "periodos": req.periodos, "codigoCuenta": ""}}
        res_p   = {"parametrosEntidad": {"codigoEntidad": req.codigoEntidad, "periodos": req.periodos, "codigoCuenta": ""}}
        bal_key = "listaBalanceSituacionAnalisisFinancieroEntidad"
        res_key = "listaEstadoResultadosAnalisisFinancieroEntidad"
    else:
        scope = "total"
        bal_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroTotal"
        res_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroTotal"
        bal_p   = {"parametrosTotal": {"periodos": req.periodos, "codigoCuenta": ""}}
        res_p   = {"parametrosTotal": {"periodos": req.periodos, "codigoCuenta": ""}}
        bal_key = "listaBalanceSituacionAnalisisFinancieroTotal"
        res_key = "listaEstadoResultadosAnalisisFinancieroTotal"

    bal_data = _call_api(bal_url, bal_p)
    res_data = _call_api(res_url, res_p)
    balance     = _extract_saldos(bal_data.get(bal_key, []))
    resultados  = _extract_saldos(res_data.get(res_key, []))
    ratios, raw, patrimonio_negativo, datos_incompletos = _compute_roe(balance, resultados)
    return {"ratios": ratios, "raw": raw, "periodos": req.periodos, "scope": scope,
            "patrimonio_negativo": patrimonio_negativo, "datos_incompletos": datos_incompletos}


# ── Ranking ROE (todas las entidades) ─────────────────────────────────────

@app.post("/api/roe-ranking")
def get_roe_ranking(req: RoeRequest):
    from collections import defaultdict
    bal_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroEntidad"
    res_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroEntidad"
    bal_p   = {"parametrosEntidad": {"codigoEntidad": "", "periodos": req.periodos, "codigoCuenta": ""}}
    res_p   = {"parametrosEntidad": {"codigoEntidad": "", "periodos": req.periodos, "codigoCuenta": ""}}

    bal_data = _call_api(bal_url, bal_p)
    res_data = _call_api(res_url, res_p)

    entity_bal  = defaultdict(dict)
    entity_res  = defaultdict(dict)
    entity_info = {}

    for row in bal_data.get("listaBalanceSituacionAnalisisFinancieroEntidad", []):
        eid = row["codigoEntidad"]
        entity_bal[eid][int(row["cuentaIASEF"])] = row["saldoIASEF"]
        if eid not in entity_info:
            nombre = row["nombreEntidad"]
            alias = nombre.split(" - ", 1)[1].strip() if " - " in nombre else nombre.strip()
            entity_info[eid] = alias

    for row in res_data.get("listaEstadoResultadosAnalisisFinancieroEntidad", []):
        eid = row["codigoEntidad"]
        entity_res[eid][int(row["cuentaIASEF"])] = row["saldoIASEF"]

    entities = []
    for eid, bal in entity_bal.items():
        ratios, raw, patrimonio_negativo, datos_incompletos = _compute_roe(bal, entity_res.get(eid, {}))
        entities.append({
            "entity_id":           eid,
            "entity_name":         entity_info.get(eid, eid),
            "ratios":              ratios,
            "raw":                 raw,
            "patrimonio_negativo": patrimonio_negativo,
            "datos_incompletos":   datos_incompletos,
        })

    return {"entities": entities, "total": len(entities), "periodos": req.periodos}


# ── Comparación ROE (múltiples entidades seleccionadas) ────────────────────

class RoeCompareRequest(BaseModel):
    periodos: str
    codigosEntidad: list

@app.post("/api/roe-compare")
def get_roe_compare(req: RoeCompareRequest):
    if not req.codigosEntidad:
        raise HTTPException(status_code=400, detail="Se requiere al menos una entidad")
    from collections import defaultdict
    from concurrent.futures import ThreadPoolExecutor, as_completed

    requested = set(req.codigosEntidad)
    bal_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteBalanceSituacionAnalisisFinancieroEntidad"
    res_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroEntidad"

    # Fase 1: consulta masiva (usa la DB local, muy rápida)
    bal_p = {"parametrosEntidad": {"codigoEntidad": "", "periodos": req.periodos, "codigoCuenta": ""}}
    res_p = {"parametrosEntidad": {"codigoEntidad": "", "periodos": req.periodos, "codigoCuenta": ""}}
    bal_data = _call_api(bal_url, bal_p)
    res_data = _call_api(res_url, res_p)

    entity_bal  = defaultdict(dict)
    entity_res  = defaultdict(dict)
    entity_info = {}

    for row in bal_data.get("listaBalanceSituacionAnalisisFinancieroEntidad", []):
        eid = row["codigoEntidad"]
        if eid not in requested:
            continue
        entity_bal[eid][int(row["cuentaIASEF"])] = row["saldoIASEF"]
        if eid not in entity_info:
            nombre = row["nombreEntidad"]
            entity_info[eid] = nombre.split(" - ", 1)[1].strip() if " - " in nombre else nombre.strip()

    for row in res_data.get("listaEstadoResultadosAnalisisFinancieroEntidad", []):
        eid = row["codigoEntidad"]
        if eid in requested:
            entity_res[eid][int(row["cuentaIASEF"])] = row["saldoIASEF"]

    # Fase 2: fallback individual solo para entidades no encontradas en el masivo
    missing = requested - set(entity_bal.keys())
    if missing:
        def fetch_one(codigo):
            try:
                bp = {"parametrosEntidad": {"codigoEntidad": codigo, "periodos": req.periodos, "codigoCuenta": ""}}
                rp = {"parametrosEntidad": {"codigoEntidad": codigo, "periodos": req.periodos, "codigoCuenta": ""}}
                bd = _call_api(bal_url, bp)
                rd = _call_api(res_url, rp)
                brows = bd.get("listaBalanceSituacionAnalisisFinancieroEntidad", [])
                rrows = rd.get("listaEstadoResultadosAnalisisFinancieroEntidad", [])
                if not brows:
                    return
                entity_bal[codigo] = {int(r["cuentaIASEF"]): r["saldoIASEF"] for r in brows}
                entity_res[codigo] = {int(r["cuentaIASEF"]): r["saldoIASEF"] for r in rrows}
                nombre = brows[0]["nombreEntidad"]
                entity_info[codigo] = nombre.split(" - ", 1)[1].strip() if " - " in nombre else nombre.strip()
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=min(4, len(missing))) as ex:
            list(ex.map(fetch_one, missing))

    entities = []
    for eid in req.codigosEntidad:
        if eid not in entity_bal:
            continue
        ratios, raw, patrimonio_negativo, datos_incompletos = _compute_roe(entity_bal[eid], entity_res.get(eid, {}))
        entities.append({
            "entity_id":           eid,
            "entity_name":         entity_info.get(eid, eid),
            "ratios":              ratios,
            "raw":                 raw,
            "patrimonio_negativo": patrimonio_negativo,
            "datos_incompletos":   datos_incompletos,
        })

    return {"entities": entities, "total": len(entities), "periodos": req.periodos}



# ── Capital & Semáforo Regulatorio ────────────────────────────────────────

SUGEF_THRESHOLDS = [
    {"key": "roe",                       "label": "Retorno sobre Patrimonio (ROE)",           "grupo": "Rentabilidad",       "unidad": "%", "direction": "higher", "verde": 10.0, "amarillo": 5.0,  "referencia": "Benchmark bancos CR: >10%"},
    {"key": "roa",                       "label": "Retorno sobre Activos (ROA)",              "grupo": "Rentabilidad",       "unidad": "%", "direction": "higher", "verde": 1.0,  "amarillo": 0.5,  "referencia": "Benchmark internacional: >1% eficiente"},
    {"key": "equity_multiplier",         "label": "Multiplicador de Capital (Apalancamiento)","grupo": "Solvencia",          "unidad": "×", "direction": "lower",  "verde": 12.0, "amarillo": 15.0, "referencia": "Inverso al ISP; <12 indica solvencia robusta"},
    {"key": "asset_utilization",         "label": "Utilización de Activos",                   "grupo": "Rentabilidad",       "unidad": "%", "direction": "higher", "verde": 6.0,  "amarillo": 4.0,  "referencia": "Ingresos totales / Activos"},
    {"key": "interest_income_ratio",     "label": "Ingresos Financieros / Activos",           "grupo": "Ingresos",           "unidad": "%", "direction": "higher", "verde": 5.0,  "amarillo": 3.0,  "referencia": "Rendimiento del portafolio crediticio"},
    {"key": "interest_expense_ratio",    "label": "Gastos Financieros / Activos",             "grupo": "Costos de Fondeo",   "unidad": "%", "direction": "lower",  "verde": 3.0,  "amarillo": 5.0,  "referencia": "Costo de captaciones como % del activo"},
    {"key": "noninterest_expense_ratio", "label": "Gastos Administrativos / Activos",         "grupo": "Eficiencia",         "unidad": "%", "direction": "lower",  "verde": 2.5,  "amarillo": 4.0,  "referencia": "Indicador clave de eficiencia operativa"},
    {"key": "gastos_personal_ratio",     "label": "Gastos de Personal / Activos",             "grupo": "Eficiencia",         "unidad": "%", "direction": "lower",  "verde": 1.5,  "amarillo": 2.5,  "referencia": "Principal componente del gasto operativo"},
    {"key": "provisions_ratio",          "label": "Estimaciones Netas / Activos",             "grupo": "Calidad Crediticia", "unidad": "%", "direction": "lower",  "verde": 1.5,  "amarillo": 3.0,  "referencia": "Proxy de deterioro; SUGEF Acuerdo 1-05"},
    {"key": "expense_ratio",             "label": "Gastos Totales / Activos",                 "grupo": "Eficiencia",         "unidad": "%", "direction": "lower",  "verde": 5.0,  "amarillo": 7.0,  "referencia": "Carga total de costos sobre el balance"},
    {"key": "tax_ratio",                 "label": "Impuestos / Activos",                      "grupo": "Rentabilidad",       "unidad": "%", "direction": "lower",  "verde": 0.5,  "amarillo": 1.0,  "referencia": "Carga tributaria efectiva sobre activos"},
    {"key": "noninterest_income_ratio",  "label": "Ingresos No Financieros / Activos",        "grupo": "Ingresos",           "unidad": "%", "direction": "higher", "verde": 1.0,  "amarillo": 0.5,  "referencia": "Comisiones — diversificación de ingresos"},
]


class CapitalRequest(BaseModel):
    periodos: str
    codigoEntidad: Optional[str] = ""
    codigoTipoEntidad: Optional[str] = ""


@app.post("/api/capital")
def get_capital_semaforo(req: CapitalRequest):
    roe_req = RoeRequest(
        periodos=req.periodos,
        codigoEntidad=req.codigoEntidad,
        codigoTipoEntidad=req.codigoTipoEntidad,
    )
    roe_data = get_roe_tree(roe_req)
    ratios = roe_data["ratios"]

    indicators = []
    for t in SUGEF_THRESHOLDS:
        v = ratios.get(t["key"])
        if v is None:
            semaforo = "gris"
        elif t["direction"] == "higher":
            semaforo = "verde" if v >= t["verde"] else ("amarillo" if v >= t["amarillo"] else "rojo")
        else:
            semaforo = "verde" if v <= t["verde"] else ("amarillo" if v <= t["amarillo"] else "rojo")
        indicators.append({**t, "value": v, "semaforo": semaforo})

    return {
        "indicators": indicators,
        "resumen": {
            "verde":    sum(1 for i in indicators if i["semaforo"] == "verde"),
            "amarillo": sum(1 for i in indicators if i["semaforo"] == "amarillo"),
            "rojo":     sum(1 for i in indicators if i["semaforo"] == "rojo"),
        },
        "ratios": ratios,
        "raw": roe_data["raw"],
        "periodos": req.periodos,
        "scope": roe_data["scope"],
        "patrimonio_negativo": roe_data.get("patrimonio_negativo", False),
    }


# ── Evolución Temporal ROE ─────────────────────────────────────────────────

class TemporalRoeRequest(BaseModel):
    periodos: list
    codigoEntidad: Optional[str] = ""
    codigoTipoEntidad: Optional[str] = ""


@app.post("/api/temporal-roe")
def get_temporal_roe(req: TemporalRoeRequest):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from datetime import date

    today_str = date.today().strftime("%Y%m%d")

    def fetch_one(periodo):
        y, m = periodo[:4], periodo[4:6]
        # Descartar períodos futuros sin llamar a la API externa
        if periodo > today_str:
            return {"periodo": periodo, "label": y, "ratios": None, "raw": None, "error": "periodo futuro"}
        try:
            data = get_roe_tree(RoeRequest(
                periodos=periodo,
                codigoEntidad=req.codigoEntidad,
                codigoTipoEntidad=req.codigoTipoEntidad,
            ))
            return {"periodo": periodo, "label": y, "ratios": data["ratios"], "raw": data["raw"], "error": None}
        except Exception as e:
            return {"periodo": periodo, "label": y, "ratios": None, "raw": None, "error": str(e)}

    results = []
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(req.periodos)))) as executor:
        futures = {executor.submit(fetch_one, p): p for p in req.periodos}
        for future in as_completed(futures):
            results.append(future.result())

    results.sort(key=lambda x: x["periodo"])
    return {"series": results, "total": len(results)}


# ── Ranking Eficiencia Operativa (todas las entidades) ─────────────────────

class EfficiencyRequest(BaseModel):
    periodos: str


@app.post("/api/efficiency-ranking")
def get_efficiency_ranking(req: EfficiencyRequest):
    from collections import defaultdict

    res_url = API_BASE + "ReportesFinancieraContable/MAPI/ReporteEstadoResultadosAnalisisFinancieroEntidad"
    res_p   = {"parametrosEntidad": {"codigoEntidad": "", "periodos": req.periodos, "codigoCuenta": ""}}

    res_data = _call_api(res_url, res_p)

    entity_res  = defaultdict(dict)
    entity_info = {}

    for row in res_data.get("listaEstadoResultadosAnalisisFinancieroEntidad", []):
        eid = row["codigoEntidad"]
        entity_res[eid][int(row["cuentaIASEF"])] = row["saldoIASEF"]
        if eid not in entity_info:
            nombre = row["nombreEntidad"]
            entity_info[eid] = nombre.split(" - ", 1)[1].strip() if " - " in nombre else nombre.strip()

    entities = []
    for eid, res in entity_res.items():
        gastos_admin       = res.get(32000)
        resultado_op_bruto = res.get(31000)
        resultado_interm   = res.get(31300)
        gastos_personal    = res.get(32100)
        gastos_generales   = res.get(32200)

        if resultado_op_bruto and resultado_op_bruto != 0:
            eficiencia = (gastos_admin / resultado_op_bruto) * 100 if gastos_admin is not None else None
        else:
            eficiencia = None

        entities.append({
            "entity_id":   eid,
            "entity_name": entity_info.get(eid, eid),
            "ratios": {"eficiencia": eficiencia},
            "raw": {
                "gastos_admin":       gastos_admin,
                "resultado_op_bruto": resultado_op_bruto,
                "resultado_interm":   resultado_interm,
                "gastos_personal":    gastos_personal,
                "gastos_generales":   gastos_generales,
            },
        })

    return {"entities": entities, "total": len(entities), "periodos": req.periodos}


# Servir el frontend React (debe ir al final, después de todas las rutas API)
_STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")

if os.path.exists(_STATIC_DIR):
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="frontend")
else:
    @app.get("/")
    def root():
        return {"status": "API running", "docs": "/docs"}

