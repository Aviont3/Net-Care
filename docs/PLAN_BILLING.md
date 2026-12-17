# Net Care plan billing (providers paying Net Care)

How a provider pays Net Care for the app (issue #99), and the self-serve cancel
button (issue #82). This is separate from [family billing](BILLING.md), which is
the daycare billing parents.

It is **off until two keys are set**. Without them there is no plan card in
Settings, no banner and nothing is charged, so a server can run for free (for
example the first home daycare) by leaving them out.

## What the provider sees

- **30-day free trial, no card.** It starts the first time an admin opens the
  app with plan billing on. In the last 7 days admins see a banner on every
  page, and get an email 3 days before and on the day it ends.
- **Choose a plan** in Settings: Founding member $19/mo (Home limits, first 25
  providers, price kept for life), Home $29/mo or $290/yr, Center $79/mo or
  $790/yr plus $1.50/mo ($15/yr) per child over 40. Payment is on Stripe's own
  checkout page. Trial days left carry over, so the card is charged only when
  the trial ends.
- **Change plan** (prorated), **Manage billing** (Stripe's page to update the
  card and download receipts) and **Past bills**.
- **Cancel plan**: one button, no phone call. The plan stays on until the end
  of the paid period, then stops. "Keep my plan" undoes it. Data export stays
  open before and after.
- **Failed payment**: admins get an email and a banner; Stripe retries.
- **Plan limits are soft.** Home over 16 children shows a warning suggesting
  Center; nobody is ever blocked from enrolling a child. Center is billed for
  the children enrolled; the daily job updates the count with no proration,
  so a change shows on the next bill.

Only admins see or change the plan. Staff get 403 from `/api/v1/plan`.

Prices live in `frontend/src/config/pricing.ts` (the pricing page) and
`backend/app/services/plan_catalog.py` (what Stripe charges). Change both;
a test fails if they disagree. A new price only applies to new subscribers:
existing ones keep the price they signed up at.

## Setup (Railway)

Use **Net Care's own Stripe account**, not the daycare's (the daycare's keys
are `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` for tuition).

1. In Net Care's Stripe account, Developers → API keys: copy the secret key
   into `NETCARE_STRIPE_SECRET_KEY` (start with `sk_test_...`).
2. Developers → Webhooks → Add endpoint:
   - URL: `https://<backend>/api/v1/payment-webhooks/netcare-plan`
   - Events: `checkout.session.completed`, `customer.subscription.created`,
     `customer.subscription.updated`, `customer.subscription.deleted`,
     `invoice.paid`, `invoice.payment_failed`
   - Copy the signing secret into `NETCARE_STRIPE_WEBHOOK_SECRET`.
3. Settings → Billing → Customer portal: save the default settings once
   (Stripe needs this before "Manage billing" works). Turning on "Update
   payment methods" and "Invoice history" is enough.
4. Optional: Settings → Billing → Subscriptions → retries and emails, to choose
   how often Stripe retries a failed card.
5. Keep `BILLING_SCHEDULER_ENABLED=true` (it also runs the plan's daily job:
   trial emails and the Center child count), plus `FRONTEND_URL` and SendGrid.

Products and prices are created in Stripe automatically on first checkout (by
lookup key), so there is nothing to set up in the Products page.

## How it works

- One row in `provider_subscriptions` per server (each server is one provider).
- Only the signed webhook changes the plan's status. Every Net Care server
  shares the one Stripe account, so each server ignores events for customers
  and subscriptions that aren't its own.
- The founding counter counts live founding subscriptions in Stripe across all
  servers (cached 10 minutes). If Stripe can't be reached the offer is hidden
  rather than oversold. A cancelled founding plan frees its spot.

## Known limits

- Stripe allows 16 webhook endpoints per account, so the one-server-per-provider
  setup tops out at 16 paying providers on one account. Past that, plan billing
  should move to one central Net Care service.
- Nothing is locked when a trial ends or a card fails: the app shows a banner
  and emails admins. Whether to lock the app (for example read-only after a
  grace period) is a product decision still open.
- No sales tax is collected (Stripe Tax can be turned on later).
- Multi-site is "contact us": set those up by hand in Stripe.
