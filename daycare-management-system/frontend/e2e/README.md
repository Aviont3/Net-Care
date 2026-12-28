# End-to-end tests (Playwright)

Real browser, real FastAPI backend, throwaway Postgres database. Every run wipes
the database and seeds fixed accounts (`backend/scripts/seed_e2e.py`).

## What is covered

| Spec | Flow |
| --- | --- |
| `auth.spec.ts` | Staff and parent sign-in, wrong password, signed-out redirect |
| `access-control.spec.ts` | Parents can't open staff pages; staff can't open admin Settings; parent A can't read parent B's child through the API |
| `kiosk.spec.ts` | Leaving the kiosk needs a password. Manual kiosk check-in/out, and QR check-in with a fake camera showing a family's code |
| `pickup.spec.ts` | Parent signs for someone else and they leave with the code; front desk asks and the parent signs or declines; written permission on paper |
| `quick-log.spec.ts` | Pick a child, tap a quick-log button, see "Logged …" |
| `cacfp.spec.ts` | CACFP claims page with the claim-ready checklist |
| `settings.spec.ts` | "Export all data" downloads a ZIP; CSV family import preview + import |
| `plan.spec.ts` | Net Care plan card (API stood in): trial banner, plan choices, cancel and undo |
| `parent-portal.spec.ts` | Parent sees their child and their check-in QR code |
| `usability.spec.ts` | Session renewal, child contacts, check-in from Attendance, phone layouts, staff and parent account links |
| `family-comms.spec.ts` | Staff calendar month/week views; admin closure reaches the parent as an alert and calendar entry; parent absence shows on the staff calendar; parent ↔ center messaging |

## Run locally

One-time setup:

```bash
# A Postgres database whose name contains "e2e" (the seed refuses any other name)
createuser -s netcare --pwprompt          # password: netcare
createdb -O netcare netcare_e2e

# Backend deps in a venv (Python 3.12)
cd daycare-management-system/backend
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt

# Frontend deps + Chromium
cd ../frontend
npm install
npx playwright install chromium
```

Each run:

```bash
cd daycare-management-system/frontend
E2E_PYTHON=../backend/.venv/bin/python npm run test:e2e      # headless
E2E_PYTHON=../backend/.venv/bin/python npm run test:e2e:ui   # watch it in the Playwright UI
npx playwright show-report                                   # last HTML report
```

Playwright starts the backend on **:8001** and the frontend on **:5174**, so your
normal dev servers on :8000/:5173 (and your dev database) are never touched.

Settings you can override: `E2E_DATABASE_URL`, `E2E_PYTHON`, `E2E_API_URL`, `E2E_APP_URL`.

## CI

`.github/workflows/e2e.yml` runs the suite on every pull request and push to
`main` with a Postgres 16 service. On failure, download the `playwright-report`
artifact from the run and open it with `npx playwright show-report <folder>`
(traces show every step, network call and a screenshot).

## Writing a test

- Start signed in with `test.use({ storageState: authFile('staff') })`
  (`admin`, `staff`, `parentA`, `parentB`, `parentC`).
- Seeded data lives in `e2e/accounts.ts`; add anything new to the seed script
  and to that file together.
- Tests run one at a time against one database, so a test that changes data
  (attendance, imports) should use its own child or family.
