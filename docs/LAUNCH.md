# Launch checklist

Everything needed to take Net Care from "green CI" to "first family on the live site".
How the pipeline itself works is in [DEPLOYMENT.md](DEPLOYMENT.md); billing details are in [BILLING.md](BILLING.md) and [PLAN_BILLING.md](PLAN_BILLING.md).
Board issue: #97 (go-live setup).

Work top to bottom. Each section says **where** the setting lives.

## 1. GitHub (Settings → Environments → `production`)

| Kind | Name | Value |
|---|---|---|
| Secret | `RAILWAY_TOKEN` | Railway project token (production environment) |
| Variable | `RAILWAY_SERVICE` | Name or id of the API service |
| Variable | `PRODUCTION_API_URL` | Public API URL, e.g. `https://api.yourdomain.com` (post-deploy health check) |
| Secret | `VERCEL_TOKEN` | Vercel access token |
| Variable | `VERCEL_ORG_ID` | Vercel team/user id |
| Variable | `VERCEL_PROJECT_ID` | Vercel project id |

Until these exist the deploy jobs skip (issue #20).

## 2. Rotate old secrets

The `.env` files that used to be in git (removed in PR 75) are in the repo history. Treat every key that was ever in them as public:

- [ ] New `SECRET_KEY` and `REFRESH_SECRET_KEY` (two different values: `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- [ ] Make the GitHub repository private
- [ ] New OpenAI key, SendGrid key, Twilio token, AWS keys if any were real
- [ ] New database password if a real one was committed

## 3. Railway API service variables

### Required

| Variable | Value |
|---|---|
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` |
| `SECRET_KEY`, `REFRESH_SECRET_KEY` | From step 2 |
| `SETUP_TOKEN` | A long random string, used once to create the first admin (below). Remove it afterwards |
| `ENVIRONMENT` | `production` |
| `DEBUG` | `false` |
| `BACKEND_CORS_ORIGINS` | Frontend URL(s), e.g. `https://app.yourdomain.com` (also used by the CSRF check) |
| `FRONTEND_URL` | Frontend URL; where parents land after paying, and invoice-email links |
| `PUBLIC_APP_URL` | Frontend URL; waitlist status links in emails |
| `OPENAI_API_KEY` | Real key (AI daily reports). Settings won't load without some value |
| `SENDGRID_API_KEY` | Real key |
| `EMAIL_BACKEND` | `sendgrid` (the default `console` only logs emails) |
| `SENDGRID_FROM_EMAIL`, `SENDGRID_FROM_NAME` | A sender verified in SendGrid, e.g. `hello@yourdomain.com` |
| `DAYCARE_EMAIL` | Center inbox that receives parent message and absence notifications |
| `DAYCARE_NAME`, `DAYCARE_PHONE`, `DAYCARE_ADDRESS`, `DCFS_LICENSE_NUMBER` | The real home daycare's details |
| `CENTER_TIMEZONE` | `America/Chicago` (default) |

The server refuses to start in production if `SECRET_KEY` or `REFRESH_SECRET_KEY` is a sample value or shorter than 32 characters. `TRUSTED_IP_HEADER` is already set to `X-Real-IP` in the Dockerfile, which is right for Railway; change it on any other host.

### First admin account

```bash
curl -X POST https://api.yourdomain.com/api/v1/auth/setup \
  -H "Content-Type: application/json" -H "X-Setup-Token: $SETUP_TOKEN" \
  -d '{"email": "you@yourdomain.com", "password": "a long passphrase", "first_name": "First", "last_name": "Last"}'
```

It works only while no admin exists. If the database was ever loaded with the demo accounts (`admin@nettas.com`, `staff@nettas.com`, `parent@nettas.com`), delete them.

### Daily jobs (all run inside the API process, about hourly, and are safe to repeat)

| Variable | Value | What it does |
|---|---|---|
| `BILLING_SCHEDULER_ENABLED` | `true` | Generates invoices on the billing day, applies late fees |
| `ENROLLMENT_SCHEDULER_ENABLED` | `true` | Expires waitlist offers, sends offer/tour reminders and monthly check-ins |
| `MAINTENANCE_SCHEDULER_ENABLED` | `true` | Once a day after `MAINTENANCE_RUN_HOUR` (default 3 AM center time): unusual-access alerts, deletes access logs older than `ACCESS_LOG_RETENTION_DAYS`, deletes photos 90 days after a child's withdrawal |

The maintenance job runs the same code as `scripts/scan_access.py` and `scripts/purge_media.py`. If you'd rather run them as a Railway cron service instead, leave `MAINTENANCE_SCHEDULER_ENABLED=false` and create a service from the same image with schedule `0 9 * * *` (UTC) and start command `sh -c "python -m scripts.scan_access && python -m scripts.purge_media"`. Don't do both.

### Photo storage

Railway's disk is wiped on every deploy, so photos must go to a bucket. Any S3-compatible service works; Cloudflare R2 is the cheapest (no egress fees, 10 GB free).

1. Create a bucket (e.g. `netcare-uploads`). **Keep it private**: no public access, no public `r2.dev` URL. The app serves photos only through its own signed, expiring links.
2. Create an API token with *Object Read & Write* on that bucket only.
3. Set:

| Variable | R2 | AWS S3 |
|---|---|---|
| `STORAGE_BACKEND` | `s3` | `s3` |
| `S3_BUCKET` | bucket name | bucket name |
| `S3_ENDPOINT_URL` | `https://<account id>.r2.cloudflarestorage.com` | leave empty |
| `S3_REGION` | `auto` | e.g. `us-east-2` |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | token's keys | IAM user's keys |
| `S3_KEY_PREFIX` | optional, e.g. `prod` | optional |

4. If photos were already uploaded to the container disk, copy them once from a Railway shell before the next deploy: `python -m scripts.copy_uploads_to_bucket` (add `--dry-run` first to see the count).

### Privacy settings (decisions in #31)

| Variable | Default | Note |
|---|---|---|
| `ACCESS_LOG_RETENTION_DAYS` | `1095` (3 years, matches CACFP) | Set `365` if you choose 1 year, **and** change `accessLogRetentionYears` in `frontend/src/config/legal.ts` |
| `PARENT_FEED_DELAY_MINUTES` | `5` | Delay before staff entries reach parents |
| `BUSINESS_HOURS_START` / `_END` | `6` / `19` | Sensitive records opened outside these hours raise an alert |

### Payments (see BILLING.md)

| Variable | Value |
|---|---|
| `STRIPE_SECRET_KEY` | Live secret key (`sk_live_...`) |
| `STRIPE_WEBHOOK_SECRET` | From the webhook endpoint `https://<api>/api/v1/payment-webhooks/stripe` |
| `STRIPE_PAYMENT_METHODS` | `card,us_bank_account` |

### Net Care plan billing (providers paying for the app, see PLAN_BILLING.md)

These are Net Care's own Stripe account keys, not the daycare's.

| Variable | Value |
|---|---|
| `NETCARE_STRIPE_SECRET_KEY` | Net Care's live secret key |
| `NETCARE_STRIPE_WEBHOOK_SECRET` | From the webhook endpoint `https://<api>/api/v1/payment-webhooks/netcare-plan` |

Optional: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` for SMS.

## 4. Vercel project

| Variable | Value |
|---|---|
| `VITE_API_URL` | Public API URL |
| `VITE_IDLE_TIMEOUT_MINUTES` | Optional, default `15` |

`frontend/vercel.json` already serves `sw.js`, the manifest and `index.html` with `no-cache` (so app updates reach installed phones) and hashed `/assets/*` as immutable.

## 5. Domain

- [ ] Buy the domain; add `app.` (or the apex) in Vercel and `api.` as a custom domain on the Railway service
- [ ] Update `BACKEND_CORS_ORIGINS`, `FRONTEND_URL`, `PUBLIC_APP_URL`, `VITE_API_URL`, `PRODUCTION_API_URL` to the new URLs
- [ ] Authenticate the domain in SendGrid (SPF/DKIM) so emails don't land in spam
- [ ] Update the Stripe webhook URL if the API URL changed

## 6. Legal pages

`/terms` and `/privacy` are **drafts** (yellow banner). Before launch:

- [ ] Review both with a lawyer
- [ ] Fill in the bracketed blanks in `frontend/src/config/legal.ts` (legal business name, address, contact email, effective date)
- [ ] Set `accessLogRetentionYears`, `coppaConsent` and `mfa` there to match the #31 decisions
- [ ] Set `draft: false`

## 7. Before the first family

- [ ] Delete the test logins in `TEST_ACCOUNTS.md` (admin@nettas.com, staff@nettas.com, …) and any seed data. Never run `scripts/seed_e2e.py` against production
- [ ] Create the real admin account and change its password
- [ ] Load the real children, parents, staff, schedule and tuition plans (Settings → CSV import helps)
- [ ] Confirm waitlist rules, age groups, priority order and fees with the client (#98)
- [ ] Full test day on the live site: check-in, a meal, an activity photo (check it still shows after a redeploy), a message, an invoice and a CACFP claim
- [ ] Install the app on a phone from the live URL and check the icon

## Smoke checks after each deploy

- `GET https://<api>/api/v1/health` returns `{"status":"healthy"}`
- Railway logs show `Billing scheduler started`, `Enrollment scheduler started` and `Maintenance scheduler started`
- Next morning: logs show `Daily privacy upkeep: {...}`
