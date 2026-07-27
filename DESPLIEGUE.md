# Guía de despliegue y seguridad

Instrucciones para quien despliegue este proyecto en producción.
El deployment actual en Vercel es solo demostrativo.

## Variables de entorno requeridas

| Variable | Qué es | Obligatoria |
|---|---|---|
| `DATABASE_URL` | Connection string de Postgres/Supabase. **Generar credenciales propias** — no reutilizar las del entorno de demostración. | Sí |
| `CRON_SECRET` | Clave que protege los endpoints de sincronización (`/api/sync/run`, `/api/sync/start`). Generar con `openssl rand -hex 32`. Vercel la envía automáticamente en las invocaciones de Cron Jobs; sin ella configurada, esos endpoints quedan **abiertos al público** (cualquiera puede disparar la sincronización completa). | Sí, en producción |
| `ALLOWED_ORIGINS` | Lista separada por comas de los dominios autorizados a consumir la API desde el navegador (CORS). Sin ella, el default es `*` (cualquier sitio web puede usar la API como backend propio). Ej: `https://midominio.com` | Recomendada |

## Checklist de seguridad antes de publicar

- [ ] `DATABASE_URL` con credenciales **nuevas** (no las de la demo).
- [ ] `CRON_SECRET` configurada en Vercel → el candado de `/api/sync/*` se
      activa solo (el código ya lo implementa; ver `_verificar_cron_secret`
      en `api/index.py`).
- [ ] `ALLOWED_ORIGINS` fijada al dominio real del frontend.
- [ ] `.env` jamás se commitea (ya está en `.gitignore`).
- [ ] Si se comparte este repositorio con su historia git: la historia
      **local** contiene una credencial vieja de base de datos en commits
      antiguos de `actualizar_datos.py` (nunca fue pusheada a GitHub).
      Antes de compartir el repo completo: rotar esa credencial en Supabase
      o limpiar la historia (`git filter-repo`).

## Sincronización de datos

- Cron mensual: día 5 a las 14:00 UTC → `GET /api/sync/run` (ver `vercel.json`).
- Manual: `POST /api/sync/start` (misma protección de `CRON_SECRET`).
- Estado: `GET /api/sync/status` (público, solo informativo).

## Demo pública relacionada

Existe una demo estática independiente (`proyecto-sugef-demo`) que no
requiere backend ni credenciales: los datos se pre-generan con
`scripts/snapshot.py` contra este backend corriendo en local.
