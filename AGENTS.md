# Agent Guidelines

## Production Bar: Big-Firm Product Engineering (1M Users)

- **Design and build everything to production, product-company standards assuming 1 million users.**
- Whether writing frontend code, tests, docs, or reviewing architecture/contracts, default to patterns big firms actually ship (e.g., stale-while-revalidate caching, atomic operations, bounded queries, fail-open/fail-closed boundaries, zero wasted round-trips) — don't start with throwaway shortcuts unless explicitly asked.

## How to work on this repo

- **Backend code is written by the user.** This project is for learning backend engineering — do **not** implement or edit backend code unless the user explicitly asks you to.
- **Give contracts, not step-by-step backend instructions.** For each feature or endpoint, tell the user only:
  - Route & HTTP method (`routes.*`)
  - Auth requirement (who can call it)
  - What the frontend **sends** (request JSON/query shape)
  - What the frontend **expects back** (response JSON shape & error status codes)
- **Follow the user's naming conventions** already in the codebase (e.g. `AvatarNS`, `AvatarTypes`, `preview_avatar_max_bytes`, `Require_User`, `Require_Admin`).
- **Keep edits scoped.** Don't rename, refactor, or fix unrelated things unless asked.
- **Docs live in `docs/`** (`decisions.md` for architecture/product decisions and status; `schema-v1-identity.md` for DB schema). Keep agent workflow preferences here in `AGENTS.md`.

## Architecture Review & Production Checklist (Do Not Delete)

**Do not delete this section.**

### Pros of the current code (already big-firm ready)
- **Stateless API:** Sessions live in Postgres + fail-open Redis cache → scales horizontally across replicas.
- **Atomic operations:** Redis pipelines, `MGET`, `INCR` + `EXPIRE ... NX`, `DELETE ... RETURNING`.
- **Async work separated:** `jobs/worker.py` with `SKIP LOCKED`, exponential backoff, jitter, DLQ, and idempotency keys.
- **Direct-to-object-storage uploads:** Presigned `PUT`/`GET`, `HEAD` verification, client-side `256×256` WebP previews — zero image bytes through FastAPI.
- **Security & ops basics:** Argon2, hashed tokens, `HttpOnly` cookies, `Require_User`/`Require_Admin`, org scoping, Alembic migrations, centralized `config.py`, 4 Golden Signals + Prometheus `/metrics` endpoint.

### When going to production (normal scale-up, not a rewrite)
1. **Infra placement:** Co-locate API, Postgres, and Redis in the **same cloud region** with always-on Neon + pooled URL (`-pooler`).
2. **Multiple workers / replicas:** Run behind a load balancer; scrape `/metrics` into Prometheus + Grafana instead of relying on a single worker's RAM.
3. **Pagination on lists:** Add `limit`/cursor pagination to `GET /list-employees` (and future list endpoints) before large enterprise orgs grow past hundreds of rows.
4. **Real email provider & prod settings:** Plug in a real email provider (Resend/SES/SMTP) in `jobs/worker.py` and run with `APP_ENV=production` (`secure=True` cookies).
5. **High concurrency tuning:** Sync endpoints use FastAPI's threadpool (~40 threads/worker) — scale out with more replicas, or move hot paths to async DB/Redis only if metrics show thread saturation.

## Next Task

- **Tasks & Timesheets — design and discussion first.** Do **not** jump straight into code or contracts; start with a full **blueprint and system design architecture** discussion (tables, relationships, edge cases, scaling, approval workflow, indexes, and state transitions) with the user first.
