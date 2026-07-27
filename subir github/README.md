# Índices — demo pública

Demo abierta al público de los **índices financieros de los bancos de Costa Rica**
(ROE, ROA, apalancamiento y eficiencia operativa), construida con los datos
públicos que las entidades reportan a la **SUGEF**.

Es una versión recortada y endurecida del proyecto base `proyecto-sugef`:
solo la sección de índices (antes "Árbol ROE"), solo bancos, e interfaz
simplificada para público general.

## Arquitectura y seguridad

**El sitio es 100 % estático.** No hay backend, ni base de datos, ni API keys,
ni credenciales de ningún tipo:

- Los datos se pre-procesan **una única vez** con `scripts/snapshot.py`
  (consulta el backend local del proyecto base) y quedan embebidos como JSON
  (`src/data/snapshot.json`). El sitio publicado nunca se conecta a nada.
- Sin variables de entorno: no existe `.env` y `.gitignore` lo bloquea por si acaso.
- Sin entradas de usuario libres (solo selects/botones) → sin superficie de
  inyección; no se usa `dangerouslySetInnerHTML`.
- `vercel.json` añade encabezados de seguridad: CSP estricta, `X-Frame-Options:
  DENY`, `nosniff`, `Referrer-Policy: no-referrer`, HSTS y `Permissions-Policy`.
- Build sin sourcemaps.
- Solo se publican los ratios que la demo muestra y tres montos agregados
  (utilidad, activos, patrimonio) — todos datos públicos de SUGEF.

Diferencias de seguridad frente al proyecto base: el base necesita un backend
FastAPI con conexión a Postgres/Supabase (credencial en `.env` local) y expone
endpoints de sincronización sin autenticación (`/api/sync/*`). Nada de eso
existe en esta demo.

## Desarrollo

```bash
npm install
npm run dev        # http://localhost:5180
npm run build      # produce dist/ (estático, listo para publicar)
```

## Actualizar los datos

1. Levantar el backend del proyecto base (`proyecto-sugef`):
   `python3 -m uvicorn api.index:app --port 8000` (con su `.env` local).
2. Ajustar la lista `PERIODOS` en `scripts/snapshot.py` si hace falta.
3. `python3 scripts/snapshot.py` — reescribe `src/data/snapshot.json`.
4. `npm run build` y volver a publicar.

## Notas metodológicas

- Los estados de resultados de SUGEF son **acumulados del año calendario** y así
  se muestran (sin anualizar): el ROE/ROA arranca cerca de 0 en enero y llega a
  su valor anual en diciembre. Para comparar bancos, usar siempre el mismo mes.
- El apalancamiento es una razón de saldos y la eficiencia operativa un cociente
  de flujos del mismo período — ambos estables mes a mes.
- Bancos con patrimonio negativo se excluyen del ranking (el ROE pierde sentido).
- SUGEF publica con rezago ~1.5 meses; el corte es el último mes confiable.
