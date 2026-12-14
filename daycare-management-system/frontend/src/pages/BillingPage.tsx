import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { childrenService } from '@/services/childrenService';
import {
  billingService,
  type Frequency,
  type GenerateSummary,
  type Invoice,
  type InvoiceStatus,
  type TuitionPlan,
} from '@/services/billingService';
import type { Child } from '@/types';

// Billing (#40): tuition plans and monthly family invoices.
// Records only. Nothing on this page charges a card or moves money.

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const FREQUENCY_LABEL: Record<Frequency, string> = { weekly: 'Weekly', biweekly: 'Every 2 weeks', monthly: 'Monthly' };
const STATUS_BADGE: Record<InvoiceStatus, string> = {
  open: 'bg-yellow-100 text-yellow-800',
  paid: 'bg-green-100 text-green-700',
  void: 'bg-gray-100 text-gray-500',
};

const money = (v: number | string | null | undefined) =>
  `$${Number(v ?? 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const shortDate = (iso: string) =>
  new Date(iso + 'T00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

const todayIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

/** Approximate monthly amount, for the plan summary only. */
const perMonth = (p: TuitionPlan) => {
  const amount = Number(p.amount);
  if (p.frequency === 'weekly') return (amount * 52) / 12;
  if (p.frequency === 'biweekly') return (amount * 26) / 12;
  return amount;
};

const emptyPlan = { child_id: '', amount: '', frequency: 'weekly' as Frequency, start_date: todayIso(), end_date: '', name: 'Tuition' };

export const BillingPage: React.FC = () => {
  const now = new Date();
  const [tab, setTab] = useState<'invoices' | 'plans'>('invoices');
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [dueDate, setDueDate] = useState('');

  const [plans, setPlans] = useState<TuitionPlan[]>([]);
  const [children, setChildren] = useState<Child[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [preview, setPreview] = useState<GenerateSummary | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  const [form, setForm] = useState(emptyPlan);
  const [editingId, setEditingId] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const periodStart = `${year}-${String(month).padStart(2, '0')}-01`;

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [planList, invoiceList, childList] = await Promise.all([
        billingService.listPlans(),
        billingService.listInvoices({ period_start: periodStart }),
        childrenService.getChildren({ is_active: true, page_size: 200 }),
      ]);
      setPlans(planList);
      setInvoices(invoiceList);
      setChildren(childList.children);
    } catch {
      setError('Could not load billing for this month.');
    } finally {
      setLoading(false);
    }
  }, [periodStart]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { setPreview(null); }, [year, month]);

  const run = async <T,>(action: () => Promise<T>, done: string | ((result: T) => string)) => {
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const result = await action();
      setSuccess(typeof done === 'function' ? done(result) : done);
      await load();
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Something went wrong. Check the amounts and dates.');
    } finally {
      setBusy(false);
    }
  };

  const totals = useMemo(() => {
    const live = invoices.filter(i => i.status !== 'void');
    return {
      billed: live.reduce((s, i) => s + Number(i.total), 0),
      outstanding: live.reduce((s, i) => s + Number(i.balance_due), 0),
      families: live.length,
    };
  }, [invoices]);

  const childrenWithoutPlan = useMemo(() => {
    const covered = new Set(plans.map(p => p.child_id));
    return children.filter(c => !covered.has(c.id));
  }, [children, plans]);

  const handlePreview = async () => {
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      setPreview(await billingService.generate(year, month, { dryRun: true, dueDate }));
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? 'Could not preview this month.');
    } finally {
      setBusy(false);
    }
  };

  const handleGenerate = () => run(
    async () => {
      const result = await billingService.generate(year, month, { dueDate });
      setPreview(null);
      return result;
    },
    result => {
      const made = result.created.length;
      const skipped = result.skipped_existing.length;
      return `${made} invoice${made === 1 ? '' : 's'} created for ${money(result.total_billed)}` +
        (skipped ? `; ${skipped} famil${skipped === 1 ? 'y was' : 'ies were'} already billed.` : '.');
    },
  );

  const handleVoid = (inv: Invoice) => {
    const reason = window.prompt(`Void ${inv.invoice_number} for ${inv.family_name ?? 'this family'}? You can add a reason.`, '');
    if (reason === null) return;
    return run(() => billingService.voidInvoice(inv.id, reason), `${inv.invoice_number} voided. You can bill that family again for this month.`);
  };

  const handleSavePlan = (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      name: form.name || 'Tuition',
      amount: form.amount,
      frequency: form.frequency,
      start_date: form.start_date,
      end_date: form.end_date || null,
    };
    if (editingId) {
      return run(async () => {
        await billingService.updatePlan(editingId, payload);
        setEditingId(null);
        setForm(emptyPlan);
      }, 'Plan updated. Invoices already issued keep their amounts.');
    }
    return run(async () => {
      await billingService.createPlan({ ...payload, child_id: form.child_id });
      setForm(emptyPlan);
    }, 'Tuition plan added.');
  };

  const startEdit = (p: TuitionPlan) => {
    setEditingId(p.id);
    setForm({ child_id: p.child_id, amount: p.amount, frequency: p.frequency, start_date: p.start_date, end_date: p.end_date ?? '', name: p.name });
    setTab('plans');
  };

  const handleEndPlan = (p: TuitionPlan) => {
    if (!window.confirm(`Stop billing ${p.child_name ?? 'this child'} for "${p.name}"? Past invoices stay as they are.`)) return;
    return run(() => billingService.endPlan(p.id), 'Plan ended.');
  };

  const years = Array.from({ length: 3 }, (_, i) => now.getFullYear() + 1 - i);

  return (
    <AdminLayout>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Billing</h1>
          <p className="mt-1 text-gray-600">Tuition plans and monthly family invoices. Nothing here charges a card.</p>
        </div>
        <div className="flex gap-2">
          <select aria-label="Billing month" value={month} onChange={e => setMonth(Number(e.target.value))} className="rounded-lg border-gray-300 text-sm">
            {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
          </select>
          <select aria-label="Billing year" value={year} onChange={e => setYear(Number(e.target.value))} className="rounded-lg border-gray-300 text-sm">
            {years.map(y => <option key={y} value={y}>{y}</option>)}
          </select>
        </div>
      </div>

      {error && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
      {success && <div className="mb-4 p-3 bg-green-50 border border-green-200 text-green-700 rounded-lg text-sm">{success}</div>}

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        {[
          { label: `Billed for ${MONTHS[month - 1]}`, value: money(totals.billed) },
          { label: 'Still owed', value: money(totals.outstanding) },
          { label: 'Families billed', value: String(totals.families) },
        ].map(s => (
          <div key={s.label} className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
            <p className="text-sm text-gray-500">{s.label}</p>
            <p className="mt-1 text-2xl font-bold text-gray-900">{s.value}</p>
          </div>
        ))}
      </div>

      <div className="mb-4 flex gap-2 border-b">
        {(['invoices', 'plans'] as const).map(t => (
          <button key={t} type="button" onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${tab === t ? 'border-primary-600 text-primary-700' : 'border-transparent text-gray-500 hover:text-gray-700'}`}>
            {t === 'invoices' ? 'Invoices' : `Tuition plans (${plans.length})`}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="p-12 text-center text-gray-500">Loading billing…</div>
      ) : tab === 'invoices' ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <section className="lg:col-span-2 bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">{MONTHS[month - 1]} {year} invoices</h2>
            {invoices.length === 0 ? (
              <p className="text-sm text-gray-500">No invoices for this month yet. Preview and create them on the right.</p>
            ) : (
              <ul className="divide-y">
                {invoices.map(inv => (
                  <li key={inv.id} className="py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <button type="button" onClick={() => setExpanded(expanded === inv.id ? null : inv.id)} className="text-left">
                        <p className="font-medium text-gray-900">{inv.family_name ?? 'Family'}</p>
                        <p className="text-xs text-gray-500">{inv.invoice_number} · due {shortDate(inv.due_date)}</p>
                      </button>
                      <div className="flex items-center gap-3">
                        <span className={`px-2.5 py-1 rounded-full text-xs font-medium ${STATUS_BADGE[inv.status]}`}>{inv.status}</span>
                        <span className="tabular-nums font-semibold">{money(inv.total)}</span>
                        {inv.status === 'open' && Number(inv.amount_paid) === 0 && (
                          <button type="button" onClick={() => handleVoid(inv)} disabled={busy}
                            className="text-xs text-red-600 hover:underline disabled:opacity-50">Void</button>
                        )}
                      </div>
                    </div>
                    {expanded === inv.id && (
                      <table className="mt-3 w-full text-sm">
                        <tbody>
                          {inv.line_items.map(li => (
                            <tr key={li.id} className="border-t">
                              <td className="py-1.5 text-gray-700">{li.description}</td>
                              <td className="py-1.5 text-right tabular-nums">{money(li.amount)}</td>
                            </tr>
                          ))}
                        </tbody>
                        {inv.notes && (
                          <tfoot><tr><td colSpan={2} className="pt-2 text-xs text-gray-500 whitespace-pre-line">{inv.notes}</td></tr></tfoot>
                        )}
                      </table>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            <h2 className="text-lg font-semibold text-gray-900">Bill {MONTHS[month - 1]}</h2>
            <p className="text-sm text-gray-500 mb-4">Creates one invoice per family from active tuition plans. Families already billed this month are skipped.</p>
            <label htmlFor="due-date" className="block text-sm font-medium text-gray-700 mb-1">Due date (optional)</label>
            <input id="due-date" type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} className="mb-4 w-full rounded-lg border-gray-300 text-sm" />
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={handlePreview} disabled={busy}
                className="px-4 py-2 rounded-lg border border-primary-600 text-primary-700 text-sm font-medium hover:bg-primary-50 disabled:opacity-50">
                Preview
              </button>
              <button type="button" onClick={handleGenerate} disabled={busy}
                className="px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
                Create invoices
              </button>
            </div>

            {preview && (
              <div className="mt-4 text-sm">
                <p className="font-medium text-gray-900">Preview: {money(preview.total_billed)} across {preview.created.length} famil{preview.created.length === 1 ? 'y' : 'ies'}</p>
                <ul className="mt-2 space-y-1">
                  {preview.created.map(f => (
                    <li key={f.parent_id} className="flex justify-between">
                      <span>{f.family} ({f.line_count} charge{f.line_count === 1 ? '' : 's'})</span>
                      <span className="tabular-nums">{money(f.total)}</span>
                    </li>
                  ))}
                </ul>
                {preview.skipped_existing.length > 0 && (
                  <p className="mt-2 text-gray-500">Already billed: {preview.skipped_existing.map(s => s.family).join(', ')}</p>
                )}
                {preview.children_without_parent.length > 0 && (
                  <p className="mt-2 text-yellow-700">No parent linked, so not billed: {preview.children_without_parent.join(', ')}</p>
                )}
              </div>
            )}
          </section>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <section className="lg:col-span-2 bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Active tuition plans</h2>
            {plans.length === 0 ? (
              <p className="text-sm text-gray-500">No tuition plans yet. Add one for each enrolled child.</p>
            ) : (
              <ul className="divide-y">
                {plans.map(p => (
                  <li key={p.id} className="py-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-medium text-gray-900">{p.child_name ?? 'Child'} · {p.name}</p>
                      <p className="text-xs text-gray-500">
                        {money(p.amount)} {FREQUENCY_LABEL[p.frequency].toLowerCase()} · about {money(perMonth(p))} a month · from {shortDate(p.start_date)}
                        {p.end_date ? ` to ${shortDate(p.end_date)}` : ''}
                      </p>
                    </div>
                    <div className="flex gap-3 text-xs">
                      <button type="button" onClick={() => startEdit(p)} className="text-primary-600 hover:underline">Edit</button>
                      <button type="button" onClick={() => handleEndPlan(p)} disabled={busy} className="text-red-600 hover:underline disabled:opacity-50">End</button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {childrenWithoutPlan.length > 0 && (
              <p className="mt-4 text-sm text-yellow-700">
                No tuition plan yet: {childrenWithoutPlan.map(c => `${c.first_name} ${c.last_name}`).join(', ')}
              </p>
            )}
          </section>

          <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">{editingId ? 'Edit plan' : 'Add a tuition plan'}</h2>
            <form onSubmit={handleSavePlan} className="space-y-3 text-sm">
              <div>
                <label htmlFor="plan-child" className="block font-medium text-gray-700 mb-1">Child</label>
                <select id="plan-child" required disabled={!!editingId} value={form.child_id}
                  onChange={e => setForm({ ...form, child_id: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm">
                  <option value="">Choose a child</option>
                  {children.map(c => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="plan-name" className="block font-medium text-gray-700 mb-1">Name</label>
                <input id="plan-name" value={form.name} maxLength={100} onChange={e => setForm({ ...form, name: e.target.value })}
                  className="w-full rounded-lg border-gray-300 text-sm" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="plan-amount" className="block font-medium text-gray-700 mb-1">Amount ($)</label>
                  <input id="plan-amount" type="number" min="0.01" step="0.01" required value={form.amount}
                    onChange={e => setForm({ ...form, amount: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
                <div>
                  <label htmlFor="plan-frequency" className="block font-medium text-gray-700 mb-1">How often</label>
                  <select id="plan-frequency" value={form.frequency} onChange={e => setForm({ ...form, frequency: e.target.value as Frequency })}
                    className="w-full rounded-lg border-gray-300 text-sm">
                    {(Object.keys(FREQUENCY_LABEL) as Frequency[]).map(f => <option key={f} value={f}>{FREQUENCY_LABEL[f]}</option>)}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="plan-start" className="block font-medium text-gray-700 mb-1">First charge</label>
                  <input id="plan-start" type="date" required value={form.start_date}
                    onChange={e => setForm({ ...form, start_date: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
                <div>
                  <label htmlFor="plan-end" className="block font-medium text-gray-700 mb-1">Last day (optional)</label>
                  <input id="plan-end" type="date" value={form.end_date} min={form.start_date}
                    onChange={e => setForm({ ...form, end_date: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
              </div>
              <p className="text-xs text-gray-500">Weekly and every-2-weeks plans repeat from the first charge date. Monthly plans charge on that day each month.</p>
              <div className="flex gap-2">
                <button type="submit" disabled={busy}
                  className="px-4 py-2 rounded-lg bg-primary-600 text-white font-medium hover:bg-primary-700 disabled:opacity-50">
                  {editingId ? 'Save changes' : 'Add plan'}
                </button>
                {editingId && (
                  <button type="button" onClick={() => { setEditingId(null); setForm(emptyPlan); }}
                    className="px-4 py-2 rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-50">Cancel</button>
                )}
              </div>
            </form>
          </section>
        </div>
      )}
    </AdminLayout>
  );
};
