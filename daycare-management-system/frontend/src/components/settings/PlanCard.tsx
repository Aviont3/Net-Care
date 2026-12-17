import React, { useCallback, useEffect, useState } from 'react';
import {
  planService,
  type PlanInterval,
  type PlanInvoice,
  type PlanOption,
  type PlanStatus,
} from '@/services/planService';
import { clearPlanBannerCache } from '@/components/layout/PlanBanner';

const money = (n: number) =>
  n.toLocaleString('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: n % 1 ? 2 : 0 });

const day = (iso?: string | null) =>
  iso
    ? new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`).toLocaleDateString('en-US', {
        month: 'long', day: 'numeric', year: 'numeric',
      })
    : '';

const per = (i: PlanInterval) => (i === 'year' ? '/yr' : '/mo');

const errorText = (e: unknown, fallback: string) =>
  (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail || fallback;

/** The provider's own Net Care plan: trial, pick a plan, change, cancel (#99, #82). */
export const PlanCard: React.FC = () => {
  const [data, setData] = useState<PlanStatus | null>(null);
  const [invoices, setInvoices] = useState<PlanInvoice[]>([]);
  const [interval, setBillingInterval] = useState<PlanInterval>('month');
  const [changing, setChanging] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(() => {
    const p = new URLSearchParams(window.location.search).get('plan');
    if (p === 'success') return { ok: true, text: 'Thank you! Your plan is set up. It can take a minute to show here.' };
    if (p === 'cancelled') return { ok: false, text: 'Checkout was closed before finishing. Nothing was charged.' };
    return null;
  });

  const load = useCallback(() => {
    planService
      .status()
      .then((s) => {
        setData(s);
        if (s.interval) setBillingInterval(s.interval);
        clearPlanBannerCache();
        if (s.enabled && (s.has_plan || s.status === 'canceled')) {
          planService.invoices().then(setInvoices).catch(() => setInvoices([]));
        }
      })
      .catch(() => setData({ enabled: false }));
  }, []);

  useEffect(load, [load]);

  if (!data || !data.enabled) return null;

  const run = async (key: string, fn: () => Promise<unknown>, fallback: string) => {
    setBusy(key);
    setNote(null);
    try {
      await fn();
    } catch (e) {
      setNote({ ok: false, text: errorText(e, fallback) });
    } finally {
      setBusy(null);
    }
  };

  const choose = (o: PlanOption) =>
    run(`choose-${o.plan}-${o.interval}`, async () => {
      if (data.has_plan) {
        const s = await planService.change(o.plan, o.interval);
        setData(s);
        setChanging(false);
        setNote({ ok: true, text: `You're now on ${o.name}, billed ${o.interval}ly.` });
        clearPlanBannerCache();
      } else {
        const { url } = await planService.checkout(o.plan, o.interval);
        window.location.assign(url);
      }
    }, 'Could not open checkout. Please try again.');

  const openPortal = () =>
    run('portal', async () => {
      const { url } = await planService.portal();
      window.location.assign(url);
    }, 'Could not open the billing page.');

  const cancel = () => {
    if (!window.confirm(`Cancel your Net Care plan? It stays on until ${day(data.current_period_end)}, then stops. You can export your data any time.`)) return;
    run('cancel', async () => {
      setData(await planService.cancel());
      setNote({ ok: true, text: 'Your plan is cancelled. You will not be charged again.' });
      clearPlanBannerCache();
    }, 'Could not cancel. Please try again.');
  };

  const resume = () =>
    run('resume', async () => {
      setData(await planService.resume());
      setNote({ ok: true, text: 'Your plan will keep going.' });
    }, 'Could not undo the cancellation.');

  const options = (data.options || []).filter((o) => o.interval === interval || (o.plan === 'founding' && interval === 'month'));
  const showOptions = !data.has_plan || changing;

  return (
    <section className="max-w-4xl bg-white rounded-xl border border-gray-100 shadow-sm p-6" aria-labelledby="plan-heading">
      <h2 id="plan-heading" className="text-lg font-semibold text-gray-900">Your Net Care plan</h2>

      <div className="mt-2 text-sm text-gray-700">
        {data.status === 'trialing' && !data.has_plan && (
          <p>
            Free trial: <strong>{data.trial_days_left} day{data.trial_days_left === 1 ? '' : 's'} left</strong> (ends{' '}
            {day(data.trial_ends_at)}). No card needed until you choose a plan.
          </p>
        )}
        {data.status === 'trial_ended' && <p>Your free trial ended on {day(data.trial_ends_at)}. Choose a plan to keep going.</p>}
        {data.status === 'canceled' && <p>Your plan has ended. Your records are still here and you can export them below.</p>}
        {data.has_plan && (
          <p>
            <strong>{data.plan_name}</strong>, billed {data.interval}ly.{' '}
            {data.status === 'trialing' && <>Your card is charged when the trial ends on {day(data.trial_ends_at)}. </>}
            {data.cancel_at_period_end ? (
              <span className="text-amber-700">Cancelled: stays on until {day(data.current_period_end)}, then stops.</span>
            ) : (
              data.current_period_end && data.status !== 'trialing' && <>Next bill on {day(data.current_period_end)}.</>
            )}
          </p>
        )}
        {(data.status === 'past_due' || data.status === 'unpaid') && (
          <p className="mt-1 text-red-700">Your last payment didn't go through. Update your card with Manage billing.</p>
        )}
        {data.warning && <p className="mt-1 text-amber-700">{data.warning}</p>}
      </div>

      {note && <p className={`mt-3 text-sm ${note.ok ? 'text-green-700' : 'text-red-700'}`}>{note.text}</p>}

      {data.has_plan && (
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" onClick={openPortal} disabled={!!busy}
            className="px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
            {busy === 'portal' ? 'Opening…' : 'Manage billing (card, receipts)'}
          </button>
          {!data.cancel_at_period_end && (
            <button type="button" onClick={() => setChanging((v) => !v)} disabled={!!busy}
              className="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
              {changing ? 'Keep current plan' : 'Change plan'}
            </button>
          )}
          {data.cancel_at_period_end ? (
            <button type="button" onClick={resume} disabled={!!busy}
              className="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
              {busy === 'resume' ? 'Saving…' : 'Keep my plan'}
            </button>
          ) : (
            <button type="button" onClick={cancel} disabled={!!busy}
              className="px-4 py-2 rounded-lg border border-red-200 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50">
              {busy === 'cancel' ? 'Cancelling…' : 'Cancel plan'}
            </button>
          )}
        </div>
      )}

      {showOptions && (
        <div className="mt-5">
          <div className="inline-flex rounded-lg border border-gray-200 p-0.5 text-sm" role="group" aria-label="Billing period">
            {(['month', 'year'] as PlanInterval[]).map((i) => (
              <button key={i} type="button" onClick={() => setBillingInterval(i)} aria-pressed={interval === i}
                className={`px-3 py-1 rounded-md ${interval === i ? 'bg-gray-900 text-white' : 'text-gray-700'}`}>
                {i === 'month' ? 'Monthly' : 'Yearly (2 months free)'}
              </button>
            ))}
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            {options.map((o) => (
              <div key={`${o.plan}-${o.interval}`} className={`rounded-lg border p-4 ${o.plan === 'founding' ? 'border-primary-300 bg-primary-50' : 'border-gray-200'}`}>
                <p className="font-semibold text-gray-900">{o.name}</p>
                <p className="mt-1 text-2xl font-bold text-gray-900">
                  {money(o.price)}<span className="text-sm font-normal text-gray-500">{per(o.interval)}</span>
                </p>
                <p className="mt-1 text-xs text-gray-600">
                  Up to {o.included_children} children
                  {o.extra_child_price != null && `, then ${money(o.extra_child_price)} per child${per(o.interval)}`}.
                  {o.plan === 'founding' && data.founding?.spots_left != null && ` Price kept for life. ${data.founding.spots_left} of ${data.founding.spots} spots left.`}
                </p>
                {o.estimated_total !== o.price && (
                  <p className="mt-1 text-xs text-gray-600">With {data.children_enrolled} children: {money(o.estimated_total)}{per(o.interval)}</p>
                )}
                {o.warning && <p className="mt-1 text-xs text-amber-700">{o.warning}</p>}
                <button type="button" onClick={() => choose(o)} disabled={!!busy || o.current}
                  className="mt-3 w-full px-3 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
                  {o.current ? 'Current plan' : busy === `choose-${o.plan}-${o.interval}` ? 'Opening…' : data.has_plan ? 'Switch to this plan' : 'Choose'}
                </button>
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-gray-500">
            {data.has_plan
              ? 'Switching takes effect now; the difference is added to or taken off your next bill.'
              : `Payment is handled by Stripe. ${data.status === 'trialing' ? 'Trial days you have left carry over: nothing is charged until the trial ends. ' : ''}Month to month, cancel any time from this page.`}
          </p>
        </div>
      )}

      {invoices.length > 0 && (
        <div className="mt-5">
          <h3 className="text-sm font-semibold text-gray-900">Past bills</h3>
          <table className="mt-2 w-full text-sm">
            <tbody>
              {invoices.map((inv) => (
                <tr key={inv.id} className="border-t border-gray-100">
                  <td className="py-2 text-gray-700">{day(inv.date)}</td>
                  <td className="py-2 text-gray-700">{money(inv.amount)}</td>
                  <td className="py-2 capitalize text-gray-600">{inv.status}</td>
                  <td className="py-2 text-right">
                    {inv.url && <a href={inv.url} target="_blank" rel="noreferrer" className="text-primary-700 hover:underline">View</a>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
