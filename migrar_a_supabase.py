#!/usr/bin/env python3
"""
migrar_a_supabase.py — Copia la caché local (SQLite) a Supabase (PostgreSQL).

Uso:
    export DATABASE_URL="postgresql://postgres.[proyecto]:[password]@aws-0-us-east-1.pooler.supabase.com:6543/postgres"
    python migrar_a_supabase.py
"""
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    print("ERROR: Define DATABASE_URL antes de correr este script.")
    print("  export DATABASE_URL='postgresql://...'")
    sys.exit(1)

try:
    import psycopg2
    import psycopg2.extras
except ImportError:
    print("Instalando psycopg2-binary...")
    os.system("pip install psycopg2-binary -q")
    import psycopg2
    import psycopg2.extras

DB_PATH = Path(__file__).parent / "data" / "sugef.db"
if not DB_PATH.exists():
    print(f"ERROR: No se encontró {DB_PATH}")
    sys.exit(1)

print("=" * 55)
print("  Migración SQLite → Supabase PostgreSQL")
print("=" * 55)

# ── Leer SQLite ────────────────────────────────────────────────────────────
print("\n1. Leyendo datos de SQLite...")
sqlite_conn = sqlite3.connect(str(DB_PATH))
rows = sqlite_conn.execute(
    "SELECT key, url, params_json, data_json, fetched_at FROM api_cache"
).fetchall()
sqlite_conn.close()
print(f"   {len(rows):,} entradas encontradas")

# ── Crear tabla en Supabase ────────────────────────────────────────────────
print("\n2. Conectando a Supabase...")
pg = psycopg2.connect(DATABASE_URL, connect_timeout=10)
cur = pg.cursor()

cur.execute("""
    CREATE TABLE IF NOT EXISTS api_cache (
        key         TEXT PRIMARY KEY,
        url         TEXT NOT NULL,
        params_json TEXT NOT NULL,
        data_json   TEXT NOT NULL,
        fetched_at  DOUBLE PRECISION NOT NULL
    );
""")
pg.commit()
print("   Tabla api_cache lista")

# ── Migrar en lotes ────────────────────────────────────────────────────────
print(f"\n3. Migrando {len(rows):,} registros en lotes de 50...")
BATCH = 50
ok = 0
errores = 0

for i in range(0, len(rows), BATCH):
    lote = rows[i:i + BATCH]
    try:
        psycopg2.extras.execute_values(
            cur,
            """
            INSERT INTO api_cache (key, url, params_json, data_json, fetched_at)
            VALUES %s
            ON CONFLICT (key) DO UPDATE SET
                data_json  = EXCLUDED.data_json,
                fetched_at = EXCLUDED.fetched_at
            """,
            lote,
            template="(%s, %s, %s, %s, %s)",
        )
        pg.commit()
        ok += len(lote)
        pct = round(ok / len(rows) * 100)
        print(f"   [{pct:3d}%] {ok:,}/{len(rows):,} registros migrados", end="\r")
    except Exception as e:
        pg.rollback()
        errores += len(lote)
        print(f"\n   ERROR en lote {i//BATCH + 1}: {e}")

print()

# ── Verificación ───────────────────────────────────────────────────────────
cur.execute("SELECT COUNT(*) FROM api_cache")
total_pg = cur.fetchone()[0]
cur.close()
pg.close()

print(f"\n{'─'*55}")
print(f"  Migrados: {ok:,}  |  Errores: {errores}  |  Total en Supabase: {total_pg:,}")
print(f"{'─'*55}\n")

if total_pg == len(rows):
    print("✓ Migración completa. Ahora configurá en Vercel:")
    print("  vercel env add DATABASE_URL")
    print("  (pegá la DATABASE_URL del pooler de Supabase)")
else:
    print(f"⚠ Solo se migraron {total_pg}/{len(rows)} registros. Revisá los errores arriba.")
