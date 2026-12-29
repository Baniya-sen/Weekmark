# Agent Guidelines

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
