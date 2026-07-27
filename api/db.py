"""
db.py — Capa de caché de dos modos:
  - LOCAL:       SQLite  (cuando DATABASE_URL no está definida)
  - PRODUCCIÓN:  Supabase PostgreSQL (cuando DATABASE_URL está definida)
"""
import json
import os
import time
from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL")  # seteada en Vercel, vacía en local

# ── PostgreSQL (Supabase) ──────────────────────────────────────────────────

def _pg_conn():
    import psycopg2
    return psycopg2.connect(DATABASE_URL, connect_timeout=5)


def _pg_init():
    try:
        c = _pg_conn()
        cur = c.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS api_cache (
                key         TEXT PRIMARY KEY,
                url         TEXT NOT NULL,
                params_json TEXT NOT NULL,
                data_json   TEXT NOT NULL,
                fetched_at  DOUBLE PRECISION NOT NULL
            );
        """)
        c.commit()
        cur.close()
        c.close()
    except Exception:
        pass


def _pg_get(key: str):
    try:
        c = _pg_conn()
        cur = c.cursor()
        cur.execute("SELECT data_json FROM api_cache WHERE key = %s", (key,))
        row = cur.fetchone()
        cur.close()
        c.close()
        return json.loads(row[0]) if row else None
    except Exception:
        return None


def _pg_set(key: str, url: str, params: dict, data: dict):
    try:
        c = _pg_conn()
        cur = c.cursor()
        cur.execute("""
            INSERT INTO api_cache (key, url, params_json, data_json, fetched_at)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (key) DO UPDATE SET
                data_json  = EXCLUDED.data_json,
                fetched_at = EXCLUDED.fetched_at
        """, (key, url, json.dumps(params, sort_keys=True), json.dumps(data), time.time()))
        c.commit()
        cur.close()
        c.close()
    except Exception:
        pass


def _pg_stats() -> dict:
    try:
        c = _pg_conn()
        cur = c.cursor()
        cur.execute("SELECT COUNT(*) FROM api_cache")
        cached = cur.fetchone()[0]
        cur.close()
        c.close()
        return {"cached_entries": cached, "synced_ok": cached, "sync_errors": 0, "last_sync": None}
    except Exception:
        return {"cached_entries": 0, "synced_ok": 0, "sync_errors": 0, "last_sync": None}


# ── SQLite (local) ─────────────────────────────────────────────────────────

import sqlite3

DB_PATH = Path(__file__).parent.parent / "data" / "sugef.db"


def _sqlite_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    return c


def _sqlite_init():
    try:
        c = _sqlite_conn()
        c.executescript("""
            CREATE TABLE IF NOT EXISTS api_cache (
                key         TEXT PRIMARY KEY,
                url         TEXT NOT NULL,
                params_json TEXT NOT NULL,
                data_json   TEXT NOT NULL,
                fetched_at  REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sync_log (
                report_type TEXT NOT NULL,
                periodo     TEXT NOT NULL,
                status      TEXT NOT NULL,
                error_msg   TEXT,
                synced_at   REAL NOT NULL,
                PRIMARY KEY (report_type, periodo)
            );
        """)
        c.commit()
        c.close()
    except Exception:
        pass


def _sqlite_get(key: str):
    try:
        c = _sqlite_conn()
        try:
            row = c.execute("SELECT data_json FROM api_cache WHERE key = ?", (key,)).fetchone()
            return json.loads(row[0]) if row else None
        finally:
            c.close()
    except Exception:
        return None


def _sqlite_set(key: str, url: str, params: dict, data: dict):
    try:
        c = _sqlite_conn()
        try:
            c.execute(
                "INSERT OR REPLACE INTO api_cache "
                "(key, url, params_json, data_json, fetched_at) VALUES (?, ?, ?, ?, ?)",
                (key, url, json.dumps(params, sort_keys=True), json.dumps(data), time.time()),
            )
            c.commit()
        finally:
            c.close()
    except Exception:
        pass


def _sqlite_stats() -> dict:
    try:
        c = _sqlite_conn()
        try:
            cached  = c.execute("SELECT COUNT(*) FROM api_cache").fetchone()[0]
            ok      = c.execute("SELECT COUNT(*) FROM sync_log WHERE status='ok'").fetchone()[0]
            errors  = c.execute("SELECT COUNT(*) FROM sync_log WHERE status='error'").fetchone()[0]
            last_ts = c.execute("SELECT MAX(synced_at) FROM sync_log").fetchone()[0]
            last    = time.strftime("%Y-%m-%d %H:%M", time.localtime(last_ts)) if last_ts else None
            return {"cached_entries": cached, "synced_ok": ok, "sync_errors": errors, "last_sync": last}
        finally:
            c.close()
    except Exception:
        return {"cached_entries": 0, "synced_ok": 0, "sync_errors": 0, "last_sync": None}


# ── API pública (elige el backend según DATABASE_URL) ─────────────────────

def init_db():
    if DATABASE_URL:
        _pg_init()
    else:
        _sqlite_init()


def db_get(key: str):
    if DATABASE_URL:
        return _pg_get(key)
    return _sqlite_get(key)


def db_set(key: str, url: str, params: dict, data: dict):
    if DATABASE_URL:
        _pg_set(key, url, params, data)
    else:
        _sqlite_set(key, url, params, data)


def sync_stats() -> dict:
    if DATABASE_URL:
        return _pg_stats()
    return _sqlite_stats()


def log_sync(report_type: str, periodo: str, status: str, error_msg: str = None):
    if DATABASE_URL:
        return  # sync_log solo se usa en local con el script sync_mensual.py
    try:
        c = _sqlite_conn()
        try:
            c.execute(
                "INSERT OR REPLACE INTO sync_log "
                "(report_type, periodo, status, error_msg, synced_at) VALUES (?, ?, ?, ?, ?)",
                (report_type, periodo, status, error_msg, time.time()),
            )
            c.commit()
        finally:
            c.close()
    except Exception:
        pass


def get_synced(report_type: str) -> set:
    if DATABASE_URL:
        return set()
    try:
        c = _sqlite_conn()
        try:
            rows = c.execute(
                "SELECT periodo FROM sync_log WHERE report_type = ? AND status = 'ok'",
                (report_type,),
            ).fetchall()
            return {r[0] for r in rows}
        finally:
            c.close()
    except Exception:
        return set()
