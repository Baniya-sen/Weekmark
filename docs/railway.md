# Railway Deployment Reference

- **Live URL:** `https://weekmark-production.up.railway.app/`
- **Region:** Southeast Asia (Singapore / `ap-southeast-1`)
- **Environment:** `production`
- **Builder:** `Dockerfile` (multi-stage build: `node:20-slim` builds `frontend/dist`, `python:3.12-slim` runs the app; excludes defined in `.dockerignore`)

## Services

| Service | Purpose | Start Command | Public Domain |
|---|---|---|---|
| `weekmark` | FastAPI API + built React frontend | `Dockerfile` default (`alembic upgrade head && uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}`) | `https://weekmark-production.up.railway.app/` (port `8000`) |
| `email-worker` | Postgres email queue worker | `python -m jobs.worker` | None |
| `Postgres` | Primary database (single node, no HA) | Managed | Private only |
| `Redis` | Session cache & rate limits (single node, no HA) | Managed | Private only |

Object storage stays on **Neon Object Storage** (external S3-compatible bucket). Default Neon CORS allows `*`; restrict via `put_bucket_cors` when locking down production origins.

## Environment Variables

### `weekmark`

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `APP_BASE_URL` | `https://${{RAILWAY_PUBLIC_DOMAIN}}` |
| `DATABASE_URL` | `postgresql+psycopg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}` |
| `REDIS_DATABASE` | `${{Redis.REDIS_URL}}` |
| `AWS_ENDPOINT_URL_S3` | From Neon Storage credentials (no quotes) |
| `AWS_ACCESS_KEY_ID` | From Neon Storage credentials (no quotes) |
| `AWS_SECRET_ACCESS_KEY` | From Neon Storage credentials (no quotes) |
| `AWS_REGION` | From Neon Storage credentials (no quotes) |
| `S3_BUCKET` | From Neon Storage credentials (no quotes) |
| `TOTP_SECRET` | Optional Base32 secret for temporary TOTP verification (no quotes) |

### `email-worker`

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `APP_BASE_URL` | `https://${{weekmark.RAILWAY_PUBLIC_DOMAIN}}` |
| `DATABASE_URL` | `postgresql+psycopg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}` |
| `REDIS_DATABASE` | `${{Redis.REDIS_URL}}` |
| `AWS_ENDPOINT_URL_S3` | `${{weekmark.AWS_ENDPOINT_URL_S3}}` |
| `AWS_ACCESS_KEY_ID` | `${{weekmark.AWS_ACCESS_KEY_ID}}` |
| `AWS_SECRET_ACCESS_KEY` | `${{weekmark.AWS_SECRET_ACCESS_KEY}}` |
| `AWS_REGION` | `${{weekmark.AWS_REGION}}` |
| `S3_BUCKET` | `${{weekmark.S3_BUCKET}}` |

## Setup Done

1. Created Railway project (`production`), added `Postgres`, `Redis`, `weekmark`, and `email-worker` in **Southeast Asia (Singapore)** (HA disabled).
2. Set Builder to **`Dockerfile`** on `weekmark` and `email-worker`.
3. Generated public domain on `weekmark` (port `8000`).
4. Overrode Start Command on `email-worker` to `python -m jobs.worker`.
5. Configured variables above using private Railway references (`postgresql+psycopg://` for `psycopg` v3).
6. Deployed both services via Railway CLI (`railway up`).

## CLI Commands

```powershell
# Check login / linked project & service
railway whoami
railway status

# Link this folder to the Railway project
railway link

# Deploy web app (runs alembic upgrade head before uvicorn)
railway up --service weekmark

# Deploy email worker
railway up --service email-worker

# Stream logs
railway logs --service weekmark
railway logs --service email-worker

# Stop latest deployment of a single service (keeps service, vars, volume)
railway down --service email-worker

# Stop all services (stops RAM/CPU billing; idle volumes still bill minimally)
railway down --service weekmark
railway down --service email-worker
railway down --service Postgres
railway down --service Redis

# Bring services back up without rebuilding/uploading code
# (do NOT run `railway up` on Postgres or Redis)
railway redeploy --service Postgres
railway redeploy --service Redis
railway redeploy --service weekmark
railway redeploy --service email-worker
```

Deploy order when schema/config changes affect both: `weekmark` first, then `email-worker`.

To save credits automatically when idle instead of manually stopping/starting, enable **Serverless (App Sleeping)** on `weekmark` (**Settings → Deploy**).
