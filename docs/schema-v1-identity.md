# v1 identity schema

Login, organizations, email verification, and async email jobs. Tasks, projects, and timesheets come later.

Ids are integer primary keys.

## organizations

| Field | Type | Rules |
|---|---|---|
| `org_id` | int | primary key |
| `domain` | text | required, unique, stored lowercase (e.g. `acme.com`) |
| `name` | varchar(100) | required, not unique |
| `registered_email` | varchar(100) | required, stored lowercase |
| `verified` | boolean | required, default `false`, `true` after creator verifies email |
| `industry` | varchar(100) | optional |
| `created_at` | timestamptz | required, server default `now()` |

Unverified organizations older than 24 hours can be replaced if the same domain registers again.

## employees

Person and employee are the same row.

| Field | Type | Rules |
|---|---|---|
| `emp_id` | int | primary key |
| `org_id` | int | required, foreign key to `organizations.org_id` |
| `email` | varchar(100) | required, unique, stored lowercase |
| `name` | varchar(100) | required |
| `pass_hash` | varchar(255) | nullable until password is set |
| `industry` | varchar(100) | optional |
| `role` | varchar(100) | e.g. `employee`, `manager`, `admin` |
| `label` | varchar(100) | optional label (e.g. `PM`, `RM`) |
| `avatar_key` | varchar(250) | optional S3 key for full original avatar |
| `preview_avatar_key` | varchar(250) | optional S3 key for 256×256 WebP preview avatar |
| `phone_number` | varchar(20) | optional in DB, required on `POST /employee/invite` (`min_length=12`) |
| `gender` | varchar(30) | optional in DB, required on invite (`"Male"`, `"Female"`, `"Any Others"`) |
| `dob` | date | optional date of birth (ISO `YYYY-MM-DD`) |
| `about` | text | optional self-service field |
| `interests` | varchar(500) | optional self-service interests & hobbies |
| `marital_status` | varchar(30) | optional self-service field |
| `physically_handicapped` | boolean | optional self-service field |
| `nationality` | varchar(100) | optional self-service field |
| `manager_id` | int | optional, self-referencing foreign key to `employees.emp_id` |
| `status` | varchar(50) | e.g. `invited`, `active`, `deleted` |
| `invite_expires_at` | timestamptz | optional |
| `created_at` | timestamptz | server default `now()` |

## token_verifications

| Field | Type | Rules |
|---|---|---|
| `id` | int | primary key |
| `purpose` | varchar(30) | required (e.g. `verify_org`, `invite_emp`) |
| `subject_id` | int | required (`org_id` or `emp_id` depending on `purpose`) |
| `token_hash` | varchar(64) | required, unique (SHA-256 hex of 43-char URL-safe token) |
| `expires_at` | timestamptz | required |
| `used_at` | timestamptz | nullable until token is consumed |
| `created_at` | timestamptz | server default `now()` |

## email_jobs

Postgres-backed queue polled by `jobs/worker.py`.

| Field | Type | Rules |
|---|---|---|
| `id` | int | primary key |
| `kind` | varchar(30) | required (e.g. `verify_org`, `invite_emp`) |
| `subject_id` | int | required |
| `to_email` | varchar(100) | required |
| `subject` | varchar(200) | required |
| `body` | text | required (uses `{token}` placeholder replaced on send) |
| `html_body` | text | optional HTML body |
| `attempts` | int | required, default `0` (max `AppLimits.job_max_attempts` = 5 attempts) |
| `last_error` | varchar(500) | nullable |
| `sent_at` | timestamptz | nullable until sent |
| `claimed_at` | timestamptz | nullable, 5-minute stale claim timeout |
| `next_retry_at` | timestamptz | nullable, exponential backoff with jitter |
| `failed_at` | timestamptz | nullable, set when dead-lettered |

## user_session

| Field | Type | Rules |
|---|---|---|
| `id` | int | primary key |
| `emp_id` | int | required, foreign key to `employees.emp_id` |
| `token_hash` | varchar(64) | required, unique (SHA-256 hex of 43-char URL-safe token) |
| `expires_at` | timestamptz | required (21 days from login) |
| `created_at` | timestamptz | server default `now()` |

## Rules enforced in code

- `organizations.domain` and `employees.email` are unique.
- Public email domains in `PUBLIC_DOMAINS` cannot create an organization.
- `POST /auth/request-code` is admin-only (`Require_Admin`) and uses a 6-hour (`AppLimits.resend_cooldown_sec`) Redis `nx=True` cooldown (`cooldown:code:{kind}:{subject_id}`) plus a Postgres DB fallback check.
- `POST /auth/login` rate-limits failed attempts in Redis (`30/min` per IP, `5/5min` per lowercased email → `429 Too Many Requests`).
- Active sessions are stored in `user_session` (21-day expiry) and cached fail-open in Redis (`session:{token_hash}` + `user_sessions:{emp_id}`).
- Verification and session tokens are hashed with SHA-256 before storage; raw tokens are never stored.
