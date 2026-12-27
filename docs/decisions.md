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

## 2026-12-27 — Pending BE work: admin resend feedback & organization details

Frontend (`Dashboard.jsx` + `routesContext.jsx`) is already wired for these two backend endpoints:

1. **`POST /auth/request-code` (`auth/router.py`, `auth/service.py`) — admin-aware resend:**
   - Inject `Current_User_Optional`.
   - **Public / non-matching-org callers:** keep silent `return`s + `200 OK` (`{"message": "If that email is waiting for a password, we've sent a code."}`) to preserve anti-enumeration.
   - **Org admin (`user.role == EmpRole.admin` and target `employee.org_id == user.org_id`):**
     - Enqueued: `200 OK` (`{"message": "Verification email resent."}`).
     - In cooldown (Redis or DB check): `429` (`detail`: `"Email already sent. Try again after some time."`).
     - Not `invited` or invite expired: `400` (`detail`: reason).

2. **`GET /organization` (`organizations/router.py`, `config.py`) — Organization tab:**
   - Add `api_get_org: str = "/organization"` to `RouteSettings` in `config.py` so `/app-config` exposes it.
   - Add `GET /organization` protected by `Require_Admin`, returning `schema.ResponseOrganization` (`name`, `domain`, `registered_email`, `industry`) for `admin.org_id`.
