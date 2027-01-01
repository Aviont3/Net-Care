import React, { useEffect, useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { licensingService, type LicensingCheck, type LicensingReport } from '@/services/licensingService';

const BADGE: Record<LicensingCheck['status'], { mark: string; cls: string; word: string }> = {
  pass: { mark: '✓', cls: 'bg-green-100 text-green-700', word: 'In order' },
  warn: { mark: '!', cls: 'bg-yellow-100 text-yellow-800', word: 'Check' },
  fail: { mark: '✕', cls: 'bg-red-100 text-red-700', word: 'Fix before visit' },
};

const fmtDate = (iso: string) =>
  new Date(`${iso}T00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

const describe = (item: Record<string, string>) => {
  const parts: string[] = [];
  for (const k of ['date', 'child', 'staff', 'credential', 'record', 'medication', 'type', 'severity']) {
    if (item[k]) parts.push(k === 'date' ? fmtDate(item[k]) : item[k]);
  }
  if (item.expired_on) parts.push(`expired ${fmtDate(item.expired_on)}`);
  if (item.expires_on) parts.push(`expires ${fmtDate(item.expires_on)}`);
  if (item.ended_on) parts.push(`ended ${fmtDate(item.ended_on)}`);
  if (item.due) parts.push(`due ${fmtDate(item.due)}`);
  if (item.reason) parts.push(item.reason);
  return parts.join(' · ');
};

export const LicensingReportPage: React.FC = () => {
  const [report, setReport] = useState<LicensingReport | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    licensingService.visitReport().then(setReport).catch(() => setError('Could not load the licensing report.'));
  }, []);

  return (
    <AdminLayout>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="ui-page-title">Licensing visit report</h1>
          <a href="/attendance/sheet" className="ui-link mt-2">Daily sign-in/sign-out sheet</a>
          <p className="mt-1 text-muted">
            Children, staff, sign-in, incident and medication records a DCFS visit commonly reviews, checked against what is in Net Care.
          </p>
        </div>
        <button type="button" onClick={() => window.print()}
          className="px-4 py-2 rounded-lg border border-line text-ink text-sm font-medium hover:bg-canvas print:hidden">
          Print / save PDF
        </button>
      </div>

      {error && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
      {!report && !error && <div className="p-12 text-center text-muted">Checking records…</div>}

      {report && (
        <>
          <div className={`mb-6 rounded-xl border p-5 ${report.ready ? 'border-green-200 bg-green-50' : 'border-red-200 bg-red-50'}`}>
            <p className={`text-lg font-semibold ${report.ready ? 'text-green-800' : 'text-red-800'}`}>
              {report.ready ? 'Ready for your licensing visit' : `${report.failing} item${report.failing === 1 ? '' : 's'} to fix before your visit`}
            </p>
            <p className="mt-1 text-sm text-ink">
              As of {fmtDate(report.generated_on)}
              {report.warnings > 0 && ` · ${report.warnings} item${report.warnings === 1 ? '' : 's'} worth checking`}.
              This report reflects what is recorded in Net Care. It is not a legal determination of compliance.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {report.sections.map(section => (
              <section key={section.key} className="bg-white rounded-xl border border-line p-6 break-inside-avoid">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-ink">{section.title}</h2>
                    <p className="text-sm text-muted">{section.summary}</p>
                  </div>
                  <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${BADGE[section.status].cls}`}>
                    {BADGE[section.status].word}
                  </span>
                </div>
                <ul className="mt-3 divide-y divide-gray-100">
                  {section.checks.map(c => (
                    <li key={c.key} className="py-3">
                      <div className="flex items-start gap-3">
                        <span aria-label={c.status}
                          className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${BADGE[c.status].cls}`}>
                          {BADGE[c.status].mark}
                        </span>
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-medium text-ink">{c.label}</p>
                          <p className="text-sm text-muted">{c.detail}</p>
                          {c.items.length > 0 && (
                            <ul className="mt-2 space-y-1 text-xs text-ink">
                              {c.items.map((item, i) => <li key={i}>{describe(item)}</li>)}
                              {c.count > c.items.length && <li className="text-muted">…and {c.count - c.items.length} more</li>}
                            </ul>
                          )}
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </>
      )}
    </AdminLayout>
  );
};
