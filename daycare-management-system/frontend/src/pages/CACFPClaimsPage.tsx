import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { errorText } from '@/utils/errors';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { useAuth } from '@/context/AuthContext';
import {
  cacfpService,
  type Claim,
  type ClaimCalculation,
  type ReconciliationResult,
  type ClaimReadiness,
} from '@/services/cacfpService';
import { ClaimReadinessChecklist } from '@/components/cacfp/ClaimReadinessChecklist';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const MEAL_LABELS: Record<string, string> = { breakfast: 'Breakfast', lunch: 'Lunch', supper: 'Supper', snack: 'Snack' };

const STATUS_BADGE: Record<string, string> = {
  draft: 'bg-gray-100 text-gray-700',
  submitted: 'bg-blue-100 text-blue-700',
  approved: 'bg-green-100 text-green-700',
};

const money = (v: number | string | null | undefined) =>
  `$${Number(v ?? 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** Previous calendar month: claims are filed for the month that just ended. */
function defaultPeriod() {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() - 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
}

export const CACFPClaimsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const [{ year, month }, setPeriod] = useState(defaultPeriod);
  const [preview, setPreview] = useState<ClaimCalculation | null>(null);
  const [recon, setRecon] = useState<ReconciliationResult | null>(null);
  const [readiness, setReadiness] = useState<ClaimReadiness | null>(null);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const savedClaim = claims.find(c => c.claim_year === year && c.claim_month === month);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [calc, rec, list, ready] = await Promise.all([
        cacfpService.calculate(year, month),
        cacfpService.reconcile(year, month),
        cacfpService.listClaims(year),
        cacfpService.readiness(year, month),
      ]);
      setPreview(calc);
      setRecon(rec);
      setReadiness(ready);
      setClaims(list);
      setNotes(list.find(c => c.claim_month === month)?.notes ?? '');
    } catch {
      setError('Could not load claim data for this month.');
    } finally {
      setLoading(false);
    }
  }, [year, month]);

  useEffect(() => { load(); }, [load]);

  const ytd = useMemo(() => {
    const filed = claims.filter(c => c.status !== 'draft');
    return {
      total: filed.reduce((sum, c) => sum + Number(c.total_reimbursement ?? 0), 0),
      months: filed.length,
      meals: filed.reduce((s, c) => s + c.breakfast_count + c.lunch_count + c.supper_count + c.snack_count, 0),
    };
  }, [claims]);

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      await action();
      setSuccess(done);
      await load();
    } catch (e: any) {
      setError(errorText(e, 'Something went wrong.'));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveDraft = () => {
    if (!preview) return;
    const { breakdown: _breakdown, ...fields } = preview;
    return run(() => cacfpService.saveDraft({ ...fields, notes: notes || undefined }), 'Draft saved.');
  };

  const handleSubmit = () => {
    if (!savedClaim) return;
    if (readiness && readiness.failing > 0 && !window.confirm(`The claim-ready checklist has ${readiness.failing} item(s) to fix. Submit anyway?`)) return;
    if (recon && !recon.all_valid && !window.confirm('Reconciliation found days with more meals than children present. Submit anyway?')) return;
    return run(() => cacfpService.submit(savedClaim.id), 'Claim marked as submitted.');
  };

  const locked = savedClaim && savedClaim.status !== 'draft';
  const years = Array.from({ length: 4 }, (_, i) => new Date().getFullYear() - i);

  return (
    <AdminLayout>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between print:hidden">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">CACFP Claims</h1>
          <p className="mt-1 text-gray-600">Monthly meal reimbursement claims for the Child and Adult Care Food Program.</p>
        </div>
        <div className="flex gap-2">
          <select aria-label="Claim month" value={month} onChange={e => setPeriod({ year, month: Number(e.target.value) })}
            className="rounded-lg border-gray-300 text-sm">
            {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
          </select>
          <select aria-label="Claim year" value={year} onChange={e => setPeriod({ year: Number(e.target.value), month })}
            className="rounded-lg border-gray-300 text-sm">
            {years.map(y => <option key={y} value={y}>{y}</option>)}
          </select>
        </div>
      </div>

      {error && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
      {success && <div className="mb-4 p-3 bg-green-50 border border-green-200 text-green-700 rounded-lg text-sm">{success}</div>}

      {/* Year to date */}
      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        {[
          { label: `${year} reimbursement filed`, value: money(ytd.total) },
          { label: 'Months filed', value: `${ytd.months} / 12` },
          { label: 'Meals claimed', value: ytd.meals.toLocaleString() },
        ].map(s => (
          <div key={s.label} className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
            <p className="text-sm text-gray-500">{s.label}</p>
            <p className="mt-1 text-2xl font-bold text-gray-900">{s.value}</p>
          </div>
        ))}
      </div>

      {!loading && readiness && (
        <div className="mb-6">
          <ClaimReadinessChecklist readiness={readiness} />
        </div>
      )}

      {loading ? (
        <div className="p-12 text-center text-gray-500">Calculating claim…</div>
      ) : preview && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Claim */}
          <section className="lg:col-span-2 bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            <div className="flex items-start justify-between mb-4">
              <div>
                <h2 className="text-xl font-semibold text-gray-900">{MONTHS[month - 1]} {year}</h2>
                <p className="text-sm text-gray-500">
                  {preview.operating_days} operating days · {preview.total_attendance} attendance records
                </p>
              </div>
              <span className={`px-2.5 py-1 rounded-full text-xs font-medium ${STATUS_BADGE[savedClaim?.status ?? 'draft']}`}>
                {savedClaim ? savedClaim.status : 'not saved'}
              </span>
            </div>

            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-gray-500 border-b">
                  <th className="py-2 font-medium">Meal</th>
                  <th className="py-2 font-medium text-right">Served</th>
                  <th className="py-2 font-medium text-right">Free</th>
                  <th className="py-2 font-medium text-right">Reduced</th>
                  <th className="py-2 font-medium text-right">Paid</th>
                  <th className="py-2 font-medium text-right">Amount</th>
                </tr>
              </thead>
              <tbody>
                {preview.breakdown.length === 0 && (
                  <tr><td colSpan={6} className="py-6 text-center text-gray-500">
                    No CACFP-compliant meals logged this month, or no children have an eligibility record.
                  </td></tr>
                )}
                {preview.breakdown.map(b => (
                  <tr key={b.meal_type} className="border-b last:border-0">
                    <td className="py-2">{MEAL_LABELS[b.meal_type] ?? b.meal_type}</td>
                    <td className="py-2 text-right tabular-nums">{b.total_served}</td>
                    <td className="py-2 text-right tabular-nums">{b.free_meals}</td>
                    <td className="py-2 text-right tabular-nums">{b.reduced_meals}</td>
                    <td className="py-2 text-right tabular-nums">{b.paid_meals}</td>
                    <td className="py-2 text-right tabular-nums">{money(b.subtotal)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="font-semibold">
                  <td className="pt-3" colSpan={5}>Estimated reimbursement</td>
                  <td className="pt-3 text-right tabular-nums">{money(preview.total_reimbursement)}</td>
                </tr>
              </tfoot>
            </table>

            <p className="mt-3 text-xs text-gray-500">
              Enrollment by tier: {preview.free_enrolled} free · {preview.reduced_enrolled} reduced · {preview.paid_enrolled} paid.
              Lunch and supper include cash-in-lieu of USDA Foods.
            </p>

            {locked && savedClaim && Number(savedClaim.total_reimbursement) !== preview.total_reimbursement && (
              <p className="mt-3 text-sm text-yellow-700">
                The filed claim was {money(savedClaim.total_reimbursement)}; meals logged since then change the live estimate.
              </p>
            )}

            <div className="mt-6 print:hidden">
              <label htmlFor="claim-notes" className="block text-sm font-medium text-gray-700 mb-1">Notes</label>
              <textarea id="claim-notes" rows={2} value={notes} onChange={e => setNotes(e.target.value)} disabled={!!locked}
                className="w-full rounded-lg border-gray-300 text-sm" placeholder="Optional notes for this claim" />
              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={handleSaveDraft} disabled={busy || !!locked}
                  className="px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
                  {savedClaim?.status === 'draft' ? 'Update draft' : 'Save draft'}
                </button>
                {isAdmin && (
                  <button type="button" onClick={handleSubmit} disabled={busy || savedClaim?.status !== 'draft'}
                    className="px-4 py-2 rounded-lg border border-primary-600 text-primary-700 text-sm font-medium hover:bg-primary-50 disabled:opacity-50">
                    Mark as submitted
                  </button>
                )}
                <button type="button" onClick={() => run(() => cacfpService.downloadCsv(year, month), 'CSV downloaded.')} disabled={busy}
                  className="px-4 py-2 rounded-lg border border-gray-300 text-gray-700 text-sm font-medium hover:bg-gray-50 disabled:opacity-50">
                  Download WINS CSV
                </button>
                <button type="button" onClick={() => window.print()}
                  className="px-4 py-2 rounded-lg border border-gray-300 text-gray-700 text-sm font-medium hover:bg-gray-50">
                  Print / save PDF
                </button>
              </div>
            </div>
          </section>

          {/* Reconciliation */}
          <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
            <h2 className="text-lg font-semibold text-gray-900">Reconciliation check</h2>
            <p className="text-sm text-gray-500 mb-4">Up to 5 sampled days: each meal service must not exceed children present.</p>
            {recon && recon.days_checked === 0 ? (
              <p className="text-sm text-gray-500">No meal days to check.</p>
            ) : recon && (
              <>
                <p className={`mb-3 text-sm font-medium ${recon.all_valid ? 'text-green-700' : 'text-red-700'}`}>
                  {recon.all_valid ? 'All sampled days pass.' : 'Some days have more meals than children present.'}
                </p>
                <ul className="space-y-2 text-sm">
                  {recon.results.map(r => (
                    <li key={r.date} className="flex justify-between">
                      <span>{new Date(r.date + 'T00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}</span>
                      <span className={r.valid ? 'text-gray-700' : 'text-red-700 font-medium'}>
                        {r.meal_count} meals / {r.attendance_count} present
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <button type="button" onClick={load} disabled={busy}
              className="mt-4 text-sm text-primary-600 hover:underline print:hidden">Re-sample days</button>
          </section>
        </div>
      )}

      {/* History */}
      <section className="mt-6 bg-white rounded-xl border border-gray-100 shadow-sm p-6 print:hidden">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">{year} claims</h2>
        {claims.length === 0 ? (
          <p className="text-sm text-gray-500">No saved claims for {year} yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-500 border-b">
                <th className="py-2 font-medium">Month</th>
                <th className="py-2 font-medium">Status</th>
                <th className="py-2 font-medium text-right">Meals</th>
                <th className="py-2 font-medium text-right">Reimbursement</th>
              </tr>
            </thead>
            <tbody>
              {claims.map(c => (
                <tr key={c.id} className="border-b last:border-0 cursor-pointer hover:bg-gray-50"
                  onClick={() => setPeriod({ year: c.claim_year, month: c.claim_month })}>
                  <td className="py-2">{MONTHS[c.claim_month - 1]}</td>
                  <td className="py-2">
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_BADGE[c.status]}`}>{c.status}</span>
                  </td>
                  <td className="py-2 text-right tabular-nums">{c.breakfast_count + c.lunch_count + c.supper_count + c.snack_count}</td>
                  <td className="py-2 text-right tabular-nums">{money(c.total_reimbursement)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </AdminLayout>
  );
};
