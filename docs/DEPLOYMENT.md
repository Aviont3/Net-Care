# CI/CD and deployment

Going live for the first time? Start with the checklist in [LAUNCH.md](LAUNCH.md).

Pipeline: `.github/workflows/ci-cd.yml`. Hosting (issue #20): backend on **Railway**, frontend on **Vercel**.

## What runs when

| Trigger | Jobs |
|---|---|
| Pull request (any branch) | Backend tests, migrations on Postgres, backend Docker build, frontend build |
| Push to `main` | All of the above, then deploy backend to Railway, then deploy frontend to Vercel |
| Manual (`workflow_dispatch`) | CI only (deploys run only for pushes to `main`) |

CI jobs:

- **Backend tests (incl. security)**: runs `tests/security` (parent/staff access control and OWASP checks) as its own step, then the full pytest suite. Tests use in-memory SQLite and dummy API keys.
- **Migrations on Postgres**: runs `alembic upgrade head` on an empty Postgres 16, then `downgrade base` and `upgrade head` again, so a broken migration fails the PR, not the deploy.
- **Backend Docker image builds**: builds `daycare-management-system/backend/Dockerfile` (the image Railway runs).
- **Frontend typecheck + build**: `npm ci && npm run build` (`tsc` then `vite build`). The project has no ESLint config yet, so there is no lint step.

Deploys only start after every CI job passes. Until the secrets below exist, the deploy jobs print a notice and skip, so CI stays green.

## One-time setup

### 1. Railway (backend)

1. Create a project with a **PostgreSQL** database and an empty service for the API. Don't connect the service to the GitHub repo: GitHub Actions deploys it after tests pass, and an auto-deploy would bypass the tests.
2. In the API service settings, set **Healthcheck Path** to `/api/v1/health`.
3. Photos: set `STORAGE_BACKEND=s3` and the `S3_*` variables so uploads go to a private bucket (see [LAUNCH.md](LAUNCH.md#photo-storage)). Without that, photos live on the container disk and are lost on every deploy.
4. Set the service variables (see the list below). Use a reference to the database for `DATABASE_URL` (`${{Postgres.DATABASE_URL}}`).
5. Create a **project token** for the production environment (Project Settings → Tokens).

The Dockerfile runs `alembic upgrade head` before starting uvicorn on `$PORT`, so migrations apply on every deploy.

Backend variables:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Railway Postgres reference |
| `SETUP_TOKEN` | Long random string that protects creating the first admin (see LAUNCH.md) |
| `SECRET_KEY`, `REFRESH_SECRET_KEY` | Two different long random strings; the server won't start with sample or short ones (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `ENVIRONMENT` | `production` |
| `DEBUG` | `false` |
| `BACKEND_CORS_ORIGINS` | The Vercel production URL, for example `https://app.netcare.app` (comma-separated if several). The CSRF check uses this list too. |
| `OPENAI_API_KEY`, `SENDGRID_API_KEY` | Required by settings |
| `SENDGRID_FROM_EMAIL`, `TWILIO_*`, `AWS_*`, `DAYCARE_*`, `DCFS_LICENSE_NUMBER` | As needed (see `backend/.env.example`) |
| `EMAIL_BACKEND` | `sendgrid` to really send enrollment emails (default `console` only logs them) |
| `PUBLIC_APP_URL` | The Vercel production URL; used for the parent waitlist status links in emails |
| `CENTER_TIMEZONE` | Time zone for tour and offer times shown to families (default `America/Chicago`) |
| `STORAGE_BACKEND`, `S3_*` | `s3` plus bucket settings for durable photo storage (see LAUNCH.md) |
| `MAINTENANCE_SCHEDULER_ENABLED` | `true` to run the daily privacy jobs (access alerts, log retention, photo purge) |
| `ENROLLMENT_SCHEDULER_ENABLED` | `true` to expire waitlist offers and send offer reminders, tour reminders and monthly waitlist check-ins on their own (admins can also run it from the Waitlist page) |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | Turn on push notifications. Generate once with `python scripts/generate_vapid_keys.py` and keep them (new keys switch every device's notifications off). Push stays off while either is empty. See `docs/PUSH_NOTIFICATIONS.md` |
| `VAPID_SUBJECT` | `mailto:` address the push services can contact, for example `mailto:support@yourdomain.com` |

### 2. Vercel (frontend)

1. Import the repo as a project and set **Root Directory** to `daycare-management-system/frontend` (framework: Vite).
2. Add the production env var `VITE_API_URL` = the Railway API URL (for example `https://api.netcare.app`).
3. `frontend/vercel.json` turns off Vercel's own Git deploys for `main` (Actions deploys it after tests), keeps preview deploys for PRs, and rewrites all paths to `index.html` so React Router deep links work.
4. Create an access token (Account Settings → Tokens). Get the org and project ids from Project Settings, or from `.vercel/project.json` after running `vercel link` locally.

### 3. GitHub

Create an environment named **production** (Settings → Environments). You can add required reviewers there if you want a manual approval before each deploy. Then add:

| Kind | Name | Value |
|---|---|---|
| Secret | `RAILWAY_TOKEN` | Railway project token |
| Variable | `RAILWAY_SERVICE` | API service name or id |
| Variable | `PRODUCTION_API_URL` | Public API URL, used for the post-deploy health check (optional) |
| Secret | `VERCEL_TOKEN` | Vercel access token |
| Variable | `VERCEL_ORG_ID` | Vercel team/user id |
| Variable | `VERCEL_PROJECT_ID` | Vercel project id |

Optionally protect `main` (Settings → Branches) and require the four CI checks before merging.

## Running CI checks locally

```bash
cd daycare-management-system/backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
DATABASE_URL=sqlite:///./ci.db SECRET_KEY=dev OPENAI_API_KEY=x SENDGRID_API_KEY=x ENVIRONMENT=test DEBUG=false python -m pytest -q

cd ../frontend && npm ci && npm run build
```

Use Python 3.12: the pinned `psycopg2-binary==2.9.9` doesn't install on 3.13.

## Rollback

- Backend: in Railway, open the service's Deployments and redeploy the last good one. If the bad release included a migration, check whether its `downgrade()` is safe before running `alembic downgrade -1`.
- Frontend: in Vercel, promote the previous production deployment ("Instant Rollback").
- Or revert the commit on `main`; the pipeline redeploys the reverted code.
