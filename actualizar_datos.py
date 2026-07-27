#!/usr/bin/env python3
"""
actualizar_datos.py — Descarga los datos nuevos de SUGEF y los sube a Supabase.
Correr una vez por mes, idealmente los primeros días del mes.

Uso:
    export DATABASE_URL="postgresql://..."   # connection string de Supabase
    python actualizar_datos.py

(También se puede definir DATABASE_URL en un archivo .env junto a este script.)
"""
import os
import sys
import subprocess
from pathlib import Path

BASE = Path(__file__).parent

# DATABASE_URL viene del ambiente o de un .env local (nunca hardcodeada).
def _load_dotenv(path):
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except FileNotFoundError:
        pass

_load_dotenv(BASE / ".env")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    print("✗ Falta DATABASE_URL. Definila en el ambiente o en un archivo .env:")
    print('  export DATABASE_URL="postgresql://usuario:password@host:6543/postgres"')
    sys.exit(1)

print("=" * 55)
print("  SUGEF Dashboard — Actualización Mensual")
print("=" * 55)

# ── Paso 1: Descargar datos nuevos de SUGEF a SQLite local ────
print("\n📥 Paso 1: Descargando datos nuevos de SUGEF...")
result = subprocess.run(
    [sys.executable, str(BASE / "sync_mensual.py")],
    capture_output=False,
)
if result.returncode != 0:
    print("\n⚠ Hubo errores en la descarga, pero se continúa con la migración.")

# ── Paso 2: Migrar datos nuevos a Supabase ─────────────────────
print("\n☁️  Paso 2: Subiendo datos nuevos a Supabase...")
env = os.environ.copy()
env["DATABASE_URL"] = DATABASE_URL
result = subprocess.run(
    [sys.executable, str(BASE / "migrar_a_supabase.py")],
    env=env,
    capture_output=False,
)

print("\n✅ Proceso completo.")
print("   El sitio en https://sugef.vercel.app ya tiene los datos más recientes.")
