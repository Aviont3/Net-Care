import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { childrenService } from '@/services/childrenService';
import {
  billingService,
  type BillingSettings,
  type FamilyBalance,
  type Frequency,
  type GenerateSummary,
  type PaymentMethod,
  type Receipt,
  type Subsidy,
  type SubsidySummary,
  type Invoice,
  type InvoiceStatus,
  type TuitionPlan,
} from '@/services/billingService';
import type { Child } from '@/types';

// Billing (#40): tuition plans and monthly family invoices.
// Records only. Nothing on this page charges a card or moves money.

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const FREQUENCY_LABEL: Record<Frequency, string> = { weekly: 'Weekly', biweekly: 'Every 2 weeks', monthly: 'Monthly' };
const METHOD_LABEL: Record<PaymentMethod, string> = { cash: 'Cash', check: 'Check', money_order: 'Money order', other: 'Other' };
const STATUS_BADGE: Record<InvoiceStatus, string> = {
  open: 'bg-yellow-100 text-yellow-800',
  paid: 'bg-green-100 text-green-700',
  void: 'bg-gray-100 text-gray-500',
};

const money = (v: number | string | null | undefined) => {
  const n = Number(v ?? 0);
  const text = Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${n < 0 ? '-' : ''}$${text}`;
};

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

const emptyPayment = { amount: '', method: 'cash' as PaymentMethod, paid_on: todayIso(), reference: '' };

const emptySubsidy = {
  child_id: '', program_name: '', payer: '', authorization_number: '', amount: '',
  frequency: 'monthly' as Frequency, start_date: todayIso(), end_date: '',
};

const emptyPlan = { child_id: '', amount: '', frequency: 'weekly' as Frequency, start_date: todayIso(), end_date: '', name: 'Tuition' };

export const BillingPage: React.FC = () => {
  const now = new Date();
  const [tab, setTab] = useState<'invoices' | 'plans' | 'subsidies'>('invoices');
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [dueDate, setDueDate] = useState('');

  const [plans, setPlans] = useState<TuitionPlan[]>([]);
  const [children, setChildren] = useState<Child[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [preview, setPreview] = useState<GenerateSummary | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [balances, setBalances] = useState<FamilyBalance[]>([]);
  const [payment, setPayment] = useState(emptyPayment);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [rules, setRules] = useState<BillingSettings | null>(null);
  const [subsidies, setSubsidies] = useState<Subsidy[]>([]);
  const [subsidySummary, setSubsidySummary] = useState<SubsidySummary | null>(null);
  const [subsidyForm, setSubsidyForm] = useState(emptySubsidy);
  const [editingSubsidyId, setEditingSubsidyId] = useState<string | null>(null);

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
      const [planList, invoiceList, childList, balanceList] = await Promise.all([
        billingService.listPlans(),
        billingService.listInvoices({ period_start: periodStart }),
        childrenService.getChildren({ is_active: true, page_size: 200 }),
        billingService.listBalances(),
      ]);
      const [settingsRow, subsidyList, summary] = await Promise.all([
        billingService.getSettings(),
        billingService.listSubsidies(),
        billingService.subsidySummary(year, month),
      ]);
      setRules(settingsRow);
      setSubsidies(subsidyList);
      setSubsidySummary(summary);
      setBalances(balanceList);
      setPlans(planList);
      setInvoices(invoiceList);
      setChildren(childList.children);
    } catch {
      setError('Could not load billing for this month.');
    } finally {
      setLoading(false);
    }
  }, [periodStart, year, month]);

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

  const openInvoice = (inv: Invoice) => {
    setExpanded(expanded === inv.id ? null : inv.id);
    setPayment({ ...emptyPayment, amount: inv.balance_due });
  };

  const handleRecordPayment = (inv: Invoice) => (e: React.FormEvent) => {
    e.preventDefault();
    return run(async () => {
      const saved = await billingService.recordPayment(inv.id, payment);
      setReceipt(await billingService.getReceipt(saved.id));
      setPayment(emptyPayment);
      return saved;
    }, saved => `Payment of ${money(saved.amount)} recorded for ${inv.family_name ?? 'this family'} (receipt ${saved.receipt_number}).`);
  };

  const handleLateFees = async () => {
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const preview = await billingService.applyLateFees(true);
      if (!preview.enabled) {
        setError('Late fees are turned off. Turn them on under Tuition plans, in Billing rules.');
        return;
      }
      if (preview.charged.length === 0) {
        setSuccess('No invoices are overdue past the grace days.');
        return;
      }
      const names = preview.charged.map(c => c.family).join(', ');
      if (!window.confirm(`Add a ${money(preview.fee_amount)} late fee for ${names}?`)) return;
      const result = await billingService.applyLateFees(false);
      setSuccess(`Late fee added to ${result.charged.length} invoice${result.charged.length === 1 ? '' : 's'}.`);
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? 'Could not add late fees.');
    } finally {
      setBusy(false);
    }
  };

  const handleRunNow = async () => {
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const preview = await billingService.runBilling(true);
      const parts: string[] = [];
      if (preview.invoices_ran && preview.invoices_created > 0) {
        parts.push(`create ${preview.invoices_created} invoice${preview.invoices_created === 1 ? '' : 's'} (${money(preview.total_billed)})`);
      }
      if (preview.late_fees_added > 0) {
        parts.push(`add ${preview.late_fees_added} late fee${preview.late_fees_added === 1 ? '' : 's'} (${money(preview.late_fee_total)})`);
      }
      if (parts.length === 0) {
        setSuccess(`Nothing to do today. ${preview.invoice_note}`);
        return;
      }
      if (!window.confirm(`Billing run would ${parts.join(' and ')}. Go ahead?`)) return;
      const result = await billingService.runBilling(false);
      setSuccess(`${result.invoice_note}${result.late_fees_ran ? ` ${result.late_fees_added} late fee(s) added.` : ''}`);
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? 'Could not run billing.');
    } finally {
      setBusy(false);
    }
  };

  const handleWaive = (inv: Invoice) => {
    if (!window.confirm(`Waive the late fee on ${inv.invoice_number}?`)) return;
    return run(() => billingService.waiveLateFee(inv.id), 'Late fee waived.');
  };

  const saveRules = (e: React.FormEvent) => {
    e.preventDefault();
    if (!rules) return;
    return run(() => billingService.updateSettings(rules), 'Billing rules saved. Invoices already issued are not changed.');
  };

  const handleSaveSubsidy = (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      program_name: subsidyForm.program_name,
      payer: subsidyForm.payer || null,
      authorization_number: subsidyForm.authorization_number || null,
      amount: subsidyForm.amount,
      frequency: subsidyForm.frequency,
      start_date: subsidyForm.start_date,
      end_date: subsidyForm.end_date || null,
    };
    if (editingSubsidyId) {
      return run(async () => {
        await billingService.updateSubsidy(editingSubsidyId, payload);
        setEditingSubsidyId(null);
        setSubsidyForm(emptySubsidy);
      }, 'Subsidy updated. Invoices already issued keep their amounts.');
    }
    return run(async () => {
      await billingService.createSubsidy({ ...payload, child_id: subsidyForm.child_id });
      setSubsidyForm(emptySubsidy);
    }, 'Subsidy added. It will come off the family\'s next invoices.');
  };

  const startEditSubsidy = (sub: Subsidy) => {
    setEditingSubsidyId(sub.id);
    setSubsidyForm({
      child_id: sub.child_id, program_name: sub.program_name, payer: sub.payer ?? '',
      authorization_number: sub.authorization_number ?? '', amount: sub.amount, frequency: sub.frequency,
      start_date: sub.start_date, end_date: sub.end_date ?? '',
    });
  };

  const handleEndSubsidy = (sub: Subsidy) => {
    if (!window.confirm(`Stop applying ${sub.program_name} for ${sub.child_name ?? 'this child'}? Past invoices stay as they are.`)) return;
    return run(() => billingService.endSubsidy(sub.id), 'Subsidy ended.');
  };

  const handleUndoPayment = (paymentId: string, label: string) => {
    const reason = window.prompt(`Undo payment ${label}? The family will owe that amount again. You can add a reason.`, '');
    if (reason === null) return;
    return run(() => billingService.voidPayment(paymentId, reason), `Payment ${label} undone.`);
  };

  const showReceipt = (paymentId: string) =>
    run(async () => setReceipt(await billingService.getReceipt(paymentId)), '');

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
        {(['invoices', 'plans', 'subsidies'] as const).map(t => (
          <button key={t} type="button" onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${tab === t ? 'border-primary-600 text-primary-700' : 'border-transparent text-gray-500 hover:text-gray-700'}`}>
            {t === 'invoices' ? 'Invoices' : t === 'plans' ? `Tuition plans (${plans.length})` : `Subsidies (${subsidies.length})`}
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
                      <button type="button" onClick={() => openInvoice(inv)} className="text-left">
                        <p className="font-medium text-gray-900">{inv.family_name ?? 'Family'}</p>
                        <p className="text-xs text-gray-500">{inv.invoice_number} · due {shortDate(inv.due_date)}</p>
                      </button>
                      <div className="flex items-center gap-3">
                        <span className={`px-2.5 py-1 rounded-full text-xs font-medium ${STATUS_BADGE[inv.status]}`}>{inv.status}</span>
                        <span className="tabular-nums font-semibold">{money(inv.total)}</span>
                        {inv.status === 'open' && Number(inv.amount_paid) > 0 && (
                          <span className="text-xs text-gray-500 tabular-nums">{money(inv.balance_due)} left</span>
                        )}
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
                              <td className={`py-1.5 ${li.item_type === 'discount' || li.item_type === 'subsidy' ? 'text-green-700' : li.item_type === 'fee' ? 'text-red-700' : 'text-gray-700'}`}>
                                {li.description}
                                {li.item_type === 'fee' && li.description.startsWith('Late fee') && inv.status === 'open' && (
                                  <button type="button" onClick={() => handleWaive(inv)} disabled={busy}
                                    className="ml-2 text-xs text-primary-600 hover:underline disabled:opacity-50">Waive</button>
                                )}
                              </td>
                              <td className="py-1.5 text-right tabular-nums">{money(li.amount)}</td>
                            </tr>
                          ))}
                        </tbody>
                        {inv.notes && (
                          <tfoot><tr><td colSpan={2} className="pt-2 text-xs text-gray-500 whitespace-pre-line">{inv.notes}</td></tr></tfoot>
                        )}
                      </table>
                    )}
                    {expanded === inv.id && inv.payments.length > 0 && (
                      <div className="mt-3">
                        <p className="text-xs font-medium uppercase tracking-wide text-gray-500 mb-1">Payments</p>
                        <ul className="space-y-1 text-sm">
                          {inv.payments.map(p => (
                            <li key={p.id} className={`flex flex-wrap items-center justify-between gap-2 ${p.is_void ? 'text-gray-400 line-through' : ''}`}>
                              <span>
                                {shortDate(p.paid_on)} · {METHOD_LABEL[p.method]}{p.reference ? ` #${p.reference}` : ''} · {p.receipt_number}
                              </span>
                              <span className="flex items-center gap-3">
                                <span className="tabular-nums">{money(p.amount)}</span>
                                {!p.is_void && (
                                  <>
                                    <button type="button" onClick={() => showReceipt(p.id)} disabled={busy}
                                      className="text-xs text-primary-600 hover:underline disabled:opacity-50">Receipt</button>
                                    <button type="button" onClick={() => handleUndoPayment(p.id, p.receipt_number)} disabled={busy}
                                      className="text-xs text-red-600 hover:underline disabled:opacity-50">Undo</button>
                                  </>
                                )}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {expanded === inv.id && inv.status === 'open' && (
                      <form onSubmit={handleRecordPayment(inv)} className="mt-3 rounded-lg bg-gray-50 p-3 text-sm">
                        <p className="font-medium text-gray-900 mb-2">Record a payment received</p>
                        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                          <input aria-label="Amount" type="number" min="0.01" step="0.01" max={inv.balance_due} required
                            value={payment.amount} onChange={e => setPayment({ ...payment, amount: e.target.value })}
                            className="rounded-lg border-gray-300 text-sm" placeholder="Amount" />
                          <select aria-label="Method" value={payment.method}
                            onChange={e => setPayment({ ...payment, method: e.target.value as PaymentMethod })}
                            className="rounded-lg border-gray-300 text-sm">
                            {(Object.keys(METHOD_LABEL) as PaymentMethod[]).map(m => <option key={m} value={m}>{METHOD_LABEL[m]}</option>)}
                          </select>
                          <input aria-label="Date received" type="date" required value={payment.paid_on}
                            onChange={e => setPayment({ ...payment, paid_on: e.target.value })} className="rounded-lg border-gray-300 text-sm" />
                          <input aria-label="Check or reference number" maxLength={64} value={payment.reference}
                            onChange={e => setPayment({ ...payment, reference: e.target.value })}
                            className="rounded-lg border-gray-300 text-sm" placeholder="Check #" />
                        </div>
                        <button type="submit" disabled={busy}
                          className="mt-2 px-3 py-1.5 rounded-lg bg-primary-600 text-white font-medium hover:bg-primary-700 disabled:opacity-50">
                          Save payment
                        </button>
                      </form>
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
            {rules?.late_fee_enabled && (
              <button type="button" onClick={handleLateFees} disabled={busy}
                className="mt-3 text-sm text-red-700 hover:underline disabled:opacity-50">
                Add late fees to overdue invoices ({money(rules.late_fee_amount)} after {rules.late_fee_grace_days} grace day{rules.late_fee_grace_days === 1 ? '' : 's'})
              </button>
            )}

            {balances.length > 0 && (
              <div className="mt-6 border-t pt-4">
                <h3 className="text-sm font-semibold text-gray-900 mb-2">Families who still owe (all months)</h3>
                <ul className="space-y-1 text-sm">
                  {balances.map(b => (
                    <li key={b.parent_id} className="flex justify-between gap-2">
                      <span>
                        {b.family}
                        <span className="text-xs text-gray-500"> · {b.open_invoices} open · oldest due {shortDate(b.oldest_due_date)}</span>
                      </span>
                      <span className="tabular-nums font-medium">{money(b.balance_due)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {preview && (
              <div className="mt-4 text-sm">
                <p className="font-medium text-gray-900">Preview: {money(preview.total_billed)} across {preview.created.length} famil{preview.created.length === 1 ? 'y' : 'ies'}</p>
                <ul className="mt-2 space-y-1">
                  {preview.created.map(f => (
                    <li key={f.parent_id} className="flex justify-between">
                      <span>
                        {f.family} ({f.line_count} charge{f.line_count === 1 ? '' : 's'})
                        {Number(f.discount ?? 0) > 0 && <span className="text-green-700"> · sibling discount {money(f.discount)}</span>}
                        {Number(f.subsidy ?? 0) > 0 && <span className="text-green-700"> · subsidy {money(f.subsidy)}</span>}
                      </span>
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
      ) : tab === 'subsidies' ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <section className="lg:col-span-2 bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            {subsidySummary && subsidySummary.ending_soon.length > 0 && (
              <div className="mb-4 rounded-lg bg-yellow-50 border border-yellow-200 p-3 text-sm text-yellow-800">
                <p className="font-medium">Authorizations ending in the next 30 days</p>
                <ul className="mt-1">
                  {subsidySummary.ending_soon.map(e => (
                    <li key={e.subsidy_id}>{e.child_name}: {e.program_name} ends {shortDate(e.end_date)} ({e.days_left} day{e.days_left === 1 ? '' : 's'})</li>
                  ))}
                </ul>
              </div>
            )}
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Active subsidies and vouchers</h2>
            {subsidies.length === 0 ? (
              <p className="text-sm text-gray-500">No subsidies yet. Add one when a child's care is partly paid by an assistance program or voucher.</p>
            ) : (
              <ul className="divide-y">
                {subsidies.map(sub => (
                  <li key={sub.id} className="py-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-medium text-gray-900">{sub.child_name ?? 'Child'} · {sub.program_name}</p>
                      <p className="text-xs text-gray-500">
                        {money(sub.amount)} {FREQUENCY_LABEL[sub.frequency].toLowerCase()}
                        {sub.payer ? ` · paid by ${sub.payer}` : ''}
                        {` · from ${shortDate(sub.start_date)}`}
                        {sub.end_date ? ` to ${shortDate(sub.end_date)}` : ''}
                      </p>
                    </div>
                    <div className="flex gap-3 text-xs">
                      <button type="button" onClick={() => startEditSubsidy(sub)} className="text-primary-600 hover:underline">Edit</button>
                      <button type="button" onClick={() => handleEndSubsidy(sub)} disabled={busy} className="text-red-600 hover:underline disabled:opacity-50">End</button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {subsidySummary && subsidySummary.programs.length > 0 && (
              <div className="mt-6 border-t pt-4 text-sm">
                <h3 className="font-semibold text-gray-900 mb-2">Expected from programs for {MONTHS[month - 1]} invoices</h3>
                <ul className="space-y-1">
                  {subsidySummary.programs.map(prog => (
                    <li key={`${prog.program_name}-${prog.payer ?? ''}`} className="flex justify-between gap-2">
                      <span>{prog.program_name}{prog.payer ? ` (${prog.payer})` : ''} · {prog.child_count} child{prog.child_count === 1 ? '' : 'ren'}</span>
                      <span className="tabular-nums font-medium">{money(prog.expected_amount)}</span>
                    </li>
                  ))}
                </ul>
                <p className="mt-2 font-medium text-gray-900">Total expected: {money(subsidySummary.total_expected)}</p>
              </div>
            )}
          </section>

          <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">{editingSubsidyId ? 'Edit subsidy' : 'Add a subsidy or voucher'}</h2>
            <form onSubmit={handleSaveSubsidy} className="space-y-3 text-sm">
              <div>
                <label htmlFor="sub-child" className="block font-medium text-gray-700 mb-1">Child</label>
                <select id="sub-child" required disabled={!!editingSubsidyId} value={subsidyForm.child_id}
                  onChange={e => setSubsidyForm({ ...subsidyForm, child_id: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm">
                  <option value="">Choose a child</option>
                  {children.map(c => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="sub-program" className="block font-medium text-gray-700 mb-1">Program</label>
                <input id="sub-program" required maxLength={100} value={subsidyForm.program_name} placeholder="e.g. CCAP"
                  onChange={e => setSubsidyForm({ ...subsidyForm, program_name: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="sub-payer" className="block font-medium text-gray-700 mb-1">Paid by (optional)</label>
                  <input id="sub-payer" maxLength={150} value={subsidyForm.payer}
                    onChange={e => setSubsidyForm({ ...subsidyForm, payer: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
                <div>
                  <label htmlFor="sub-auth" className="block font-medium text-gray-700 mb-1">Authorization # (optional)</label>
                  <input id="sub-auth" maxLength={64} value={subsidyForm.authorization_number}
                    onChange={e => setSubsidyForm({ ...subsidyForm, authorization_number: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="sub-amount" className="block font-medium text-gray-700 mb-1">Amount ($)</label>
                  <input id="sub-amount" type="number" min="0.01" step="0.01" required value={subsidyForm.amount}
                    onChange={e => setSubsidyForm({ ...subsidyForm, amount: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
                <div>
                  <label htmlFor="sub-frequency" className="block font-medium text-gray-700 mb-1">How often</label>
                  <select id="sub-frequency" value={subsidyForm.frequency}
                    onChange={e => setSubsidyForm({ ...subsidyForm, frequency: e.target.value as Frequency })} className="w-full rounded-lg border-gray-300 text-sm">
                    {(Object.keys(FREQUENCY_LABEL) as Frequency[]).map(f => <option key={f} value={f}>{FREQUENCY_LABEL[f]}</option>)}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="sub-start" className="block font-medium text-gray-700 mb-1">Starts</label>
                  <input id="sub-start" type="date" required value={subsidyForm.start_date}
                    onChange={e => setSubsidyForm({ ...subsidyForm, start_date: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
                <div>
                  <label htmlFor="sub-end" className="block font-medium text-gray-700 mb-1">Authorization ends</label>
                  <input id="sub-end" type="date" min={subsidyForm.start_date} value={subsidyForm.end_date}
                    onChange={e => setSubsidyForm({ ...subsidyForm, end_date: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                </div>
              </div>
              <p className="text-xs text-gray-500">Each covered date takes this amount off the family's invoice, never more than that child's tuition.</p>
              <div className="flex gap-2">
                <button type="submit" disabled={busy}
                  className="px-4 py-2 rounded-lg bg-primary-600 text-white font-medium hover:bg-primary-700 disabled:opacity-50">
                  {editingSubsidyId ? 'Save changes' : 'Add subsidy'}
                </button>
                {editingSubsidyId && (
                  <button type="button" onClick={() => { setEditingSubsidyId(null); setSubsidyForm(emptySubsidy); }}
                    className="px-4 py-2 rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-50">Cancel</button>
                )}
              </div>
            </form>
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

            {rules && (
              <form onSubmit={saveRules} className="mt-6 border-t pt-4 space-y-3 text-sm">
                <h3 className="font-semibold text-gray-900">Billing rules</h3>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={rules.auto_invoice_enabled}
                    onChange={e => setRules({ ...rules, auto_invoice_enabled: e.target.checked })} />
                  Create each month's invoices automatically
                </label>
                {rules.auto_invoice_enabled && (
                  <div className="grid grid-cols-2 gap-2 pl-6">
                    <div>
                      <label htmlFor="invoice-day" className="block text-gray-700 mb-1">On day of month</label>
                      <input id="invoice-day" type="number" min="1" max="28" value={rules.invoice_day}
                        onChange={e => setRules({ ...rules, invoice_day: Number(e.target.value) })} className="w-full rounded-lg border-gray-300 text-sm" />
                    </div>
                    <div>
                      <label htmlFor="due-days" className="block text-gray-700 mb-1">Due after (days)</label>
                      <input id="due-days" type="number" min="0" max="60" value={rules.invoice_due_days}
                        onChange={e => setRules({ ...rules, invoice_due_days: Number(e.target.value) })} className="w-full rounded-lg border-gray-300 text-sm" />
                    </div>
                    <p className="col-span-2 text-xs text-gray-500">Runs once a day. Families already billed for the month are skipped.</p>
                  </div>
                )}
                <p className="text-xs text-gray-500">
                  {rules.last_run_at
                    ? `Last billing run ${new Date(rules.last_run_at).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}: ${rules.last_run_note ?? ''}`
                    : 'The daily billing run hasn\'t run yet.'}
                </p>
                <button type="button" onClick={handleRunNow} disabled={busy}
                  className="text-primary-700 hover:underline disabled:opacity-50">
                  Run billing now
                </button>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={rules.sibling_discount_enabled}
                    onChange={e => setRules({ ...rules, sibling_discount_enabled: e.target.checked })} />
                  Sibling discount
                </label>
                {rules.sibling_discount_enabled && (
                  <div>
                    <label htmlFor="sibling-percent" className="block text-gray-700 mb-1">Percent off each extra child</label>
                    <input id="sibling-percent" type="number" min="0" max="100" step="0.5" value={rules.sibling_discount_percent}
                      onChange={e => setRules({ ...rules, sibling_discount_percent: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                    <p className="mt-1 text-xs text-gray-500">The child with the most tuition pays in full. Brothers and sisters get this much off.</p>
                  </div>
                )}
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={rules.late_fee_enabled}
                    onChange={e => setRules({ ...rules, late_fee_enabled: e.target.checked })} />
                  Late fees
                </label>
                {rules.late_fee_enabled && (
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label htmlFor="late-fee" className="block text-gray-700 mb-1">Fee ($)</label>
                      <input id="late-fee" type="number" min="0" step="0.01" value={rules.late_fee_amount}
                        onChange={e => setRules({ ...rules, late_fee_amount: e.target.value })} className="w-full rounded-lg border-gray-300 text-sm" />
                    </div>
                    <div>
                      <label htmlFor="grace-days" className="block text-gray-700 mb-1">Grace days</label>
                      <input id="grace-days" type="number" min="0" max="60" value={rules.late_fee_grace_days}
                        onChange={e => setRules({ ...rules, late_fee_grace_days: Number(e.target.value) })} className="w-full rounded-lg border-gray-300 text-sm" />
                    </div>
                  </div>
                )}
                <button type="submit" disabled={busy}
                  className="px-4 py-2 rounded-lg border border-primary-600 text-primary-700 font-medium hover:bg-primary-50 disabled:opacity-50">
                  Save rules
                </button>
              </form>
            )}
          </section>
        </div>
      )}
      {receipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-label="Payment receipt">
          <style>{'@media print { body * { visibility: hidden; } #billing-receipt, #billing-receipt * { visibility: visible; } #billing-receipt { position: absolute; left: 0; top: 0; width: 100%; box-shadow: none; } }'}</style>
          <div id="billing-receipt" className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl text-sm">
            <h2 className="text-lg font-bold text-gray-900">Payment receipt</h2>
            <p className="text-gray-500">{receipt.receipt_number}{receipt.is_void ? ' · VOID' : ''}</p>
            <dl className="mt-4 space-y-1">
              {[
                ['Family', receipt.family_name],
                ['Date received', shortDate(receipt.paid_on)],
                ['Paid by', `${METHOD_LABEL[receipt.method]}${receipt.reference ? ` #${receipt.reference}` : ''}`],
                ['For invoice', `${receipt.invoice_number} (${shortDate(receipt.period_start)} to ${shortDate(receipt.period_end)})`],
                ['Amount received', money(receipt.amount)],
                ['Invoice total', money(receipt.invoice_total)],
                ['Paid to date', money(receipt.total_paid_to_date)],
                ['Balance left', money(receipt.balance_remaining)],
                ...(receipt.recorded_by ? [['Recorded by', receipt.recorded_by]] : []),
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4">
                  <dt className="text-gray-500">{label}</dt>
                  <dd className="text-right font-medium text-gray-900">{value}</dd>
                </div>
              ))}
            </dl>
            <div className="mt-6 flex gap-2 print:hidden">
              <button type="button" onClick={() => window.print()}
                className="px-4 py-2 rounded-lg bg-primary-600 text-white font-medium hover:bg-primary-700">Print</button>
              <button type="button" onClick={() => setReceipt(null)}
                className="px-4 py-2 rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-50">Close</button>
            </div>
          </div>
        </div>
      )}
    </AdminLayout>
  );
};
