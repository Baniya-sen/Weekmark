# v2 Tasks, Projects & Timesheets Schema (actiTIME + Jira style)

Locked system design blueprint for **Clients → Projects → Tasks → Timesheets**.
Nothing here is implemented yet — ready to review before writing migrations or endpoint contracts.

## Core Design Principles

- **Hierarchy (actiTIME):** `organizations` → `clients` → `projects` → `tasks`.
- **Human-readable keys (Jira):** Every project has a short unique `key` (e.g. `WM`). Every task gets an atomic per-project `task_number`, forming a display key like **`WM-42`**.
- **Integer minutes (no floats):** All durations and budgets use `INTEGER` minutes (`8.5 hrs` = `510`).
- **Dual-source tasks:**
  - Created by **`manager` / `admin`** → `approval_status = 'approved'` immediately.
  - Self-added by **`employee`** → `approval_status = 'pending'`; employee can log time on it immediately, visible only to `created_by`, `assigned_to`, and their `approver_id` until approved.
- **Immutable approved weeks:** Once a timesheet is `approved`, it is **permanently locked** (no reopen). Corrections are recorded as new entries/adjustments in a future week.
- **Atomic auto-approval:** Approving a timesheet auto-approves any `pending` self-added tasks referenced by its entries inside the **same DB transaction**.

---

## 1. `clients`

Top-level client/department container (prevents typo duplicates across projects).

| Column | Type | Constraints / Notes |
|---|---|---|
| `client_id` | int | PK |
| `org_id` | int | NOT NULL, FK → `organizations.org_id` |
| `name` | varchar(120) | NOT NULL |
| `status` | varchar(20) | NOT NULL, default `'active'` (`'active'`, `'archived'`) |
| `created_by` | int | NOT NULL, FK → `employees.emp_id` |
| `created_at` | timestamptz | NOT NULL, server default `now()` |

**Constraints & Indexes:**
- `UNIQUE (org_id, lower(name))` — no duplicate client names inside an org.
- Index: `(org_id, status, name)`.

---

## 2. `projects`

Workstreams under a client, with Jira-style short key and atomic task counter.

| Column | Type | Constraints / Notes |
|---|---|---|
| `project_id` | int | PK |
| `org_id` | int | NOT NULL, FK → `organizations.org_id` |
| `client_id` | int | NOT NULL, FK → `clients.client_id` |
| `key` | varchar(10) | NOT NULL, uppercase (`^[A-Z][A-Z0-9]{1,9}$`, e.g. `WM`) |
| `name` | varchar(120) | NOT NULL |
| `description` | text | nullable |
| `status` | varchar(20) | NOT NULL, default `'active'` (`'active'`, `'archived'`) |
| `budget_minutes` | int | nullable, `CHECK (budget_minutes > 0)` |
| `next_task_number` | int | NOT NULL, default `1` (atomic counter for `WM-1`, `WM-2`, …) |
| `created_by` | int | NOT NULL, FK → `employees.emp_id` |
| `created_at` | timestamptz | NOT NULL, server default `now()` |

**Constraints & Indexes:**
- `UNIQUE (org_id, key)` — unique project key per org.
- Index: `(org_id, client_id, status)`.
- Partial index: `(org_id, project_id DESC) WHERE status = 'active'`.

**Atomic Jira key generation (concurrency-safe):**
```sql
UPDATE projects
SET next_task_number = next_task_number + 1
WHERE project_id = :project_id AND org_id = :org_id
RETURNING key, next_task_number - 1 AS task_number;
```

---

## 3. `project_members`

Controls which employees can see a project and log time against its tasks.

| Column | Type | Constraints / Notes |
|---|---|---|
| `project_id` | int | PK, FK → `projects.project_id` |
| `emp_id` | int | PK, FK → `employees.emp_id` |
| `added_by` | int | NOT NULL, FK → `employees.emp_id` |
| `created_at` | timestamptz | NOT NULL, server default `now()` |

**Indexes:**
- Reverse lookup index: `(emp_id, project_id)` — fast “My Projects” query.

---

## 4. `tasks`

Actionable work items (supports Jira-style keys, subtasks, external links, and self-added approval).

| Column | Type | Constraints / Notes |
|---|---|---|
| `task_id` | int | PK |
| `org_id` | int | NOT NULL, FK → `organizations.org_id` |
| `project_id` | int | NOT NULL, FK → `projects.project_id` |
| `task_number` | int | NOT NULL (combined with `projects.key` → e.g. `WM-42`) |
| `parent_task_id` | int | nullable, self-FK → `tasks.task_id` (Jira-style subtasks) |
| `title` | varchar(200) | NOT NULL |
| `description` | text | nullable |
| `external_url` | varchar(500) | nullable (link to Jira/GitHub/Linear ticket or spec) |
| `work_type` | varchar(20) | NOT NULL, default `'billable'` (`'billable'`, `'non_billable'`) |
| `status` | varchar(20) | NOT NULL, default `'open'` (`'open'`, `'in_progress'`, `'done'`, `'archived'`) |
| `approval_status` | varchar(20) | NOT NULL (`'pending'`, `'approved'`, `'rejected'`) |
| `created_by` | int | NOT NULL, FK → `employees.emp_id` |
| `assigned_to` | int | nullable, FK → `employees.emp_id` |
| `approved_by` | int | nullable, FK → `employees.emp_id` |
| `approved_at` | timestamptz | nullable |
| `rejection_reason` | varchar(500) | nullable |
| `estimated_minutes` | int | nullable, `CHECK (estimated_minutes > 0)` |
| `deadline` | date | nullable |
| `created_at` | timestamptz | NOT NULL, server default `now()` |
| `updated_at` | timestamptz | NOT NULL, server default `now()` |

**Rules:**
- Created by `manager`/`admin` → `approval_status = 'approved'`, `approved_by = creator.emp_id`, `approved_at = now()`.
- Created by `employee` → `approval_status = 'pending'`, `assigned_to = creator.emp_id`.
- **Visibility:** `pending` / `rejected` tasks are visible **only** to `created_by`, `assigned_to`, their manager/approver, and org `admin`. Once `approved`, visible to members of the project (or kept scoped to `assigned_to`).
- `external_url` must start with `https://` or `http://` (prevent `javascript:` links).

**Constraints & Indexes:**
- `UNIQUE (project_id, task_number)`.
- Partial hot index: `(org_id, project_id, task_id DESC) WHERE status != 'archived'`.
- Assignee index: `(org_id, assigned_to, status, updated_at DESC)`.
- Pending approval index: `(org_id, approval_status) WHERE approval_status = 'pending'`.
- Optional later: `pg_trgm` GIN index on `title` for fast `?q=` search across millions of tasks.

---

## 5. `timesheets`

One employee’s single week (header row + approval state machine).

| Column | Type | Constraints / Notes |
|---|---|---|
| `timesheet_id` | int | PK |
| `org_id` | int | NOT NULL, FK → `organizations.org_id` |
| `emp_id` | int | NOT NULL, FK → `employees.emp_id` |
| `week_start` | date | NOT NULL, Monday (`EXTRACT(ISODOW FROM week_start) = 1`) |
| `status` | varchar(20) | NOT NULL, default `'draft'` (`'draft'`, `'submitted'`, `'approved'`, `'rejected'`) |
| `approver_id` | int | nullable, FK → `employees.emp_id` (snapshot at submit time) |
| `delegated_from_id` | int | nullable, FK → `employees.emp_id` (1-step handoff only) |
| `total_minutes` | int | NOT NULL, default `0`, `CHECK (total_minutes >= 0)` |
| `submitted_at` | timestamptz | nullable |
| `decided_at` | timestamptz | nullable |
| `rejection_reason` | varchar(500) | nullable |
| `created_at` | timestamptz | NOT NULL, server default `now()` |
| `updated_at` | timestamptz | NOT NULL, server default `now()` |

**Constraints & Indexes:**
- `UNIQUE (emp_id, week_start)`.
- `CHECK (EXTRACT(ISODOW FROM week_start) = 1)`.
- Approvals inbox index: `(org_id, approver_id, status, week_start DESC)`.
- Employee history index: `(emp_id, week_start DESC)`.

---

## 6. `timesheet_entries`

Daily time logged per `(timesheet, task, work_date)`.

| Column | Type | Constraints / Notes |
|---|---|---|
| `entry_id` | int | PK |
| `timesheet_id` | int | NOT NULL, FK → `timesheets.timesheet_id` |
| `task_id` | int | NOT NULL, FK → `tasks.task_id` |
| `work_date` | date | NOT NULL (validated within `[week_start, week_start + 6]`) |
| `minutes` | int | NOT NULL, `CHECK (minutes > 0 AND minutes <= 1440)` |
| `note` | varchar(500) | nullable |
| `created_at` | timestamptz | NOT NULL, server default `now()` |
| `updated_at` | timestamptz | NOT NULL, server default `now()` |

**Constraints & Indexes:**
- `UNIQUE (timesheet_id, task_id, work_date)` — enables clean upsert of a grid cell.
- Index: `(timesheet_id)`.
- Task rollup index: `(task_id)` — fast `SUM(minutes)` vs `tasks.estimated_minutes`.
- Service-level rule (inside transaction): daily sum across **all** tasks for the same `(timesheet_id, work_date)` `<= 1440` min (24h).

---

## 7. `timesheet_audit_logs`

Immutable trail of every state transition for compliance and dispute resolution.

| Column | Type | Constraints / Notes |
|---|---|---|
| `log_id` | int | PK |
| `timesheet_id` | int | NOT NULL, FK → `timesheets.timesheet_id` |
| `actor_id` | int | NOT NULL, FK → `employees.emp_id` |
| `action` | varchar(30) | NOT NULL (`'submitted'`, `'delegated'`, `'approved'`, `'rejected'`, `'task_auto_approved'`) |
| `comment` | varchar(500) | nullable |
| `created_at` | timestamptz | NOT NULL, server default `now()` |

**Indexes:**
- `(timesheet_id, created_at ASC)`.

---

## State Machine & Concurrency Rules

```text
draft ──(submit)──► submitted ──(approve)──► approved (permanently locked)
  ▲                     │
  │                     ├──(delegate, 1-step)──► submitted (new approver_id, delegated_from_id set)
  │                     │
  └────(reject + reason)┘
```

- **Entry edits:** allowed only when parent `timesheets.status IN ('draft', 'rejected')`.
- **Race protection:** `submit`, `approve`, `reject`, and `delegate` use `SELECT ... FOR UPDATE` on the `timesheets` row (or conditional `UPDATE ... WHERE status = ...`).
- **Auto-approve on timesheet approval:** inside the same transaction as `status = 'approved'`, update all linked `tasks` where `approval_status = 'pending'` to `approved` (`approved_by = approver`, `approved_at = now()`) and append `task_auto_approved` audit rows.
- **No-manager users (`manager_id IS NULL`, e.g. Admin):** timesheets are optional; if submitted, either route to another active org admin or reject submit with `400` if none exists (exact behavior to decide when building submit endpoint).
- **Delegation:** allowed only once (`delegated_from_id IS NULL`), only to `approver.manager_id` (same org, not deleted).

---

## Scaling Plan (1M Users)

- **Bounded timesheets:** ~52 rows/employee/year → easily range-partitioned by `week_start` year later if needed.
- **Unbounded tasks:** fast via partial index on `status != 'archived'`, cursor pagination (`LIMIT 25–50`), and server-side `?q=` search (upgrade to `pg_trgm` / OpenSearch only when needed).
- **Zero wasted joins on lists:** `timesheets.total_minutes` is kept updated inside the entry write transaction, and `projects.key` + `tasks.task_number` give Jira-style IDs without extra lookup tables.
- **Weekend support:** DB allows `Mon–Sun` (`week_start` to `week_start + 6`); UI defaults to `Mon–Fri` with an optional weekend toggle.
