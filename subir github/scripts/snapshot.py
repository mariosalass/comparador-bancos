#!/usr/bin/env python3
"""
Genera el snapshot de datos para la demo "Índices".

Consulta el backend LOCAL del proyecto base (http://127.0.0.1:8000) — que debe
estar corriendo — y guarda un JSON estático con los índices financieros de los
BANCOS del sistema financiero costarricense para los últimos 12 meses.

La demo pública NO tiene backend ni credenciales: solo lee este JSON.
Datos de origen: SUGEF (información pública).

Uso:
    python3 scripts/snapshot.py
"""
import json
import sys
import time
import urllib.request
from datetime import date, timezone, datetime
from pathlib import Path

BACKEND = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parent.parent / "src" / "data" / "snapshot.json"

# Últimos 12 meses confiables (rezago SUGEF ~1.5 meses; corte: mayo 2026)
PERIODOS = [
    "20250630", "20250731", "20250831", "20250930", "20251031", "20251130",
    "20251231", "20260131", "20260228", "20260331", "20260430", "20260531",
]

# Solo los ratios que muestra la demo (evita publicar más de lo necesario)
RATIOS_DEMO = [
    "roe", "roa", "equity_multiplier", "asset_utilization",
    "expense_ratio", "interest_expense_ratio", "noninterest_expense_ratio",
    "gastos_personal_ratio", "provisions_ratio", "tax_ratio",
    "interest_income_ratio", "noninterest_income_ratio",
]
# Montos absolutos mínimos para dar contexto (públicos en SUGEF)
RAW_DEMO = ["net_income", "total_assets", "total_equity", "total_revenue"]


def get_json(url, payload=None, timeout=300):
    if payload is not None:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
    else:
        req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    # Todos los bancos del sistema (cualquier sector que empiece con "Bancos"),
    # excluyendo financieras, cooperativas, mutuales y casas de cambio.
    ents = get_json(f"{BACKEND}/api/entidades")
    bancos = [e for e in ents if e["sector"].startswith("Bancos")]
    codigos = [b["codigo"] for b in bancos]
    print(f"Bancos: {len(bancos)}")

    datos = {}
    for i, periodo in enumerate(PERIODOS, 1):
        t0 = time.time()
        for intento in range(3):
            try:
                resp = get_json(f"{BACKEND}/api/roe-compare",
                                {"periodos": periodo, "codigosEntidad": codigos})
                break
            except Exception as exc:  # noqa: BLE001 - reintento simple
                print(f"  intento {intento+1} falló: {exc}", file=sys.stderr)
                time.sleep(5)
        else:
            print(f"PERIODO {periodo} FALLÓ tras 3 intentos", file=sys.stderr)
            continue

        por_banco = {}
        for ent in resp.get("entities", []):
            por_banco[ent["entity_id"]] = {
                "ratios": {k: ent["ratios"].get(k) for k in RATIOS_DEMO},
                "raw": {k: ent["raw"].get(k) for k in RAW_DEMO},
                "patrimonio_negativo": ent.get("patrimonio_negativo", False),
                "datos_incompletos": ent.get("datos_incompletos", False),
            }

        datos[periodo] = por_banco
        print(f"[{i}/{len(PERIODOS)}] {periodo}: {len(por_banco)} bancos "
              f"({time.time()-t0:.0f}s)")

    snapshot = {
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fuente": "SUGEF — Superintendencia General de Entidades Financieras (datos públicos)",
        "corte": PERIODOS[-1],
        "bancos": bancos,
        "periodos": PERIODOS,
        "datos": datos,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    print(f"\nSnapshot escrito: {OUT} ({OUT.stat().st_size/1024:.0f} KB)")


if __name__ == "__main__":
    main()
