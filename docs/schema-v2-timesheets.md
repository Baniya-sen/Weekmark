# v2 Tasks, Projects, Timesheets & Reporting Schema (actiTIME + Jira style)

Locked **7-table** system design blueprint for **Clients → Projects → Tasks → Timesheets**, covering manager control,
billable vs. non-billable reporting, estimate vs. logged tracking (Jira-style), task handoff history, and
over/under-performer metrics.

Nothing here is implemented yet — ready to review before writing models/migrations or endpoint contracts.

## The 7 Tables

1. **`clients`** — Client/department container (`Acme`, etc.)
2. **`projects`** — Workstreams with Jira-style `key` (`WM`) and atomic `next_task_number`
3. **`tasks`** — Work items (`WM-42`), estimates, deadlines, `work_type`, `approval_status`, denormalized `logged_minutes`
4. **`task_handoffs`** — Immutable chain of task ownership passes (`from → to`, reason, minutes already spent)
5. **`timesheets`** — Weekly employee header, approval workflow, permanent lock once `approved`
6. **`timesheet_entries`** — Daily `(task, work_date, minutes)` cells + `work_type` snapshot for accurate billing reports
7. **`timesheet_audit_logs`** — Immutable history of timesheet transitions (`submitted`, `delegated`, `approved`, `rejected`, `task_auto_approved`)

*(Note: `project_members` is deferred until restricted client projects are needed — it can be added later as a pure additive migration without rewriting any of these 7 tables.)*

## Core Design Principles

- **Hierarchy (actiTIME):** `organizations` → `clients` → `projects` → `tasks`.
- **Human-readable keys (Jira):** Unique `projects.key` (e.g. `WM`) + atomic per-project `next_task_number` → **`WM-42`**.
- **Integer minutes everywhere (no floats):** `8.5 hrs` = `510` min. Zero floating-point drift.
- **Dual-source tasks:**
  - Created by **`manager` / `admin`** → `approval_status = 'approved'` immediately.
  - Self-added by **`employee`** → `approval_status = 'pending'`; employee can log time on it immediately, visible only to `created_by`, `assigned_to`, their approver, and org `admin` until approved.
- **Immutable approved weeks:** Once a timesheet is `approved`, it is **permanently locked** (no reopen). Corrections go in a new entry/week.
- **Atomic auto-approval:** Approving a timesheet auto-approves any `pending` self-added tasks referenced by its entries inside the **same DB transaction**.
- **Snapshot billability:** `timesheet_entries.work_type` snapshots `tasks.work_type` when logged, so changing a task’s billable status later never silently alters historical reports.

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
- `UNIQUE (org_id, lower(name))`
- Index: `(org_id, status, name)`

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
| `work_type` | varchar(20) | NOT NULL, default `'billable'` (`'billable'`, `'non_billable'` — default inherited by new tasks in this project) |
| `status` | varchar(20) | NOT NULL, default `'active'` (`'active'`, `'archived'`) |
| `budget_minutes` | int | nullable, `CHECK (budget_minutes > 0)` |
| `next_task_number` | int | NOT NULL, default `1` (atomic counter for `WM-1`, `WM-2`, …) |
| `created_by` | int | NOT NULL, FK → `employees.emp_id` |
| `created_at` | timestamptz | NOT NULL, server default `now()` |

**Constraints & Indexes:**
- `UNIQUE (org_id, key)`
- Index: `(org_id, client_id, status)`
- Index: `(org_id, work_type, status)`
- Partial index: `(org_id, project_id DESC) WHERE status = 'active'`

**Atomic Jira key generation (concurrency-safe):**
```sql
UPDATE projects
SET next_task_number = next_task_number + 1
WHERE project_id = :project_id AND org_id = :org_id
RETURNING key, next_task_number - 1 AS task_number;
```

---

## 3. `tasks`

Actionable work items with Jira-style keys, subtasks, external links, estimate vs. logged time, and dual-source approval.

| Column | Type | Constraints / Notes |
|---|---|---|
| `task_id` | int | PK |
| `org_id` | int | NOT NULL, FK → `organizations.org_id` |
| `project_id` | int | NOT NULL, FK → `projects.project_id` |
| `task_number` | int | NOT NULL (combined with `projects.key` → e.g. `WM-42`) |
| `parent_task_id` | int | nullable, self-FK → `tasks.task_id` (Jira-style subtasks) |
| `title` | varchar(200) | NOT NULL |
| `description` | text | nullable |
| `external_url` | varchar(500) | nullable (`http://` or `https://` link to Jira/GitHub/Linear) |
| `work_type` | varchar(20) | NOT NULL (defaults from `projects.work_type`, overridable per task: `'billable'`, `'non_billable'`) |
| `status` | varchar(20) | NOT NULL, default `'open'` (`'open'`, `'in_progress'`, `'done'`, `'archived'`) |
| `approval_status` | varchar(20) | NOT NULL (`'pending'`, `'approved'`, `'rejected'`) |
| `created_by` | int | NOT NULL, FK → `employees.emp_id` |
| `assigned_to` | int | nullable, FK → `employees.emp_id` (current owner) |
| `approved_by` | int | nullable, FK → `employees.emp_id` |
| `approved_at` | timestamptz | nullable |
| `rejection_reason` | varchar(500) | nullable |
| `estimated_minutes` | int | nullable, `CHECK (estimated_minutes > 0)` (Jira-style estimate) |
| `logged_minutes` | int | NOT NULL, default `0`, `CHECK (logged_minutes >= 0)` (denormalized total logged across all owners) |
| `deadline` | date | nullable |
| `completed_at` | timestamptz | nullable (set when `status` transitions to `'done'`, used for on-time delivery reports) |
| `created_at` | timestamptz | NOT NULL, server default `now()` |
| `updated_at` | timestamptz | NOT NULL, server default `now()` |

**Rules:**
- Created by `manager`/`admin` → `approval_status = 'approved'`, `approved_by = creator.emp_id`, `approved_at = now()`.
- Created by `employee` → `approval_status = 'pending'`, `assigned_to = creator.emp_id`.
- **Estimate vs. logged:** Compare `logged_minutes` against `estimated_minutes` (Jira-style progress bar & overrun flag).
- **Visibility:** `pending` / `rejected` tasks are visible **only** to `created_by`, `assigned_to`, their manager/approver, and org `admin`.

**Constraints & Indexes:**
- `UNIQUE (project_id, task_number)`
- Partial hot index: `(org_id, project_id, task_id DESC) WHERE status != 'archived'`
- Assignee index: `(org_id, assigned_to, status, updated_at DESC)`
- Pending approval index: `(org_id, approval_status) WHERE approval_status = 'pending'`
- Optional later: `pg_trgm` GIN index on `title` for fast `?q=` search across millions of tasks.

---

## 4. `task_handoffs`

Immutable ownership history whenever a task is assigned or passed from one employee to another (e.g. previous owner ran out of time and couldn’t finish).

| Column | Type | Constraints / Notes |
|---|---|---|
| `handoff_id` | int | PK |
| `org_id` | int | NOT NULL, FK → `organizations.org_id` |
| `task_id` | int | NOT NULL, FK → `tasks.task_id` |
| `from_emp_id` | int | nullable, FK → `employees.emp_id` (`NULL` on initial assignment) |
| `to_emp_id` | int | NOT NULL, FK → `employees.emp_id` |
| `handed_off_by` | int | NOT NULL, FK → `employees.emp_id` (manager/admin performing the handoff) |
| `minutes_spent_by_prev` | int | NOT NULL, default `0` (snapshot of `from_emp_id`’s logged minutes on this task at handoff time) |
| `reason` | varchar(500) | nullable (e.g. `"Blocked / ran out of bandwidth"`) |
| `created_at` | timestamptz | NOT NULL, server default `now()` |

**Rules:**
- Every time `tasks.assigned_to` changes via handoff, inside **one transaction**:
  1. Compute `minutes_spent_by_prev` from `timesheet_entries` for `(task_id, old_assigned_to)`.
  2. Insert a `task_handoffs` row.
  3. Update `tasks.assigned_to = to_emp_id` and `tasks.updated_at = now()`.
- **Example manager view:** *Alex logged **12h** (of **10h** est.) → handed off to Priya (“needs backend help”) → Priya logged **4h** and finished (total **16h** vs **10h** est.).*

**Indexes:**
- `(task_id, created_at ASC)` — full handoff timeline for a task.
- `(org_id, from_emp_id, created_at DESC)` — tracks repeated incomplete handoffs per employee (performance signal).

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
- `UNIQUE (emp_id, week_start)`
- `CHECK (EXTRACT(ISODOW FROM week_start) = 1)`
- Approvals inbox index: `(org_id, approver_id, status, week_start DESC)`
- Employee history index: `(emp_id, week_start DESC)`

---

## 6. `timesheet_entries`

Daily time logged per `(timesheet, task, work_date)`.

| Column | Type | Constraints / Notes |
|---|---|---|
| `entry_id` | int | PK |
| `org_id` | int | NOT NULL, FK → `organizations.org_id` (speeds org-wide reporting without extra join) |
| `emp_id` | int | NOT NULL, FK → `employees.emp_id` (speeds per-employee reporting without extra join) |
| `timesheet_id` | int | NOT NULL, FK → `timesheets.timesheet_id` |
| `task_id` | int | NOT NULL, FK → `tasks.task_id` |
| `work_date` | date | NOT NULL (validated within `[week_start, week_start + 6]`) |
| `minutes` | int | NOT NULL, `CHECK (minutes > 0 AND minutes <= 1440)` |
| `work_type` | varchar(20) | NOT NULL (`'billable'`, `'non_billable'` — snapshotted from `tasks.work_type` on write) |
| `note` | varchar(500) | nullable |
| `created_at` | timestamptz | NOT NULL, server default `now()` |
| `updated_at` | timestamptz | NOT NULL, server default `now()` |

**Constraints & Indexes:**
- `UNIQUE (timesheet_id, task_id, work_date)` — clean cell upsert.
- `(timesheet_id)` — fast load of one week’s grid.
- `(org_id, work_date, work_type)` — fast **billable vs. non-billable** reports over any date range.
- `(org_id, emp_id, work_date)` — fast **who worked on what & how much** reports.
- `(task_id, emp_id)` — fast **per-employee time on a task** (also powers `minutes_spent_by_prev` on handoffs).
- Service-level rule (inside transaction):
  - Daily total across all tasks for `(timesheet_id, work_date)` `<= 1440` min (24h).
  - Keep `timesheets.total_minutes` and `tasks.logged_minutes` in sync atomically (adjust by `new_minutes - old_minutes`).

---

## 7. `timesheet_audit_logs`

Immutable trail of every timesheet state transition for compliance and dispute resolution.

| Column | Type | Constraints / Notes |
|---|---|---|
| `log_id` | int | PK |
| `timesheet_id` | int | NOT NULL, FK → `timesheets.timesheet_id` |
| `actor_id` | int | NOT NULL, FK → `employees.emp_id` |
| `action` | varchar(30) | NOT NULL (`'submitted'`, `'delegated'`, `'approved'`, `'rejected'`, `'task_auto_approved'`) |
| `comment` | varchar(500) | nullable |
| `created_at` | timestamptz | NOT NULL, server default `now()` |

**Indexes:**
- `(timesheet_id, created_at ASC)`

---

## Manager Reporting Queries (all fast on these 7 tables)

| Manager Question | Computed From |
|---|---|
| **Who is working on what & how much?** | `timesheet_entries` grouped by `(emp_id, project_id, task_id)` filtered by `(org_id, work_date BETWEEN ...)` |
| **Billable vs. non-billable time** | `SUM(minutes)` on `timesheet_entries` grouped by `work_type` (uses snapshotted `work_type` + `(org_id, work_date, work_type)` index) |
| **Estimate vs. logged (Jira-style)** | `tasks.logged_minutes` vs `tasks.estimated_minutes` (+ overrun = `logged_minutes - estimated_minutes`) |
| **Task handoff history & time per owner** | `task_handoffs` ordered by `created_at` (shows `from → to`, `reason`, `minutes_spent_by_prev`) |
| **Over-performer vs. under-performer signals** | Objective metrics per employee over a date range: (1) **Utilization** = `total_minutes / expected_minutes` (default `2400` min/wk = 40h, configurable later on `organizations`), (2) **Billable %** = `billable_minutes / total_minutes`, (3) **Estimate accuracy** = `SUM(estimated_minutes) / SUM(logged_minutes)` on `done` tasks, (4) **On-time completion %** = tasks completed `<= deadline`, (5) **Handoff count** = incomplete tasks passed off in `task_handoffs` |

---

## State Machine & Concurrency Rules

```text
draft ──(submit)──► submitted ──(approve)──► approved (permanently locked)
  ▲                     │
  │                     ├──(delegate, 1-step)──► submitted (new approver_id, delegated_from_id set)
  │                     │
  └────(reject + reason)┘
```

- **Entry edits:** allowed only when `timesheets.status IN ('draft', 'rejected')`.
- **Race protection:** `submit`, `approve`, `reject`, and `delegate` use `SELECT ... FOR UPDATE` on the `timesheets` row.
- **Auto-approve on timesheet approval:** inside the same transaction as `status = 'approved'`, update all linked `tasks` where `approval_status = 'pending'` to `approved` (`approved_by = approver`, `approved_at = now()`) and append `task_auto_approved` audit rows.
- **No-manager users (`manager_id IS NULL`, e.g. Admin):** timesheets are optional; handle explicitly on submit (route to another active org admin or reject with `400`).
- **Delegation:** max 1-step (`delegated_from_id IS NULL`), only to `approver.manager_id` (same org, not deleted).

---

## Scaling Plan (1M Users)

- **Bounded timesheets:** ~52 rows/employee/year → easy to range-partition by `week_start` year later.
- **Unbounded tasks & entries:** partial index on active tasks, cursor pagination (`LIMIT 25–50`), `?q=` search (upgrade to `pg_trgm` / OpenSearch when needed), range-partition `timesheet_entries` by `work_date` month/year at high scale.
- **Zero wasted joins on lists/reports:** `timesheets.total_minutes`, `tasks.logged_minutes`, and `timesheet_entries.(org_id, emp_id, work_type)` make list screens and manager reports single-index aggregations.
- **Optional future addition:** `organizations.weekly_target_minutes` (default `2400`) when configurable workweeks are needed, and `project_members` when restricted client projects are needed.
