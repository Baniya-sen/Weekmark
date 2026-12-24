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

**Decision:** Four tables: `organizations`, `employees`, `sessions`, `email_verifications`. Details in `docs/schema-v1-identity.md`.

**Why:** Org, person, login session, and email verify are separate facts. Tasks wait until login works. Ids are normal unique ids, not hashes. Domain is unique. Employee email is unique. Password hash stays empty until first login.
