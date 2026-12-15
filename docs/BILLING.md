# Family billing

How Net Care bills families for care (issue #40). This is the daycare billing
parents; it is separate from Net Care's own subscription pricing for providers.

## What works with no setup

- **Tuition plans** per child: weekly, every two weeks, or monthly.
- **Monthly invoices**, one per family (siblings share one bill, sent to the
  primary parent). Running a month twice never double-bills.
- **Sibling discount**: percent or flat amount off every child after the
  first. The child with the highest tuition pays full price.
- **Subsidies and vouchers** (for example Illinois CCAP): a fixed amount or a
  percent of a child's tuition, shown as a credit so the family owes only
  their share. The Subsidies tab totals what to collect from each agency.
- **Late fees**: flat or percent of the balance, added once per invoice after
  a grace period.
- **Payments recorded by hand** (cash, check, other), with emailed receipts.
  Payments can be voided (bounced check, typo) and the invoice reopens.
- **One-off fees and credits** on any invoice (registration, snow day credit).
- **Parent portal**: families see their invoices, balance and payment history.

Admins use **Billing** in the sidebar. Staff and parents can't reach the
admin billing pages or API.

## Settings to add on the server (Railway)

| Variable | What it does |
| --- | --- |
| `BILLING_SCHEDULER_ENABLED=true` | Runs the daily job: creates and emails invoices on the billing day, and applies late fees. Without it, use "Create and email invoices" and "Apply late fees now" on the Billing page. |
| `FRONTEND_URL` | The app's public address (the Vercel URL). Used for links in invoice emails and for returning parents after paying. |
| `EMAIL_BACKEND=sendgrid` + `SENDGRID_API_KEY` | Actually delivers invoice and receipt emails. With the default `console`, emails are only logged. |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | Turn on online card and ACH payments (below). |
| `STRIPE_PAYMENT_METHODS` | Defaults to `card,us_bank_account`. Use `card` to offer cards only. |

## Turning on online payments (Stripe)

1. Create a Stripe account for the daycare and finish its business
   verification. Turn on "ACH Direct Debit" under Payment methods if you
   want bank payments (they cost less than cards and take a few days).
2. Developers → API keys: copy the **secret key** into `STRIPE_SECRET_KEY`.
   Use the `sk_test_...` key first to try it with Stripe's test cards.
3. Developers → Webhooks → Add endpoint:
   - URL: `https://<your backend>/api/v1/payment-webhooks/stripe`
   - Events: `checkout.session.completed`,
     `checkout.session.async_payment_succeeded`,
     `checkout.session.async_payment_failed`
   - Copy the signing secret (`whsec_...`) into `STRIPE_WEBHOOK_SECRET`.
4. Redeploy. The Billing settings tab shows "on (Stripe)" and parents get a
   "Pay online" button on open invoices.

Parents pay on Stripe's own checkout page, so no card or bank details touch
Net Care. Only the signed webhook marks money as received. Card payments show
as paid right away; ACH shows "processing" until the bank confirms. Refunds
are done in the Stripe dashboard.

## Not included yet

- Saved cards and autopay (charging a family automatically each month).
- Recording payments received from subsidy agencies against their totals.
- Partial-month proration when a child starts or leaves mid-month (set the
  plan's start or end date, or add a credit by hand).
