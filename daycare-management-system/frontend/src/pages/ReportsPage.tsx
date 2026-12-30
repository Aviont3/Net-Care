import React, { useEffect, useState } from 'react';
import { errorText } from '@/utils/errors';
import { Link } from 'react-router-dom';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { useAuth } from '@/context/AuthContext';
import { reportCenterService, type Report, type ReportListItem } from '@/services/reportCenterService';

const iso = (d: Date) => {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
};

type Preset = 'this_month' | 'last_month' | 'last_30' | 'custom';

const presetRange = (p: Exclude<Preset, 'custom'>): [string, string] => {
  const today = new Date();
  if (p === 'this_month') return [iso(new Date(today.getFullYear(), today.getMonth(), 1)), iso(today)];
  if (p === 'last_month') {
    return [
      iso(new Date(today.getFullYear(), today.getMonth() - 1, 1)),
      iso(new Date(today.getFullYear(), today.getMonth(), 0)),
    ];
  }
  const start = new Date(today);
  start.setDate(start.getDate() - 29);
  return [iso(start), iso(today)];
};

const PRESETS: { key: Exclude<Preset, 'custom'>; label: string }[] = [
  { key: 'this_month', label: 'This month' },
  { key: 'last_month', label: 'Last month' },
  { key: 'last_30', label: 'Last 30 days' },
];

const fmtDate = (s: string) =>
  new Date(`${s}T00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

export const ReportsPage: React.FC = () => {
  const { user } = useAuth();
  const [reports, setReports] = useState<ReportListItem[]>([]);
  const [active, setActive] = useState('attendance');
  const [preset, setPreset] = useState<Preset>('this_month');
  const [[start, end], setRange] = useState<[string, string]>(presetRange('this_month'));
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    reportCenterService.list().then(setReports).catch(() => setError('Could not load the list of reports.'));
  }, []);

  useEffect(() => {
    if (!start || !end) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    reportCenterService
      .get(active, start, end)
      .then(r => { if (!cancelled) setReport(r); })
      .catch(e => {
        if (cancelled) return;
        setReport(null);
        setError(errorText(e, 'Could not load this report.'));
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [active, start, end]);

  const pickPreset = (p: Exclude<Preset, 'custom'>) => {
    setPreset(p);
    setRange(presetRange(p));
  };

  const download = async (table: string) => {
    try {
      await reportCenterService.downloadCsv(active, table, start, end);
    } catch {
      setError('Could not download the CSV.');
    }
  };

  return (
    <AdminLayout>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="ui-page-title">Reports</h1>
          <p className="mt-1 text-muted">Attendance, enrollment, meals, health and billing for any date range.</p>
        </div>
        <button type="button" onClick={() => window.print()}
          className="px-4 py-2 rounded-lg border border-line text-ink text-sm font-medium hover:bg-canvas print:hidden">
          Print / save PDF
        </button>
      </div>

      <div className="mb-4 flex flex-wrap gap-2 print:hidden" role="tablist" aria-label="Reports">
        {reports.map(r => (
          <button key={r.key} type="button" role="tab" aria-selected={active === r.key}
            onClick={() => setActive(r.key)}
            className={`px-4 py-2 rounded-lg text-sm font-medium border ${active === r.key
              ? 'bg-action text-white border-blue-600'
              : 'bg-white text-ink border-line hover:bg-canvas'}`}>
            {r.title}
          </button>
        ))}
      </div>

      <div className="mb-6 flex flex-wrap items-end gap-3 rounded-xl border border-line bg-white p-4 print:hidden">
        {PRESETS.map(p => (
          <button key={p.key} type="button" onClick={() => pickPreset(p.key)}
            className={`px-3 py-1.5 rounded-full text-sm ${preset === p.key
              ? 'bg-blue-50 text-blue-700 font-medium' : 'text-muted hover:bg-canvas'}`}>
            {p.label}
          </button>
        ))}
        <label className="text-sm text-muted">
          From
          <input type="date" value={start} max={end}
            onChange={e => { setPreset('custom'); setRange([e.target.value, end]); }}
            className="ml-2 rounded-lg border border-line px-2 py-1 text-sm" />
        </label>
        <label className="text-sm text-muted">
          To
          <input type="date" value={end} min={start}
            onChange={e => { setPreset('custom'); setRange([start, e.target.value]); }}
            className="ml-2 rounded-lg border border-line px-2 py-1 text-sm" />
        </label>
      </div>

      {error && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
      {loading && !report && <div className="p-12 text-center text-muted">Loading report…</div>}

      {report && (
        <div className={loading ? 'opacity-60' : ''}>
          <h2 className="mb-1 text-xl font-semibold text-ink">{report.title}</h2>
          <p className="mb-4 text-sm text-muted">{fmtDate(report.start)} – {fmtDate(report.end)}</p>

          <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {report.summary.map(s => (
              <div key={s.label} className="rounded-xl border border-line bg-white p-4">
                <p className="text-xs font-medium uppercase tracking-wide text-muted">{s.label}</p>
                <p className="mt-1 text-2xl font-semibold text-ink">{s.value}</p>
              </div>
            ))}
          </div>

          <div className="space-y-6">
            {report.tables.map(t => (
              <section key={t.key} className="rounded-xl border border-line bg-white break-inside-avoid">
                <div className="flex items-center justify-between border-b border-line px-5 py-3">
                  <h3 className="font-semibold text-ink">{t.title}</h3>
                  <button type="button" onClick={() => download(t.key)}
                    className="text-sm font-medium text-blue-600 hover:text-blue-800 print:hidden">
                    Download CSV
                  </button>
                </div>
                {t.rows.length === 0 ? (
                  <p className="px-5 py-6 text-sm text-muted">Nothing recorded in this range.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="min-w-full text-sm">
                      <thead className="bg-canvas text-left text-xs uppercase tracking-wide text-muted">
                        <tr>{t.columns.map(c => <th key={c.key} className="px-5 py-2 font-medium">{c.label}</th>)}</tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {t.rows.map((row, i) => (
                          <tr key={i}>
                            {t.columns.map(c => <td key={c.key} className="px-5 py-2 text-ink">{row[c.key]}</td>)}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            ))}
          </div>
        </div>
      )}

      <div className="mt-8 print:hidden">
        <h2 className="mb-3 text-lg font-semibold text-ink">More reports</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Link to="/cacfp" className="rounded-xl border border-line bg-white p-4 hover:border-blue-200">
            <p className="font-medium text-ink">CACFP monthly claims</p>
            <p className="text-sm text-muted">Meal counts, claim readiness and the WINS CSV.</p>
          </Link>
          {user?.role === 'admin' && (
            <Link to="/licensing-report" className="rounded-xl border border-line bg-white p-4 hover:border-blue-200">
              <p className="font-medium text-ink">Licensing visit report</p>
              <p className="text-sm text-muted">What a DCFS visit checks, and what needs fixing first.</p>
            </Link>
          )}
        </div>
      </div>
    </AdminLayout>
  );
};
