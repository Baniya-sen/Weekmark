# Decisions

Short log of what we chose and why.

## 2026-12-23 — v1 scope

**Decision:** No HR, no freelancing. Person and employee are the same record. An employee belongs to one organization at a time, and can join another org later.

**Why:** First version should be a working login and org model. Many organizations still exist in the product.

## 2026-12-23 — roles and approval

**Decision:** Roles are employee, manager, and admin. Manager is the approver role. PM and RM are labels only. Each person has one manager above them. That manager approves. A manager may assign the approval to their own manager. Admin has no one above them. Admin timesheets are optional.

**Why:** Keep approval simple: one person above, with a one-step handoff.

## 2026-12-23 — organizations and email

**Decision:** Only a custom company domain can register an organization. The first signup email, such as `a@acme.com`, locks `acme.com`. Public emails such as `gmail.com` cannot create an org. They can be employee emails. Employees do not self-register. The org adds them. The org table maps organization to employees. Login email identifies the person; the employee row identifies the org.

**Why:** One company domain, one org. People can still use a personal email as employees.

## 2026-12-23 — invite and first login

**Decision:** Admin adds an account by email. The user sets their password on first login. They must do that within the invite window. If they miss it, the admin must add them again.

**Why:** The admin should not know the employee password.

**Updated 2026-12-23:** First login uses email verification. The user proves they own the inbox, then sets the password.

**Why:** Standard invite flow. Admin never knows the password. A stranger who only knows the email cannot claim the account.

## 2026-12-23 — session

**Decision:** v1 uses a server session. No token.

**Why:** One login proof. Logout and a stolen session can be ended by deleting the server record.

## 2026-12-23 — leaving and delete

**Decision:** A user can delete their own account. An org marks the employee deleted, because that person no longer belongs to the org. Delete uses a confirm/verify step.

**Why:** User exit and org removal are different actions.

**Later:** Timesheet history after delete can wait until reports. v1 can mark the employee deleted.

## 2026-12-23 — v1 identity schema locked

**Decision:** Core identity and onboarding tables are `organizations`, `employees`, `email_verifications`, `email_jobs`, and (planned) `sessions`. Details in `docs/schema-v1-identity.md`.

**Why:** Org, person, login session, email verification, and async email delivery are separate facts. Tasks wait until login works.

## 2026-12-24 — async email queue and polymorphic verifications

**Decision:** Email sending goes through an `email_jobs` table in Postgres polled by `jobs/worker.py` (`FOR UPDATE SKIP LOCKED`, max 3 attempts, 5-minute claim timeout). `email_verifications` uses `(purpose, subject_id)` instead of an `employee_id` FK.

**Why:** Keeps HTTP handlers fast and transactional, and lets `verify_org` and `invite_emp` tokens share one verification table.

## 2026-12-24 — React + Vite frontend served by Python routes

**Decision:** Frontend is built with React + Vite in `frontend/` (`frontend/dist/`), while FastAPI explicitly defines all page routes (`/`, `/signin`, `/signup`, `/auth/account/first-sign-in/`, `/auth/account/set-password/`) and serves `frontend/dist/index.html` + `/assets`.

**Why:** Single server (`uvicorn app:app --reload` on `:8000`) during development, and Python retains full control over which routes exist and server-side redirects.


## 2026-12-26 — Weekmark rename, Postgres + Redis sessions, and rate limiting

**Decision:** Renamed the app to **Weekmark**. Implemented `user_session` in Postgres backed by a fail-open Redis cache (`redis_client.Cache`) storing `session:{token_hash}` (including internal `emp_id` and `org_id` via `SessionUser`) and `user_sessions:{emp_id}` for instant revocation.

**Why:** Fast `<1ms` auth checks on `/`, `/signin`, `/account/me`, and future org-scoped routes while keeping Postgres as the source of truth if Redis is unavailable.

**Decision:** Added Redis `nx=True` 60-second cooldowns on `request-code` (`cooldown:code:{kind}:{subject_id}`) and Redis `INCR`+`EXPIRE` rate limits on `login` (`30/min` per IP, `5/5min` per lowercased email → `429`).

**Why:** Prevents double-click duplicate emails and stops brute-force/bot floods before hitting Postgres or Argon2.

## 2026-12-27 — Admin-only resend, atomic Redis pipelines, and project direction

**Completed:**
- **Admin-only resend (`POST /auth/request-code`):** Protected with `Require_Admin` + same-org check (`404` unknown/cross-org, `400` active/deleted, `429` 6h cooldown).
- **`FirstSignInPage.jsx`:** Updated to match the actual onboarding flow — new employees enter the verification code already delivered by their invite email (`POST /auth/verify-code`) and proceed to `/auth/set-password?token=...` (if expired, they ask their org admin to resend).
- **Atomic Redis & fast logout:** `Cache.add_to_set`, `Cache.set_key_with_set_in_pipe`, and `Cache.delete_key_with_set_in_pipe` run paired Redis writes/deletes in a single `pipeline()`. `POST /auth/logout` deletes the cookie immediately and cleans up Postgres + Redis in `BackgroundTasks`.
- **Route config:** `RouteSettings.api_create_org` moved to `"/organization/create"` and `api_get_org` added at `"/organization"`; `Dashboard.jsx` **Organization** tab is wired to `api_get_org`.

**Canonical Onboarding & Invite Flow:**
1. Org admin registers (`POST /organization/create`) -> verifies org -> sets password -> logs in.
2. Admin invites an employee (`POST /employee/invite`) -> invite email with verification code is enqueued/sent immediately.
3. New employee visits `/auth/first-sign-in`, enters the code from their email (`POST /auth/verify-code`) -> redirected to `/auth/set-password?token=...` -> sets password and becomes `active`.
4. If the code expires or needs a resend, the employee asks their org admin; **only** an org admin (`Require_Admin`) can resend via `POST /auth/request-code` (subject to the 6h cooldown).

**Engineering Standards:**
- **Constants in `config.py`:** Centralize magic numbers and strings in `config.py` (`AppLimits`, `CacheSessionPrefix`, `EmpRole`, `EmpStatus`, `TokenPurpose`, `RouteSettings`), with all time durations unified in seconds (`*_sec`).
- **Atomic state & clean structure:** Use atomic DB transactions and Redis pipelines where paired state must stay in sync, with modular service/router separation.

**Next To Do:**
1. **`GET /organization` (`organizations/router.py`):** Protect with `Require_Admin` and return `ResponseOrganization` (`name`, `domain`, `registered_email`, `industry`) for `admin.org_id` (frontend tab is already wired).
2. **`timesheets/` (core feature):** DB model + endpoints to save/update weekly hours (`Mon–Fri`) and submit a week for approval, then wire the **Timesheets** tab.
3. **Approvals:** Manager/admin endpoints to view, approve, and reject direct reports' submitted timesheets, then wire the **Approvals** tab.
