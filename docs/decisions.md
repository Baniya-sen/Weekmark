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

**Next To Do:**

1. **Alembic migrations:** Replace `create_all` with Alembic (init, baseline migration, `alembic stamp head` on existing
   Neon DB, then autogenerate all future schema changes).
2. **Avatar upload & employee self-service profile** (routes already added in `config.py` and wired in `Dashboard.jsx`
   **Profile** tab):
    - Add nullable `avatar_key` and `preview_avatar_key` columns to `employees` via Alembic.
    - Return presigned preview `GET` URL as `avatar_url` (fail-open `None` if unavailable) in `ResponseEmployee` on
      `GET /list-employees` (and optionally in `GET /account/me`).
    - **`POST` `routes.api_avatar_upload_url`** (`"/account/avatar/upload-url"`, requires any logged-in user):
        - **Input:** `{ content_type, size_bytes, preview_content_type, preview_size_bytes }`.
        - **What to do:** Validate both types against allowlist (`image/jpeg`, `image/png`, `image/webp` for original;
          `image/webp` for preview) and sizes (`0 < size_bytes <= AppLimits.avatar_max_bytes`,
          `0 < preview_size_bytes <= AppLimits.avatar_preview_max_bytes`). Generate unique tenant-scoped keys under
          `avatars/{org_id}/{emp_id}/{uuid}/` (`original.{ext}` and `preview.webp`) and presign 2 `PUT` URLs via
          `storage.upload_to_storage`.
        - **Output (`200 OK`):** `{ original_key, original_upload_url, preview_key, preview_upload_url }`.
        - **Errors:** `401` not logged in; `400` unsupported content type or size out of range; `503` if presigning
          fails (`None`).
    - **`POST` `routes.api_avatar_confirm`** (`"/account/avatar/confirm"`, requires any logged-in user):
        - **Input:** `{ original_key, preview_key }`.
        - **What to do:** Confirm **both** keys start with `avatars/{org_id}/{emp_id}/`. Verify both objects exist and
          pass `storage.verify_file_exists` (`head_object` checking size limit and MIME type). Save old keys, update
          `employees.avatar_key` and `employees.preview_avatar_key`, commit, then best-effort delete the old keys
          (fail-open).
        - **Output (`200 OK`):** `{ avatar_url }` (presigned `GET` URL of the new **preview** object, or `null` if
          signing fails open).
        - **Errors:** `401` not logged in; `403` key does not belong to `avatars/{org_id}/{emp_id}/`; `400` object
          missing or fails size/type verification.
    - **`PATCH` `routes.api_update_profile`** (`"/account/profile"`, requires any logged-in user):
        - **Input:** `{ label }` (nullable string, max length matching employee model). Ignore/reject protected fields
          (`name`, `email`, `role`, `status`, `org_id`, `manager_id`).
        - **What to do:** Update only allowed self-service fields on the logged-in employee's row and commit.
          Refresh/delete session cache only if cached fields changed.
        - **Output (`200 OK`):** `{ message, label }`.
        - **Errors:** `401` not logged in; `400`/`422` invalid field value; `404` employee row missing.
3. **Timesheets & Tasks:**
    - **Tasks:** track time spent per employee per task, approver, and status.
    - **Timesheets:** weekly hours (`Mon–Fri`) linked to tasks, submitted for manager/admin approval; wire the
      **Timesheets** and **Approvals** tabs.
