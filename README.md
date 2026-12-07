# Lead Manager

A small full-stack app for capturing and tracking sales leads: Flask REST API, SQLite database, and a
dependency-free JavaScript frontend served by the same app.

## Features

**Required**
- Add a lead: name, email, phone, company, source (dropdown), status (New / Contacted / Qualified / Lost)
- Leads table with colour-coded status badges (the status text is always shown too, so it doesn't rely on colour alone)
- Edit a lead and update its status
- Delete with a confirmation dialog
- Search (name, email, company) and filter by status
- Validation on both the frontend (instant feedback) and the backend (source of truth)

**Bonus (all done)**
- Signup / login; each user sees only their own leads
- Sorting (click a column header) and pagination
- Dashboard counts per status (click a tile to filter by it)
- Automated API tests (35 tests, `pytest`)
- Login rate limiting (five failed attempts per IP/email pair within 15 minutes)
- GitHub Actions CI for automated testing on pushes and pull requests

Not done: live deployment (see "Deploying" below for how I would do it).

## Run locally

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # optional; set SECRET_KEY
python run.py                                         # http://127.0.0.1:5000
```

`run.py` reads real environment variables (it doesn't load `.env` itself, to avoid an extra dependency), so to
use the file: `set -a; source .env; set +a` before `python run.py`. Without `SECRET_KEY` a random one is
generated at startup (fine for dev; sessions reset on restart). The SQLite file and tables are created automatically
on first start.

Run the tests:

```bash
python -m pytest
```

## Tech choices

| Layer | Choice | Why |
|---|---|---|
| Backend | Python + Flask | Small, explicit, easy to read end to end. Blueprints keep auth and leads separate. |
| Database | SQLite | Zero setup, so reviewers can run it in one command. Raw parameterised SQL is enough for two tables. |
| Frontend | Vanilla JS (ES modules) + CSS | No build step or `node_modules`. About 300 lines of JS. |
| Tests | pytest + Flask test client | Each test gets a fresh temp database. |

This is not the React/Node stack listed in the brief. I chose Flask because I could run and test the whole app with
no package installs, and the brief says a different stack is fine as long as it's explained. The API is plain
JSON/REST, so a React frontend could be swapped in without changing the backend.

## API

All `/api/leads*` routes require login (session cookie). Errors are always `{"error": {"message": "...", "fields": {...}}}`.

| Method | Path | Notes |
|---|---|---|
| POST | `/api/auth/signup` · `/api/auth/login` · `/api/auth/logout` | `GET /api/auth/me` returns the current user |
| GET | `/api/meta` | Status and source options (single source of truth for dropdowns) |
| GET | `/api/leads` | Query: `q`, `status`, `sort` (name, company, status, source, created_at), `order` (asc/desc), `page`, `per_page` (max 100) |
| POST | `/api/leads` | 201 on success, 422 with per-field errors |
| GET / PUT / DELETE | `/api/leads/<id>` | 404 if the lead doesn't exist **or belongs to someone else** |
| GET | `/api/leads/stats` | `{total, by_status}` for the dashboard tiles |

## Design notes

- **Schema:** `users` 1—N `leads` (`ON DELETE CASCADE`). Status has a `CHECK` constraint. Indexes on
  `(user_id, status)`, `(user_id, name)` and `(user_id, created_at)` match the filter and sort paths, since every query
  is scoped to a user.
- **Authorisation:** every lead query includes `user_id`; other users' leads return 404 rather than 403 so IDs can't be probed. Covered by a test.
- **Security basics:** parameterised SQL everywhere; sort columns come from a whitelist, never from user input;
  `LIKE` wildcards in search are escaped; passwords hashed with Werkzeug (scrypt); login gives the same error for unknown
  email and wrong password; session cookie is HttpOnly + SameSite=Lax; the frontend builds DOM with `textContent`, so lead data can't inject HTML,- Login rate limiting blocks repeated failed attempts for 15 minutes; the limiter uses in-memory storage..
- **Pagination stability:** sorting adds `id` as a tie-breaker so rows don't jump between pages.
- **Error handling:** unknown routes, bad JSON and unexpected exceptions all return JSON (500s are logged but the details aren't leaked).
  The frontend shows a banner if the API is unreachable, handles session expiry by returning to login, and ignores
  out-of-order responses while typing in the search box.

## Assumptions

- **Required fields are name, email and source.** Status defaults to New. Phone and company are optional (phone is validated if given), since
  early-stage leads often lack them. Easy to tighten in `app/validation.py`.
- Search matches name, email and company (the brief asks for name or status; status has its own filter).
- Source options are a fixed list in `app/validation.py`.
- Email addresses aren't unique per user (the same person can legitimately be added twice); I'd add a duplicate warning rather than a hard block.
- Edits use a full `PUT` of all fields, not a partial `PATCH`.

## Deploying

A `Procfile` is included (`gunicorn run:app`). On Render/Railway: set `SECRET_KEY` and `SESSION_COOKIE_SECURE=1`,
and mount a persistent disk with `DATABASE_PATH` pointing at it, because SQLite on an ephemeral filesystem loses data on each deploy.
For anything beyond a demo I'd move to Postgres.

## What I'd improve with more time

- Browser-level end-to-end tests (Playwright) for the UI; right now only the API is automated-tested.
- Redis-backed rate limiting for multi-worker production deployments, plus CSRF protection.
- Migrations (Alembic) instead of `CREATE TABLE IF NOT EXISTS`, and Postgres for deployment.
- Notes / activity history per lead, CSV import/export, and duplicate detection.
- Move the frontend to React + TypeScript once it grows past a few screens.

## Note

Most proud of: the API's consistency. One error shape everywhere, whitelisted sorting, and per-user isolation tested directly.
Trickiest: keeping the UI honest under failure (stale responses while typing, a 401 mid-session, deleting the last row on a page).
