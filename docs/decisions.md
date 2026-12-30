# Decisions

Short log of what we chose and why.

## 2026-12-23 — v1 scope

**Decision:** No HR, no freelancing. Person and employee are the same record. An employee belongs to one organization at
a time, and can join another org later.

**Why:** First version should be a working login and org model. Many organizations still exist in the product.

## 2026-12-23 — roles and approval

**Decision:** Roles are employee, manager, and admin. Manager is the approver role. PM and RM are labels only. Each
person has one manager above them. That manager approves. A manager may assign the approval to their own manager. Admin
has no one above them. Admin timesheets are optional.

**Why:** Keep approval simple: one person above, with a one-step handoff.

## 2026-12-23 — organizations and email

**Decision:** Only a custom company domain can register an organization. The first signup email, such as `a@acme.com`,
locks `acme.com`. Public emails such as `gmail.com` cannot create an org. They can be employee emails. Employees do not
self-register. The org adds them. The org table maps organization to employees. Login email identifies the person; the
employee row identifies the org.

**Why:** One company domain, one org. People can still use a personal email as employees.

## 2026-12-23 — invite and first login

**Decision:** Admin adds an account by email. The user sets their password on first login. They must do that within the
invite window. If they miss it, the admin must add them again.

**Why:** The admin should not know the employee password.

**Updated 2026-12-23:** First login uses email verification. The user proves they own the inbox, then sets the password.

**Why:** Standard invite flow. Admin never knows the password. A stranger who only knows the email cannot claim the
account.

## 2026-12-23 — session

**Decision:** v1 uses a server session. No token.

**Why:** One login proof. Logout and a stolen session can be ended by deleting the server record.

## 2026-12-23 — leaving and delete

**Decision:** A user can delete their own account. An org marks the employee deleted, because that person no longer
belongs to the org. Delete uses a confirm/verify step.

**Why:** User exit and org removal are different actions.

**Later:** Timesheet history after delete can wait until reports. v1 can mark the employee deleted.

## 2026-12-23 — v1 identity schema locked

**Decision:** Core identity and onboarding tables are `organizations`, `employees`, `email_verifications`, `email_jobs`,
and (planned) `sessions`. Details in `docs/schema-v1-identity.md`.

**Why:** Org, person, login session, email verification, and async email delivery are separate facts. Tasks wait until
login works.

## 2026-12-24 — async email queue and polymorphic verifications

**Decision:** Email sending goes through an `email_jobs` table in Postgres polled by `jobs/worker.py`
(`FOR UPDATE SKIP LOCKED`, max 3 attempts, 5-minute claim timeout). `email_verifications` uses `(purpose, subject_id)`
instead of an `employee_id` FK.

**Why:** Keeps HTTP handlers fast and transactional, and lets `verify_org` and `invite_emp` tokens share one
verification table.

## 2026-12-24 — React + Vite frontend served by Python routes

**Decision:** Frontend is built with React + Vite in `frontend/` (`frontend/dist/`), while FastAPI explicitly defines
all page routes (`/`, `/signin`, `/signup`, `/auth/account/first-sign-in/`, `/auth/account/set-password/`) and serves
`frontend/dist/index.html` + `/assets`.

**Why:** Single server (`uvicorn app:app --reload` on `:8000`) during development, and Python retains full control over
which routes exist and server-side redirects.

## 2026-12-26 — Weekmark rename, Postgres + Redis sessions, and rate limiting

**Decision:** Renamed the app to **Weekmark**. Implemented `user_session` in Postgres backed by a fail-open Redis cache
(`redis_client.Cache`) storing `session:{token_hash}` (including internal `emp_id` and `org_id` via `SessionUser`) and
`user_sessions:{emp_id}` for instant revocation.

**Why:** Fast `<1ms` auth checks on `/`, `/signin`, `/account/me`, and future org-scoped routes while keeping Postgres
as the source of truth if Redis is unavailable.

**Decision:** Added Redis `nx=True` 60-second cooldowns on `request-code` (`cooldown:code:{kind}:{subject_id}`) and
Redis `INCR`+`EXPIRE` rate limits on `login` (`30/min` per IP, `5/5min` per lowercased email → `429`).

**Why:** Prevents double-click duplicate emails and stops brute-force/bot floods before hitting Postgres or Argon2.

## 2026-12-27 — Admin-only resend, atomic Redis pipelines, and project direction

**Completed:**

- **Admin-only resend (`POST /auth/request-code`):** Protected with `Require_Admin` + same-org check (`404`
  unknown/cross-org, `400` active/deleted, `429` 6h cooldown).
- **`FirstSignInPage.jsx`:** Updated to match the actual onboarding flow — new employees enter the verification code
  already delivered by their invite email (`POST /auth/verify-code`) and proceed to `/auth/set-password?token=...` (if
  expired, they ask their org admin to resend).
- **Atomic Redis & fast logout:** `Cache.add_to_set`, `Cache.set_key_with_set_in_pipe`, and
  `Cache.delete_key_with_set_in_pipe` run paired Redis writes/deletes in a single `pipeline()`. `POST /auth/logout`
  deletes the cookie immediately and cleans up Postgres + Redis in `BackgroundTasks`.
- **Route config:** `RouteSettings.api_create_org` moved to `"/organization/create"` and `api_get_org` added at
  `"/organization"`; `Dashboard.jsx` **Organization** tab is wired to `api_get_org`.

**Canonical Onboarding & Invite Flow:**

1. Org admin registers (`POST /organization/create`) -> verifies org -> sets password -> logs in.
2. Admin invites an employee (`POST /employee/invite`) -> invite email with verification code is enqueued/sent
   immediately.
3. New employee visits `/auth/first-sign-in`, enters the code from their email (`POST /auth/verify-code`) -> redirected
   to `/auth/set-password?token=...` -> sets password and becomes `active`.
4. If the code expires or needs a resend, the employee asks their org admin; **only** an org admin (`Require_Admin`) can
   resend via `POST /auth/request-code` (subject to the 6h cooldown).

**Engineering Standards:**

- **Constants in `config.py`:** Centralize magic numbers and strings in `config.py` (`AppLimits`, `CacheSessionPrefix`,
  `EmpRole`, `EmpStatus`, `TokenPurpose`, `RouteSettings`), with all time durations unified in seconds (`*_sec`).
- **Atomic state & clean structure:** Use atomic DB transactions and Redis pipelines where paired state must stay in
  sync, with modular service/router separation.

## 2026-12-28 — `auth/dependencies.py`, `GET /organization`, and Neon Object Storage

**Completed:**

- **`auth/dependencies.py`:** Moved `get_optional_user`, `Current_User_Optional`, `check_user_admin`, and
  `Require_Admin` out of `auth/router.py` to prevent router-to-router circular imports.
- **`GET /organization` (`organizations/router.py`, `organizations/service.py`):** Protected with `Require_Admin`,
  returns `ResponseOrganization` for `admin.org_id`, raises `OrgDoesNotExists` (`404`) if missing.
- **Object Storage (`storage_client.py`):** Added `ObjectStorage` wrapping Neon's private S3-compatible bucket
  (`uploads`) with `s3v4`, `upload_to_storage` (presigned `PUT`), `get_from_storage` (presigned `GET`, fail-open),
  `delete_from_storage` (fail-open), and `verify_file_exists` (`head_object` checking `0 < size <= max_bytes` and
  `ContentType`, fail-closed). Configured via `Settings` + `AppLimits` in `config.py`. Verified offline
  (`tests/test_storage_client.py`, `35 passed`) and live against Neon Storage (`PUT 200`, `HEAD`, `GET 200`, `DELETE`).
- **Employee cards UI (`Dashboard.jsx`, `index.css`):** Enlarged employee cards (`min-height: 260px`, `84px` circular
  avatar), tightened card typography, fixed `initials()` to use first letter of first and last word (e.g. `AP`), and
  added `EmpAvatar` to render `emp.avatar_url` with automatic fallback to initials.

**Design Decisions:**

- **Avatar upload flow (private S3 bucket, no file bytes through FastAPI):**
    - Client resizes image via `<canvas>` to `256×256` WebP preview (`≤ 200 KB`) and uploads both **original**
      (`≤ 5 MB`) and **preview** directly to Neon Storage via 2 presigned `PUT` URLs under
      `avatars/{org_id}/{emp_id}/{uuid}/`.
    - Confirm endpoint verifies prefix ownership + `head_object` size/type on **both** keys before saving `avatar_key` /
      `preview_avatar_key` in Postgres, then best-effort deletes old keys after commit.
    - Cards display the **preview** URL (`avatar_url`); full original is loaded only when opened.
- **Employee self-service profile permissions:**
    - Employees can update their **own** non-admin fields (avatar, `label`, and similar personal info).
    - Protected fields (`name`, `email`, `role`, `status`, `org_id`, `manager_id`) remain admin-only / immutable by the
      employee.

## 2026-12-29 — Alembic migrations, `Require_User`, and avatar upload URL endpoint

**Completed:**

- **Alembic migrations:** Initialized Alembic with baseline migration (`f5126d3cc88a`) and added nullable `avatar_key`
  and `preview_avatar_key` columns to `employees` (`72b31835ff29`).
- **`auth/dependencies.py`:** Added `check_user` and `Require_User` (any authenticated user → `401` if unauthenticated).
  `check_user_admin` builds on `Require_User`.
- **`POST routes.api_avatar_upload_url` (`"/account/avatar/upload-url"`, `Require_User`):** Implemented by user in
  `employees/router.py`, `employees/service.py`, `employees/schema.py`, and `employees/exception.py` using `AvatarNS`,
  `AvatarTypes`, and `AppLimits.preview_avatar_max_bytes`.
- **`POST routes.api_avatar_confirm` (`"/account/avatar/confirm"`, `Require_User`):** Implemented by user — validates
  key
  format/UUID match, `org_id`/`emp_id` ownership (`403`), MIME reverse-lookup + `storage.verify_file_exists` on both
  objects (`400`), commits DB swap, then batch-deletes replaced old keys via `storage.delete_from_storage(*keys)`
  (`delete_objects`), returning `{ avatar_url }`.
- **`PATCH routes.api_update_profile` (`"/account/profile"`, `Require_User`):** Implemented by user — partial update via
  `model_dump(exclude_unset=True)` (`400` on empty `{}`, `404` if employee missing), returning updated
  `UpdateUserProfile`.
  Frontend **Profile** tab in `Dashboard.jsx` updated for all 6 self-service fields and rebuilt.
- **`GET /list-employees` (`Require_Admin`):** Implemented by user — populates fail-open presigned preview `avatar_url`
  on `ResponseEmployee` (defaults to `None` when unset or if signing fails).
- **Tests:** Updated `tests/test_storage_client.py` for batch `delete_objects`, added `tests/test_avatar_flow.py`
  covering happy path, edge cases for `upload-url` / `confirm`, and `GET /list-employees` `avatar_url` (including
  fail-open), updated `tests/test_employees.py` for required `phone_number` / `gender` and optional `dob` on invite, and
  added `tests/test_profile.py` covering partial `PATCH`, explicit `null`, empty `{}` `400`, protected fields,
  `max_length`/type `422`, `405`, and stale session `404`.
- **Employee profile schema (`employees/models.py`, `employees/schema.py`, `employees/service.py`, `Dashboard.jsx`):**
  Added 8 nullable columns to `Employees` (`phone_number`, `gender`, `dob`, `about`, `interests`, `marital_status`,
  `physically_handicapped`, `nationality`). `POST /employee/invite` accepts required `phone_number` (min `12`) and
  `gender` (`Literal["Male", "Female", "Any Others"]`), plus optional `dob`.
- **Admin vs. self-service field ownership:**
    - `PATCH /account/profile` (`Require_User`) updates only self-service fields (`label`, `about`, `interests`,
      `marital_status`, `physically_handicapped`, `nationality`).
    - Admin-managed fields (`name`, `role`, `phone_number`, `gender`, `dob`, `manager_id`, etc.) are editable via a
      future org-scoped admin endpoint (e.g. `PATCH /employee/{emp_id}`, `Require_Admin`), including by an admin for
      their own employee row.

- **`GET routes.api_user_profile` (`"/account/profile"`, `Require_User`):** Implemented by user — returns
  `UserProfileDetails` (from Postgres by `user.emp_id`) with fresh fail-open `avatar_url`, keeping `GET /account/me`
  (`UserMeDetails`: `email`, `name`, `role`) lean and Redis-only. Added separate React page `/profile`
  (`frontend/src/pages/ProfilePage.jsx`) that fetches `GET /account/profile`, handles avatar upload, and saves via
  `PATCH /account/profile`.
- **Alembic migration (`4784178d9931`):** Autogenerated and applied to Neon Postgres (`72b31835ff29 -> 4784178d9931`)
  for
  the 8 new `Employees` columns.

- **`PATCH routes.api_update_employee` (`"/employee/{emp_id}"`, `Require_Admin`):** Implemented org-scoped admin edit
  endpoint (`name`, `role`, `phone_number`, `gender`, `dob`, `industry`, `label`, `manager_id`), including admins
  editing
  their own row. Validates manager ownership/role/self-reference (`400`), rejects empty `{}` or null `name`/`role`
  (`400`), invalidates Redis sessions (`user_sessions:{emp_id}`) when `name` or `role` changes, exposes `phone_number`,
  `gender`, `dob`, `industry` on `ResponseEmployee`, wires inline **Edit** form in `Dashboard.jsx`, and adds
  `tests/test_admin_update_employee.py`.

- **Shared client auth/profile cache (`frontend/src/authContext.jsx`, `App.jsx`, `HomePage.jsx`, `ProfilePage.jsx`):**
  Lifted `me` and `profile` into an in-memory `AuthProvider` above `<Routes>` (keeps `HttpOnly` `user_session` cookie opaque and small). Returning from `/profile` to `/` no longer flashes "Checking your session…", self-service edits/avatar uploads update the cache immediately, and `401`/sign-out clears it. `ProfilePage.jsx` now diffs against `initialForm`, sends only changed fields in `PATCH /account/profile`, and disables Save when nothing changed.

## 2026-12-30 — Railway deployment, `Dockerfile`, and temporary TOTP verification

**Completed:**

- **Railway deployment (`Dockerfile`, `.dockerignore`, `docs/railway.md`):** Multi-stage Docker build (`node:20-slim`
  for `frontend/dist`, `python:3.12-slim` for FastAPI). Deployed 4 services in **Southeast Asia (Singapore)**:
  `weekmark` (`https://weekmark-production.up.railway.app/`), `email-worker` (`python -m jobs.worker`), `Postgres`, and
  `Redis` (single node, private networking). Cold load dropped from ~2s (local → Singapore Neon) to ~500ms.
- **Neon Object Storage CORS:** Confirmed Neon buckets allow `*` CORS by default (ready for browser presigned `PUT`
  uploads from Railway; can restrict origins later via `put_bucket_cors`).
- **Temporary RFC 6238 TOTP debug verification (`auth/tokens.py`, `auth/service.py`, `auth/schema.py`, `config.py`):**
  Added env-gated (`TOTP_SECRET`) Base32 + SHA-1 + dynamic truncation TOTP verifier (compatible with Microsoft
  Authenticator, checking `window - 1, 0, +1`). Only activates for `status == invited` when `token_hash_row is None`
  and `email` + 6-digit code are provided; mints a missing `TokenVerification` row if `email-worker` hasn't run yet.
  Normal 43-char email tokens are unaffected.
- **Frontend onboarding update (`EmployerSetupPage.jsx`, `FirstSignInPage.jsx`, `SetPasswordPage.jsx`):** Carries
  `email` forward to `/auth/set-password` (hides input when already known; shows input on direct visit/refresh) and
  relaxes token input to `minLength=6`. Rebuilt `frontend/dist/`.

**Next To Do:**

1. **Tasks, Timesheets & Reporting — 7-table schema locked in `docs/schema-v2-timesheets.md`:**
    - `clients` → `projects` (Jira-style `key` + atomic `next_task_number`) → `tasks` (`WM-42`, `estimated_minutes`,
      denormalized `logged_minutes`, `deadline`, `completed_at`, `external_url`, `approval_status`: manager/admin
      instant-approved, employee self-added `pending` and auto-approved on timesheet approval) → `task_handoffs`
      (immutable `from → to` ownership history + `minutes_spent_by_prev` snapshot + `reason`) → `timesheets` (locked
      forever once `approved`, no reopen) → `timesheet_entries` (integer `minutes` + snapshotted `work_type` +
      `org_id`/`emp_id` for fast reporting) → `timesheet_audit_logs`.
    - Supports all manager reports: who works on what & how much, billable vs. non-billable, Jira-style estimate vs.
      logged, task handoff chains, and objective over/under-performer metrics.
    - Ready to implement step-by-step (models/migration → `clients` → `projects` → `tasks` & handoffs → `timesheets`
      → approvals → manager reports).
2. **Later cleanup:** Plug in a real email provider (Resend/Brevo after verifying a domain), remove the temporary TOTP
   debug path (or unset `TOTP_SECRET`), and restrict Neon Storage CORS origins.
