import React, { useEffect, useState } from 'react';
import {
  parentService,
  type ParentBillingOverview,
  type ParentInvoice,
  type ParentReceipt,
} from '@/services/parentService';

// Read-only: families see what they owe and what they've paid. Payments are
// still taken at the front desk, so nothing here charges a card.

const METHOD_LABEL: Record<string, string> = {
  cash: 'Cash', check: 'Check', money_order: 'Money order', other: 'Other',
};

const money = (value: string | number) => {
  const n = Number(value);
  const text = `$${Math.abs(n).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}`;
  return n < 0 ? `-${text}` : text;
};

// Dates come as YYYY-MM-DD; build them in local time so they don't shift a day.
const shortDate = (iso: string) => {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, m - 1, d).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' });
};

function InvoiceRow({ invoice, onReceipt }: { invoice: ParentInvoice; onReceipt: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const owed = Number(invoice.balance_due) > 0;
  return (
    <li className="border-t border-gray-100 first:border-t-0">
      <button type="button" onClick={() => setOpen(o => !o)}
        className="w-full py-3 flex items-center justify-between gap-2 text-left">
        <div>
          <p className="font-medium text-gray-900 text-sm">
            {shortDate(invoice.period_start)} to {shortDate(invoice.period_end)}
          </p>
          <p className="text-xs text-gray-500">{invoice.invoice_number} · due {shortDate(invoice.due_date)}</p>
        </div>
        <div className="text-right">
          <p className="text-sm font-semibold tabular-nums text-gray-900">{money(invoice.total)}</p>
          <span className={`text-xs px-2 py-0.5 rounded-full ${owed ? 'bg-yellow-100 text-yellow-800' : 'bg-green-100 text-green-700'}`}>
            {owed ? `${money(invoice.balance_due)} left` : 'Paid'}
          </span>
        </div>
      </button>
      {open && (
        <div className="pb-3 text-sm">
          <ul className="space-y-1">
            {invoice.line_items.map((li, i) => (
              <li key={i} className="flex justify-between gap-2">
                <span className="text-gray-600">{li.description}</span>
                <span className={`tabular-nums ${Number(li.amount) < 0 ? 'text-green-700' : 'text-gray-900'}`}>{money(li.amount)}</span>
              </li>
            ))}
          </ul>
          {invoice.payments.length > 0 && (
            <div className="mt-3">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Payments</p>
              <ul className="space-y-1">
                {invoice.payments.map(p => (
                  <li key={p.id} className="flex justify-between gap-2">
                    <span className="text-gray-600">
                      {shortDate(p.paid_on)} · {METHOD_LABEL[p.method] ?? p.method}{p.reference ? ` #${p.reference}` : ''}
                    </span>
                    <span className="flex items-center gap-2">
                      <span className="tabular-nums">{money(p.amount)}</span>
                      <button type="button" onClick={() => onReceipt(p.id)} className="text-xs text-primary-600 hover:underline">Receipt</button>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </li>
  );
}

export const MyBilling: React.FC = () => {
  const [billing, setBilling] = useState<ParentBillingOverview | null>(null);
  const [receipt, setReceipt] = useState<ParentReceipt | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    parentService.getMyBilling()
      .then(setBilling)
      .catch(() => setBilling(null));
  }, []);

  const openReceipt = (id: string) => {
    setError('');
    parentService.getMyReceipt(id)
      .then(setReceipt)
      .catch(() => setError('Could not load that receipt. Please try again.'));
  };

  // Families the daycare doesn't bill through the app see nothing here.
  if (!billing || billing.invoices.length === 0) return null;

  const owes = Number(billing.balance_due) > 0;

  return (
    <section className="mb-6 bg-white rounded-2xl shadow-sm border border-gray-100 p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="font-semibold text-gray-900">Billing</h2>
          <p className="text-xs text-gray-500">Questions about your bill? Ask the front desk.</p>
        </div>
        <div className="text-right">
          <p className={`text-xl font-bold tabular-nums ${owes ? (billing.overdue ? 'text-red-600' : 'text-gray-900') : 'text-green-700'}`}>
            {money(billing.balance_due)}
          </p>
          <p className="text-xs text-gray-500">
            {!owes ? 'All paid up' : billing.overdue ? 'Past due' : billing.next_due_date ? `Due ${shortDate(billing.next_due_date)}` : 'Owed'}
          </p>
        </div>
      </div>

      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}

      <ul className="mt-3">
        {billing.invoices.slice(0, 6).map(inv => (
          <InvoiceRow key={inv.id} invoice={inv} onReceipt={openReceipt} />
        ))}
      </ul>

      {receipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-label="Payment receipt">
          <style>{'@media print { body * { visibility: hidden; } #parent-receipt, #parent-receipt * { visibility: visible; } #parent-receipt { position: absolute; left: 0; top: 0; width: 100%; box-shadow: none; } }'}</style>
          <div id="parent-receipt" className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl text-sm">
            <h2 className="text-lg font-bold text-gray-900">Payment receipt</h2>
            <p className="text-gray-500">{receipt.receipt_number}</p>
            <dl className="mt-4 space-y-1">
              {[
                ['Family', receipt.family_name],
                ['Date received', shortDate(receipt.paid_on)],
                ['Paid by', `${METHOD_LABEL[receipt.method] ?? receipt.method}${receipt.reference ? ` #${receipt.reference}` : ''}`],
                ['For invoice', `${receipt.invoice_number} (${shortDate(receipt.period_start)} to ${shortDate(receipt.period_end)})`],
                ['Amount received', money(receipt.amount)],
                ['Invoice total', money(receipt.invoice_total)],
                ['Paid to date', money(receipt.total_paid_to_date)],
                ['Balance left', money(receipt.balance_remaining)],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="text-gray-500">{label}</dt>
                  <dd className="text-right font-medium text-gray-900">{value}</dd>
                </div>
              ))}
            </dl>
            <div className="mt-6 flex gap-2 print:hidden">
              <button type="button" onClick={() => window.print()}
                className="flex-1 px-4 py-2 rounded-lg bg-primary-600 text-white font-medium hover:bg-primary-700">Print</button>
              <button type="button" onClick={() => setReceipt(null)}
                className="flex-1 px-4 py-2 rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-50">Close</button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
};
