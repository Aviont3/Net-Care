import React, { useEffect, useState } from 'react';
import { errorText } from '@/utils/errors';
import { useSearchParams } from 'react-router-dom';
import {
  parentBillingService,
  fmtDate,
  money,
  METHOD_LABEL,
  type Invoice,
  type Payment,
} from '@/services/billingService';

/** The family's bills, payment history and the Pay online button. */
export const ParentBilling: React.FC = () => {
  const [params] = useSearchParams();
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [online, setOnline] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');
  const returned = params.get('payment');

  useEffect(() => {
    Promise.all([parentBillingService.invoices(), parentBillingService.payments(), parentBillingService.config()])
      .then(([inv, pay, cfg]) => { setInvoices(inv); setPayments(pay); setOnline(cfg.online_payments); })
      .catch(() => setError('Could not load your billing right now.'))
      .finally(() => setLoading(false));
  }, []);

  const balance = invoices.filter(i => i.status === 'open').reduce((s, i) => s + Number(i.balance_due), 0);

  const pay = async (invoice: Invoice) => {
    setBusy(invoice.id); setError('');
    try {
      const { url } = await parentBillingService.checkout(invoice.id);
      window.location.assign(url);
    } catch (e: any) {
      setError(errorText(e, 'Could not start the payment. Please try again.'));
      setBusy(null);
    }
  };

  if (loading) return null;
  if (invoices.length === 0 && payments.length === 0) return null;

  return (
    <section className="mb-6 rounded-2xl border border-gray-100 bg-white shadow-sm" aria-labelledby="billing-heading">
      <div className="flex items-center justify-between px-4 pt-4">
        <h2 id="billing-heading" className="font-semibold text-gray-900">Billing</h2>
        <div className="text-right">
          <p className="text-xs text-gray-500">Balance due</p>
          <p className="text-lg font-bold tabular-nums text-gray-900">{money(balance)}</p>
        </div>
      </div>

      {returned === 'success' && (
        <p className="mx-4 mt-3 rounded-lg bg-green-50 p-2 text-sm text-green-700">Thank you! Your payment was received. Bank payments can take a few days to show as paid.</p>
      )}
      {returned === 'cancelled' && (
        <p className="mx-4 mt-3 rounded-lg bg-gray-50 p-2 text-sm text-gray-600">Payment cancelled. Nothing was charged.</p>
      )}
      {error && <p className="mx-4 mt-3 rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}</p>}

      <ul className="mt-3 divide-y divide-gray-100">
        {invoices.map(inv => {
          const pending = inv.payments.some(p => p.status === 'pending');
          return (
            <li key={inv.id} className="px-4 py-3">
              <button className="flex w-full items-center justify-between text-left" onClick={() => setOpen(open === inv.id ? null : inv.id)}>
                <span>
                  <span className="block text-sm font-medium text-gray-900">{fmtDate(inv.period_start)} to {fmtDate(inv.period_end)}</span>
                  <span className="block text-xs text-gray-500">{inv.invoice_number} · due {fmtDate(inv.due_date)}</span>
                </span>
                <span className="text-right">
                  <span className="block text-sm font-semibold tabular-nums">{money(inv.status === 'open' ? inv.balance_due : inv.total)}</span>
                  <span className={`text-xs ${inv.status === 'paid' ? 'text-green-700' : pending ? 'text-blue-700' : 'text-amber-700'}`}>
                    {inv.status === 'paid' ? 'Paid' : pending ? 'Payment processing' : 'Due'}
                  </span>
                </span>
              </button>
              {open === inv.id && (
                <table className="mt-2 w-full text-xs text-gray-600">
                  <tbody>
                    {inv.line_items.map(li => (
                      <tr key={li.id}><td className="py-0.5 pr-2">{li.description}</td><td className="py-0.5 text-right tabular-nums">{money(li.amount)}</td></tr>
                    ))}
                    <tr className="font-medium text-gray-900"><td className="pt-1">Total</td><td className="pt-1 text-right tabular-nums">{money(inv.total)}</td></tr>
                  </tbody>
                </table>
              )}
              {inv.status === 'open' && !pending && Number(inv.balance_due) > 0 && (
                online ? (
                  <button disabled={busy === inv.id} onClick={() => pay(inv)}
                    className="mt-2 w-full rounded-xl bg-primary-600 py-2 text-sm font-semibold text-white hover:bg-primary-700 disabled:opacity-50">
                    {busy === inv.id ? 'Opening secure checkout…' : `Pay ${money(inv.balance_due)} online`}
                  </button>
                ) : (
                  <p className="mt-2 text-xs text-gray-500">Please pay the center by cash or check.</p>
                )
              )}
            </li>
          );
        })}
      </ul>

      {payments.length > 0 && (
        <div className="border-t border-gray-100 px-4 py-3">
          <h3 className="mb-1 text-sm font-semibold text-gray-700">Payment history</h3>
          <ul className="space-y-1 text-sm">
            {payments.slice(0, 12).map(p => (
              <li key={p.id} className="flex justify-between text-gray-700">
                <span>{fmtDate(p.paid_on)} · {METHOD_LABEL[p.method]}{p.status !== 'succeeded' ? ` (${p.status})` : ''}</span>
                <span className="tabular-nums">{money(p.amount)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
};
