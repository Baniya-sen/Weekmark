# v1 identity schema

Login and organizations only. Tasks, projects, and timesheets come later.

Ids are normal unique ids (`BIGSERIAL` or UUID). Hashing an id does not make lookup faster. Indexes do.

## organizations

| Field | Type | Rules |
|---|---|---|
| id | id | primary key |
| name | text | required, not unique |
| domain | text | required, unique, stored lowercase, example `acme.com` |
| registered_email | text | required, the email that created the org |
| verified | boolean | required, default false, true after the creator verifies email |
| industry | text | optional, example `IT` |
| location | text | optional |
| phone | text | optional |
| created_at | timestamptz | required |

No org password. No RSA key. No employee count. No live admin name on this row.

## employees

Person and employee are the same row.

| Field | Type | Rules |
|---|---|---|
| id | id | primary key |
| org_id | id | required, foreign key to organizations.id, **not unique** |
| email | text | required, unique, stored lowercase |
| password_hash | text | empty until first login sets the password |
| name | text | required |
| role | text | required: `employee`, `manager`, or `admin` |
| label | text | optional: `PM`, `RM`, or empty. Label only, not a role |
| manager_id | id | foreign key to employees.id. Empty for admin |
| status | text | required: `invited`, `active`, or `deleted` |
| invite_expires_at | timestamptz | required while `invited` |
| created_at | timestamptz | required |

One employee belongs to one org at a time. Many employees share one `org_id`.

`manager_id` must be an employee in the same org. Admin has `manager_id` empty.

## sessions

| Field | Type | Rules |
|---|---|---|
| id | id | primary key, stored in the cookie |
| employee_id | id | required, foreign key to employees.id |
| expires_at | timestamptz | required |
| created_at | timestamptz | required |

Logout deletes the session row.

## email_verifications

| Field | Type | Rules |
|---|---|---|
| id | id | primary key |
| employee_id | id | required, foreign key to employees.id |
| token_hash | text | required, unique. Store the hash, not the raw token |
| expires_at | timestamptz | required |
| used_at | timestamptz | empty until the link is used |
| created_at | timestamptz | required |

## Rules the database should enforce

- `organizations.domain` unique
- `employees.email` unique
- `employees.org_id` references `organizations.id`
- `employees.manager_id` references `employees.id`
- `sessions.employee_id` references `employees.id`
- `email_verifications.employee_id` references `employees.id`

## Rules the application should enforce

- Org signup email domain must match `organizations.domain`
- Public domains such as `gmail.com` cannot create an org
- Only admin can add employees
- Invited user must verify email and set password before `invite_expires_at`
- If the invite expires, admin adds the employee again
- Deleted employees cannot log in
- A request may only read or write rows for the logged-in employee’s `org_id`

## Out of v1 identity

Tasks, projects, timesheets, gender, address, extra hashes, stored hour totals.
