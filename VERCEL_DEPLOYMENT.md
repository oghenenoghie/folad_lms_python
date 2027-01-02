# Deploying the Django API on Vercel

The Vercel project is `folad-lms-python`, with **Root Directory** set to `backend`. Vercel builds
it from `backend/vercel.json`.

## What happens on a deploy

1. Vercel installs the locked dependencies (`uv.lock`, Python 3.12).
2. `backend/vercel_build.py` checks the production settings and stops if any are missing or unsafe.
3. It builds the CSS, then, **on production only**, applies pending migrations.
4. Vercel runs `collectstatic` and serves the API through `config/wsgi.py`.

Preview builds never migrate.

## Environment variables (Production only)

| Variable | Value |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.prod` |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_ALLOWED_HOSTS` | `folad-lms-python.vercel.app` (add any custom domain, comma-separated) |
| `DJANGO_SECRET_KEY` | Private, at least 32 characters. Never the value in `.env.example` |
| `DATABASE_URL` | Neon **direct** address, `sms_app` role |
| `MIGRATE_DATABASE_URL` | Neon **direct** address, `neondb_owner` role. Used only by the build |
| `REDIS_URL` | A hosted Redis. Login needs it |
| `FRONTEND_URL` | The public address of the frontend. Report card QR codes open it |
| `INVOICE_VERIFY_KEY` | Set once and never change it, or printed invoice QR codes stop working |
| `STORAGE_*` | See `RAILWAY_DEPLOYMENT.md`. Without them, uploads fail |

Do not give previews these values, or a preview would work on real school records.

## Why WSGI, and no kept-open connections

Tenant isolation uses settings on the PostgreSQL session. WSGI gives each request its own thread
and connection, and `DB_CONN_MAX_AGE` defaults to 0 on Vercel, so no tenant setting can carry over.
Do not set `ASGI_APPLICATION`: Vercel would switch to ASGI when it finds it.

## Not running on Vercel yet

There is no Celery worker or Beat. Anything that queues a task is accepted but never finishes:
receipt and report card PDFs, bulk exports, requested reports and CBT question import jobs.
Run `railway.worker.toml` and `railway.beat.toml` elsewhere against the same `REDIS_URL`, or move
these tasks to Vercel Queues.

## Check it

`GET /api/v1/ready` returns 200 when the database and Redis both answer.
