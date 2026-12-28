import React, { useCallback, useEffect, useState } from 'react';
import { localToday, parseDay } from '@/utils/dates';
import { useSearchParams } from 'react-router-dom';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { childrenService } from '@/services/childrenService';
import {
  billingService,
  fmtDate,
  money,
  METHOD_LABEL,
  type BillingSettings,
  type BillingSummary,
  type GenerateSummary,
  type Invoice,
  type Payment,
  type Subsidy,
  type SubsidyReportAgency,
  type TuitionPlan,
} from '@/services/billingService';
import type { Child } from '@/types';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const TABS = [
  { key: 'invoices', label: 'Invoices' },
  { key: 'plans', label: 'Tuition plans' },
  { key: 'subsidies', label: 'Subsidies' },
  { key: 'payments', label: 'Payments' },
  { key: 'settings', label: 'Billing settings' },
] as const;
type TabKey = typeof TABS[number]['key'];

const STATUS_BADGE: Record<string, string> = {
  open: 'bg-amber-100 text-amber-800',
  paid: 'bg-green-100 text-green-700',
  void: 'bg-gray-100 text-gray-500',
  pending: 'bg-blue-100 text-blue-700',
  succeeded: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
};

const today = localToday;
const errText = (e: any) => {
  const d = e?.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x: any) => x.msg).join('. ');
  return d ?? 'Something went wrong.';
};

const input = 'box-border w-full min-w-0 max-w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500';
const btn = 'rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50';
const primaryBtn = `${btn} bg-primary-600 text-white hover:bg-primary-700`;
const ghostBtn = `${btn} border border-gray-300 bg-white text-gray-700 hover:bg-gray-50`;

function Badge({ status }: { status: string }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium capitalize ${STATUS_BADGE[status] ?? 'bg-gray-100 text-gray-600'}`}>{status}</span>;
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block min-w-0 text-sm">
      <span className="mb-1 block font-medium text-gray-700">{label}</span>
      {children}
    </label>
  );
}

function useChildren() {
  const [children, setChildren] = useState<Child[]>([]);
  useEffect(() => {
    childrenService.getAllActive().then(setChildren).catch(() => setChildren([]));
  }, []);
  return children;
}

// ============================================
// Invoices tab
// ============================================

function InvoiceDetail({ invoice, onChange, onClose }: { invoice: Invoice; onChange: (i: Invoice) => void; onClose: () => void }) {
  const [pay, setPay] = useState({ amount: String(Number(invoice.balance_due).toFixed(2)), method: 'cash', reference: '', paid_on: today() });
  const [charge, setCharge] = useState({ item_type: 'fee' as 'fee' | 'discount' | 'credit', description: '', amount: '' });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  useEffect(() => {
    setPay(p => ({ ...p, amount: String(Number(invoice.balance_due).toFixed(2)) }));
  }, [invoice.balance_due]);

  const run = async (fn: () => Promise<Invoice | void>, done: string) => {
    setBusy(true); setErr(''); setMsg('');
    try {
      const updated = await fn();
      onChange(updated ?? await billingService.getInvoice(invoice.id));
      setMsg(done);
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy(false);
    }
  };

  const open = invoice.status === 'open';

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30" onClick={onClose}>
      <div className="h-full w-full max-w-xl overflow-y-auto bg-white p-6 shadow-xl" onClick={e => e.stopPropagation()} role="dialog" aria-label={`Invoice ${invoice.invoice_number}`}>
        <div className="mb-4 flex items-start justify-between">
          <div>
            <h2 className="text-xl font-bold text-gray-900">{invoice.invoice_number}</h2>
            <p className="text-sm text-gray-600">{invoice.family_name} · {fmtDate(invoice.period_start)} to {fmtDate(invoice.period_end)}</p>
            <p className="text-sm text-gray-600">Due {fmtDate(invoice.due_date)} · {invoice.sent_at ? 'Emailed' : 'Not emailed yet'}</p>
          </div>
          <div className="flex items-center gap-2"><Badge status={invoice.status} /><button onClick={onClose} className="text-gray-400 hover:text-gray-600" aria-label="Close">✕</button></div>
        </div>

        {err && <div className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">{err}</div>}
        {msg && <div className="mb-3 rounded-lg bg-green-50 p-3 text-sm text-green-700">{msg}</div>}

        <table className="mb-4 w-full text-sm">
          <tbody>
            {invoice.line_items.map(li => (
              <tr key={li.id} className="border-b border-gray-100">
                <td className="py-2 pr-2 text-gray-700">{li.description}</td>
                <td className={`py-2 text-right tabular-nums ${Number(li.amount) < 0 ? 'text-green-700' : 'text-gray-900'}`}>{money(li.amount)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="font-medium">
            <tr><td className="pt-2">Total</td><td className="pt-2 text-right tabular-nums">{money(invoice.total)}</td></tr>
            <tr><td>Paid</td><td className="text-right tabular-nums">{money(invoice.amount_paid)}</td></tr>
            <tr className="text-lg"><td>Balance due</td><td className="text-right tabular-nums">{money(invoice.balance_due)}</td></tr>
          </tfoot>
        </table>

        {invoice.payments.length > 0 && (
          <div className="mb-4">
            <h3 className="mb-2 text-sm font-semibold text-gray-700">Payments</h3>
            <ul className="space-y-1 text-sm">
              {invoice.payments.map(p => (
                <li key={p.id} className="flex items-center justify-between gap-2">
                  <span>{fmtDate(p.paid_on)} · {METHOD_LABEL[p.method]}{p.reference ? ` #${p.reference}` : ''} <Badge status={p.status} /></span>
                  <span className="flex items-center gap-2 tabular-nums">
                    {money(p.amount)}
                    {p.source === 'manual' && p.status === 'succeeded' && (
                      <button disabled={busy} className="text-xs text-red-600 hover:underline"
                        onClick={() => window.confirm('Void this payment? Use this for a bounced check or a payment entered by mistake.') &&
                          run(async () => { await billingService.voidPayment(p.id); }, 'Payment voided.')}>Void</button>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {open && (
          <form className="mb-4 rounded-xl border border-gray-200 p-4" onSubmit={e => { e.preventDefault(); run(() => billingService.recordPayment(invoice.id, { ...pay, reference: pay.reference || undefined }), 'Payment recorded and receipt emailed.'); }}>
            <h3 className="mb-3 text-sm font-semibold text-gray-700">Record a payment</h3>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Amount"><input className={input} inputMode="decimal" value={pay.amount} onChange={e => setPay({ ...pay, amount: e.target.value })} /></Field>
              <Field label="Method">
                <select className={input} value={pay.method} onChange={e => setPay({ ...pay, method: e.target.value })}>
                  {['cash', 'check', 'card', 'ach', 'other'].map(m => <option key={m} value={m}>{METHOD_LABEL[m]}</option>)}
                </select>
              </Field>
              <Field label="Date"><input type="date" className={input} value={pay.paid_on} onChange={e => setPay({ ...pay, paid_on: e.target.value })} /></Field>
              <Field label="Check or reference #"><input className={input} value={pay.reference} onChange={e => setPay({ ...pay, reference: e.target.value })} /></Field>
            </div>
            <button type="submit" disabled={busy} className={`${primaryBtn} mt-3`}>Record payment</button>
          </form>
        )}

        {invoice.status !== 'void' && (
          <form className="mb-4 rounded-xl border border-gray-200 p-4" onSubmit={e => { e.preventDefault(); run(() => billingService.addLineItem(invoice.id, charge), 'Line added.').then(() => setCharge({ ...charge, description: '', amount: '' })); }}>
            <h3 className="mb-3 text-sm font-semibold text-gray-700">Add a fee or credit</h3>
            <div className="grid grid-cols-3 gap-3">
              <Field label="Type">
                <select className={input} value={charge.item_type} onChange={e => setCharge({ ...charge, item_type: e.target.value as 'fee' | 'discount' | 'credit' })}>
                  <option value="fee">Fee</option><option value="discount">Discount</option><option value="credit">Credit</option>
                </select>
              </Field>
              <div className="col-span-2"><Field label="Description"><input className={input} required value={charge.description} placeholder="Registration fee" onChange={e => setCharge({ ...charge, description: e.target.value })} /></Field></div>
              <Field label="Amount"><input className={input} required inputMode="decimal" value={charge.amount} onChange={e => setCharge({ ...charge, amount: e.target.value })} /></Field>
            </div>
            <button type="submit" disabled={busy} className={`${ghostBtn} mt-3`}>Add line</button>
          </form>
        )}

        <div className="flex flex-wrap gap-2">
          {invoice.status !== 'void' && (
            <button disabled={busy} className={ghostBtn} onClick={() => run(async () => {
              const r = await billingService.sendInvoice(invoice.id);
              if (r.status === 'failed' || r.status === 'skipped') throw { response: { data: { detail: r.error ?? 'Email not sent.' } } };
            }, 'Invoice emailed.')}>{invoice.sent_at ? 'Email again' : 'Email invoice'}</button>
          )}
          {invoice.status !== 'void' && invoice.line_items.reduce((t, li) => t + (li.item_type === 'late_fee' ? Number(li.amount) : 0), 0) > 0 && (
            <button disabled={busy} className={ghostBtn} onClick={() => run(() => billingService.waiveLateFee(invoice.id), 'Late fee waived.')}>Waive late fee</button>
          )}
          <button className={ghostBtn} onClick={() => window.print()}>Print</button>
          {open && Number(invoice.amount_paid) === 0 && (
            <button disabled={busy} className={`${btn} border border-red-200 text-red-700 hover:bg-red-50`}
              onClick={() => { const reason = window.prompt('Why are you voiding this invoice?'); if (reason !== null) run(() => billingService.voidInvoice(invoice.id, reason || undefined), 'Invoice voided.'); }}>
              Void invoice
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function InvoicesTab() {
  const now = new Date();
  const [period, setPeriod] = useState({ year: now.getFullYear(), month: now.getMonth() + 1 });
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [filter, setFilter] = useState('open');
  const [preview, setPreview] = useState<GenerateSummary | null>(null);
  const [selected, setSelected] = useState<Invoice | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const load = useCallback(async () => {
    try {
      const [s, list] = await Promise.all([billingService.summary(), billingService.listInvoices(filter ? { status: filter } : {})]);
      setSummary(s); setInvoices(list);
    } catch (e) { setErr(errText(e)); }
  }, [filter]);
  useEffect(() => { load(); }, [load]);

  const act = async (fn: () => Promise<string>) => {
    setBusy(true); setErr(''); setMsg('');
    try { setMsg(await fn()); await load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };

  const years = [now.getFullYear() - 1, now.getFullYear(), now.getFullYear() + 1];

  return (
    <div>
      {summary && (
        <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[
            { label: 'Outstanding', value: money(summary.outstanding), sub: `${summary.open_count} open invoices` },
            { label: 'Overdue', value: money(summary.overdue_amount), sub: `${summary.overdue_count} past due` },
            { label: 'Collected this month', value: money(summary.collected_this_month), sub: 'Succeeded payments' },
            { label: 'Bank payments clearing', value: money(summary.pending_amount), sub: summary.online_payments_configured ? 'ACH takes a few days' : 'Online payments off' },
          ].map(c => (
            <div key={c.label} className="rounded-xl border border-gray-200 bg-white p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{c.label}</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-gray-900">{c.value}</p>
              <p className="text-xs text-gray-500">{c.sub}</p>
            </div>
          ))}
        </div>
      )}

      <div className="mb-6 rounded-xl border border-gray-200 bg-white p-4">
        <h2 className="mb-3 font-semibold text-gray-900">Bill a month</h2>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Month">
            <select aria-label="Billing month" className={input} value={period.month} onChange={e => { setPeriod({ ...period, month: Number(e.target.value) }); setPreview(null); }}>
              {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
            </select>
          </Field>
          <Field label="Year">
            <select aria-label="Billing year" className={input} value={period.year} onChange={e => { setPeriod({ ...period, year: Number(e.target.value) }); setPreview(null); }}>
              {years.map(y => <option key={y} value={y}>{y}</option>)}
            </select>
          </Field>
          <button disabled={busy} className={ghostBtn} onClick={() => act(async () => { setPreview(await billingService.generate({ ...period, dry_run: true })); return ''; })}>Preview</button>
          <button disabled={busy} className={primaryBtn} onClick={() => act(async () => {
            const r = await billingService.generate({ ...period, send: true });
            setPreview(null);
            return `Created ${r.created.length} invoice${r.created.length === 1 ? '' : 's'} for ${money(r.total_billed)} and emailed ${r.emails_sent}.` +
              (r.skipped_existing.length ? ` ${r.skipped_existing.length} already billed.` : '');
          })}>Create and email invoices</button>
          <button disabled={busy} className={ghostBtn} onClick={() => act(async () => {
            const r = await billingService.applyLateFees();
            return r.enabled ? `Added ${r.applied.length} late fee${r.applied.length === 1 ? '' : 's'} (${money(r.total_fees)}).` : 'Late fees are off. Turn them on in Billing settings.';
          })}>Apply late fees now</button>
        </div>
        {preview && (
          <div className="mt-4 rounded-lg bg-gray-50 p-3 text-sm">
            <p className="font-medium">Preview: {preview.created.length} families, {money(preview.total_billed)} total</p>
            <ul className="mt-2 space-y-0.5">
              {preview.created.map(c => <li key={c.parent_id} className="flex justify-between"><span>{c.family}</span><span className="tabular-nums">{money(c.total)}</span></li>)}
            </ul>
            {preview.skipped_existing.length > 0 && <p className="mt-2 text-gray-600">Already billed: {preview.skipped_existing.map(s => s.family).join(', ')}</p>}
            {preview.children_without_parent.length > 0 && <p className="mt-2 text-amber-700">No parent linked, so not billed: {preview.children_without_parent.join(', ')}</p>}
          </div>
        )}
        {err && <p className="mt-3 text-sm text-red-700">{err}</p>}
        {msg && <p className="mt-3 text-sm text-green-700">{msg}</p>}
      </div>

      <div className="mb-3 flex items-center justify-between">
        <div className="flex gap-1" role="group" aria-label="Filter invoices">
          {[['open', 'Open'], ['paid', 'Paid'], ['void', 'Void'], ['', 'All']].map(([v, l]) => (
            <button key={l} onClick={() => setFilter(v)} className={`rounded-full px-3 py-1 text-sm ${filter === v ? 'bg-primary-600 text-white' : 'bg-white text-gray-700 border border-gray-300'}`}>{l}</button>
          ))}
        </div>
        <button disabled={busy} className={ghostBtn} onClick={() => act(async () => { const r = await billingService.sendUnsent(); return `Emailed ${r.sent} invoice${r.sent === 1 ? '' : 's'}.` + (r.skipped ? ` ${r.skipped} family has no email.` : ''); })}>Email unsent invoices</button>
      </div>

      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500">
            <tr><th className="px-4 py-2">Invoice</th><th className="px-4 py-2">Family</th><th className="px-4 py-2">Period</th><th className="px-4 py-2">Due</th><th className="px-4 py-2 text-right">Total</th><th className="px-4 py-2 text-right">Balance</th><th className="px-4 py-2">Status</th></tr>
          </thead>
          <tbody>
            {invoices.length === 0 && <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-500">No invoices here yet.</td></tr>}
            {invoices.map(i => (
              <tr key={i.id} className="cursor-pointer border-t border-gray-100 hover:bg-gray-50" onClick={() => setSelected(i)}>
                <td className="px-4 py-2 font-medium text-primary-700">{i.invoice_number}</td>
                <td className="px-4 py-2">{i.family_name}</td>
                <td className="px-4 py-2">{fmtDate(i.period_start)}</td>
                <td className="px-4 py-2">{fmtDate(i.due_date)}</td>
                <td className="px-4 py-2 text-right tabular-nums">{money(i.total)}</td>
                <td className="px-4 py-2 text-right tabular-nums">{money(i.balance_due)}</td>
                <td className="px-4 py-2"><Badge status={i.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selected && (
        <InvoiceDetail invoice={selected} onClose={() => { setSelected(null); load(); }}
          onChange={i => { setSelected(i); }} />
      )}
    </div>
  );
}

// ============================================
// Tuition plans tab
// ============================================

function PlansTab() {
  const children = useChildren();
  const [plans, setPlans] = useState<TuitionPlan[]>([]);
  const [form, setForm] = useState({ child_id: '', name: 'Tuition', amount: '', frequency: 'monthly', start_date: today() });
  const [err, setErr] = useState('');
  const load = useCallback(() => billingService.listPlans().then(setPlans).catch(e => setErr(errText(e))), []);
  useEffect(() => { load(); }, [load]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('');
    try { await billingService.createPlan(form); setForm({ ...form, child_id: '', amount: '' }); load(); } catch (ex) { setErr(errText(ex)); }
  };

  return (
    <div className="grid min-w-0 gap-6 lg:grid-cols-3">
      <form onSubmit={submit} className="min-w-0 space-y-3 rounded-xl border border-gray-200 bg-white p-4">
        <h2 className="font-semibold text-gray-900">Add a tuition plan</h2>
        <Field label="Child">
          <select required className={input} value={form.child_id} onChange={e => setForm({ ...form, child_id: e.target.value })}>
            <option value="">Choose a child</option>
            {children.map(c => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}
          </select>
        </Field>
        <Field label="Name"><input className={input} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Amount per charge"><input required inputMode="decimal" className={input} value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} /></Field>
        <Field label="How often">
          <select className={input} value={form.frequency} onChange={e => setForm({ ...form, frequency: e.target.value })}>
            <option value="weekly">Weekly</option><option value="biweekly">Every two weeks</option><option value="monthly">Monthly</option>
          </select>
        </Field>
        <Field label="First charge date"><input type="date" required className={input} value={form.start_date} onChange={e => setForm({ ...form, start_date: e.target.value })} /></Field>
        {err && <p className="text-sm text-red-700">{err}</p>}
        <button type="submit" className={primaryBtn}>Save plan</button>
      </form>
      <div className="min-w-0 space-y-4 lg:col-span-2">
      {children.length > 0 && (() => {
        const withPlan = new Set(plans.map(p => p.child_id));
        const missing = children.filter(c => !withPlan.has(c.id));
        return missing.length > 0 ? (
          <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
            No tuition plan yet, so not billed: {missing.map(c => `${c.first_name} ${c.last_name}`).join(', ')}
          </p>
        ) : null;
      })()}
      <div className="min-w-0 overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500"><tr><th className="px-4 py-2">Child</th><th className="px-4 py-2">Plan</th><th className="px-4 py-2 text-right">Amount</th><th className="px-4 py-2">Since</th><th /></tr></thead>
          <tbody>
            {plans.length === 0 && <tr><td colSpan={5} className="px-4 py-8 text-center text-gray-500">No tuition plans yet. Add one to start billing.</td></tr>}
            {plans.map(p => (
              <tr key={p.id} className="border-t border-gray-100">
                <td className="px-4 py-2">{p.child_name}</td>
                <td className="px-4 py-2">{p.name} · {p.frequency === 'biweekly' ? 'every two weeks' : p.frequency}</td>
                <td className="px-4 py-2 text-right tabular-nums">{money(p.amount)}</td>
                <td className="px-4 py-2">{fmtDate(p.start_date)}</td>
                <td className="px-4 py-2 text-right"><button className="text-xs text-red-600 hover:underline" onClick={() => window.confirm(`End ${p.child_name}'s plan? Past invoices stay as they are.`) && billingService.endPlan(p.id).then(load)}>End</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      </div>
    </div>
  );
}

// ============================================
// Subsidies tab
// ============================================

function SubsidiesTab() {
  const children = useChildren();
  const now = new Date();
  const [rows, setRows] = useState<Subsidy[]>([]);
  const [report, setReport] = useState<SubsidyReportAgency[]>([]);
  const [form, setForm] = useState({ child_id: '', agency_name: 'Illinois CCAP', case_number: '', amount_type: 'fixed', amount: '', start_date: today(), end_date: '' });
  const [err, setErr] = useState('');
  const load = useCallback(() => {
    billingService.listSubsidies().then(setRows).catch(e => setErr(errText(e)));
    billingService.subsidyReport(now.getFullYear(), now.getMonth() + 1).then(setReport).catch(() => setReport([]));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { load(); }, [load]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('');
    try {
      await billingService.createSubsidy({ ...form, case_number: form.case_number || undefined, end_date: form.end_date || undefined });
      setForm({ ...form, child_id: '', amount: '', case_number: '', end_date: '' }); load();
    } catch (ex) { setErr(errText(ex)); }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <form onSubmit={submit} className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
        <h2 className="font-semibold text-gray-900">Add a subsidy or voucher</h2>
        <p className="text-xs text-gray-500">The subsidy shows as a credit on the family's invoice, so they only owe their share. The credits add up below as what to collect from each agency.</p>
        <Field label="Child">
          <select required className={input} value={form.child_id} onChange={e => setForm({ ...form, child_id: e.target.value })}>
            <option value="">Choose a child</option>
            {children.map(c => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}
          </select>
        </Field>
        <Field label="Agency"><input required className={input} value={form.agency_name} onChange={e => setForm({ ...form, agency_name: e.target.value })} /></Field>
        <Field label="Case or certificate #"><input className={input} value={form.case_number} onChange={e => setForm({ ...form, case_number: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type">
            <select className={input} value={form.amount_type} onChange={e => setForm({ ...form, amount_type: e.target.value })}>
              <option value="fixed">$ per invoice</option><option value="percent">% of tuition</option>
            </select>
          </Field>
          <Field label="Amount"><input required inputMode="decimal" className={input} value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} /></Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Starts"><input type="date" required className={input} value={form.start_date} onChange={e => setForm({ ...form, start_date: e.target.value })} /></Field>
          <Field label="Authorization ends"><input type="date" className={input} value={form.end_date} onChange={e => setForm({ ...form, end_date: e.target.value })} /></Field>
        </div>
        {err && <p className="text-sm text-red-700">{err}</p>}
        <button type="submit" className={primaryBtn}>Save subsidy</button>
      </form>
      <div className="space-y-6 lg:col-span-2">
        {(() => {
          const soon = new Date(); soon.setDate(soon.getDate() + 30);
          const ending = rows.filter(r => r.end_date && parseDay(r.end_date) <= soon);
          return ending.length > 0 ? (
            <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
              Ending within 30 days, renew with the agency: {ending.map(r => `${r.child_name} (${r.agency_name}, ${fmtDate(r.end_date)})`).join('; ')}
            </p>
          ) : null;
        })()}
        <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500"><tr><th className="px-4 py-2">Child</th><th className="px-4 py-2">Agency</th><th className="px-4 py-2 text-right">Amount</th><th className="px-4 py-2">Since</th><th /></tr></thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={5} className="px-4 py-8 text-center text-gray-500">No subsidies recorded.</td></tr>}
              {rows.map(s => (
                <tr key={s.id} className="border-t border-gray-100">
                  <td className="px-4 py-2">{s.child_name}</td>
                  <td className="px-4 py-2">{s.agency_name}{s.case_number ? ` · ${s.case_number}` : ''}</td>
                  <td className="px-4 py-2 text-right tabular-nums">{s.amount_type === 'percent' ? `${Number(s.amount)}%` : money(s.amount)}</td>
                  <td className="px-4 py-2">{fmtDate(s.start_date)}</td>
                  <td className="px-4 py-2 text-right"><button className="text-xs text-red-600 hover:underline" onClick={() => window.confirm('End this subsidy for future invoices?') && billingService.endSubsidy(s.id).then(load)}>End</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="rounded-xl border border-gray-200 bg-white p-4">
          <h3 className="mb-2 font-semibold text-gray-900">To collect from agencies, {MONTHS[now.getMonth()]}</h3>
          {report.length === 0 ? <p className="text-sm text-gray-500">No subsidy credits on this month's invoices.</p> : (
            <ul className="space-y-1 text-sm">
              {report.map(a => <li key={a.agency_name} className="flex justify-between"><span>{a.agency_name} ({a.lines.length} invoices)</span><span className="font-medium tabular-nums">{money(a.total)}</span></li>)}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

// ============================================
// Payments tab
// ============================================

function PaymentsTab() {
  const [rows, setRows] = useState<Payment[]>([]);
  useEffect(() => { billingService.listPayments().then(setRows).catch(() => setRows([])); }, []);
  return (
    <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
      <table className="w-full text-sm">
        <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500"><tr><th className="px-4 py-2">Date</th><th className="px-4 py-2">Family</th><th className="px-4 py-2">Invoice</th><th className="px-4 py-2">Method</th><th className="px-4 py-2 text-right">Amount</th><th className="px-4 py-2">Status</th></tr></thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-500">No payments yet.</td></tr>}
          {rows.map(p => (
            <tr key={p.id} className="border-t border-gray-100">
              <td className="px-4 py-2">{fmtDate(p.paid_on)}</td>
              <td className="px-4 py-2">{p.family_name}</td>
              <td className="px-4 py-2">{p.invoice_number}</td>
              <td className="px-4 py-2">{METHOD_LABEL[p.method]}{p.source === 'stripe' ? ' (online)' : ''}{p.reference && p.source === 'manual' ? ` #${p.reference}` : ''}</td>
              <td className="px-4 py-2 text-right tabular-nums">{money(p.amount)}</td>
              <td className="px-4 py-2"><Badge status={p.status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ============================================
// Settings tab
// ============================================

function SettingsTab() {
  const [s, setS] = useState<BillingSettings | null>(null);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  useEffect(() => { billingService.getSettings().then(setS).catch(e => setErr(errText(e))); }, []);
  if (!s) return <p className="text-gray-500">{err || 'Loading…'}</p>;

  const set = <K extends keyof BillingSettings>(k: K, v: BillingSettings[K]) => setS({ ...s, [k]: v });
  const save = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(''); setMsg('');
    try {
      const { online_payments_configured: _a, scheduler_running: _b, email_backend: _c, last_scheduled_run: _d, ...body } = s;
      setS(await billingService.updateSettings(body));
      setMsg('Billing settings saved.');
    } catch (ex) { setErr(errText(ex)); }
  };
  const check = (k: keyof BillingSettings, label: string) => (
    <label className="flex items-center gap-2 text-sm font-medium text-gray-800">
      <input type="checkbox" className="h-4 w-4" checked={Boolean(s[k])} onChange={e => set(k, e.target.checked as never)} /> {label}
    </label>
  );

  return (
    <form onSubmit={save} className="grid gap-6 lg:grid-cols-2">
      <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
        <h2 className="font-semibold text-gray-900">Invoices</h2>
        <Field label="Days until an invoice is due"><input type="number" min={0} max={60} className={input} value={s.invoice_due_days} onChange={e => set('invoice_due_days', Number(e.target.value))} /></Field>
        {check('auto_generate_enabled', 'Create invoices automatically each month')}
        <Field label="Billing day of the month (1 to 28)"><input type="number" min={1} max={28} className={input} value={s.auto_generate_day} onChange={e => set('auto_generate_day', Number(e.target.value))} /></Field>
        {check('auto_send_invoices', 'Email invoices to families when they are created')}
        {s.auto_generate_enabled && !s.scheduler_running && (
          <p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-800">The automatic billing job isn't running on this server yet. Until it is, use "Create and email invoices" on the Invoices tab.</p>
        )}
      </section>
      <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
        <h2 className="font-semibold text-gray-900">Late fees</h2>
        {check('late_fee_enabled', 'Add a late fee to overdue invoices')}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type"><select className={input} value={s.late_fee_type} onChange={e => set('late_fee_type', e.target.value as 'flat' | 'percent')}><option value="flat">Flat $</option><option value="percent">% of balance</option></select></Field>
          <Field label="Amount"><input inputMode="decimal" className={input} value={String(s.late_fee_amount)} onChange={e => set('late_fee_amount', e.target.value)} /></Field>
        </div>
        <Field label="Grace days after the due date"><input type="number" min={0} max={60} className={input} value={s.late_fee_grace_days} onChange={e => set('late_fee_grace_days', Number(e.target.value))} /></Field>
      </section>
      <section className="space-y-3 rounded-xl border border-gray-200 bg-white p-4">
        <h2 className="font-semibold text-gray-900">Sibling discount</h2>
        {check('sibling_discount_enabled', 'Discount tuition for each child after the first')}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type"><select className={input} value={s.sibling_discount_type} onChange={e => set('sibling_discount_type', e.target.value as 'percent' | 'flat')}><option value="percent">% off tuition</option><option value="flat">$ off each charge</option></select></Field>
          <Field label="Amount"><input inputMode="decimal" className={input} value={String(s.sibling_discount_amount)} onChange={e => set('sibling_discount_amount', e.target.value)} /></Field>
        </div>
        <p className="text-xs text-gray-500">The child with the highest tuition pays full price.</p>
      </section>
      <section className="space-y-2 rounded-xl border border-gray-200 bg-white p-4 text-sm">
        <h2 className="font-semibold text-gray-900">Online payments and email</h2>
        <p>Card and bank (ACH) payments: {s.online_payments_configured
          ? <span className="font-medium text-green-700">on (Stripe)</span>
          : <span className="font-medium text-amber-700">off until Stripe keys are added to the server</span>}</p>
        <p>Emails: {s.email_backend === 'sendgrid' ? <span className="font-medium text-green-700">sent through SendGrid</span> : <span className="font-medium text-amber-700">logged only, not delivered (test mode)</span>}</p>
        <p className="text-gray-500">Cash and check payments can always be recorded on each invoice.</p>
      </section>
      <div className="lg:col-span-2">
        {err && <p className="mb-2 text-sm text-red-700">{err}</p>}
        {msg && <p className="mb-2 text-sm text-green-700">{msg}</p>}
        <button type="submit" className={primaryBtn}>Save billing settings</button>
      </div>
    </form>
  );
}

export const BillingPage: React.FC = () => {
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find(t => t.key === params.get('tab'))?.key ?? 'invoices') as TabKey;

  return (
    <AdminLayout>
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-gray-900">Billing</h1>
        <p className="mt-1 text-gray-600">Tuition, invoices and payments for your families.</p>
      </div>
      <div className="mb-6 flex gap-1 overflow-x-auto border-b border-gray-200" role="tablist">
        {TABS.map(t => (
          <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setParams({ tab: t.key })}
            className={`whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium ${tab === t.key ? 'border-primary-600 text-primary-700' : 'border-transparent text-gray-600 hover:text-gray-900'}`}>
            {t.label}
          </button>
        ))}
      </div>
      {tab === 'invoices' && <InvoicesTab />}
      {tab === 'plans' && <PlansTab />}
      {tab === 'subsidies' && <SubsidiesTab />}
      {tab === 'payments' && <PaymentsTab />}
      {tab === 'settings' && <SettingsTab />}
    </AdminLayout>
  );
};
