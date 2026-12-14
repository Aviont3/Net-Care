import React, { useState } from 'react';
import type { ClaimReadiness, ReadinessCheck } from '@/services/cacfpService';

const ICON: Record<ReadinessCheck['status'], { mark: string; cls: string }> = {
  pass: { mark: '✓', cls: 'bg-green-100 text-green-700' },
  warn: { mark: '!', cls: 'bg-yellow-100 text-yellow-800' },
  fail: { mark: '✕', cls: 'bg-red-100 text-red-700' },
};

const describeItem = (item: Record<string, string | number>) => {
  const parts: string[] = [];
  if (item.date) parts.push(new Date(`${item.date}T00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }));
  if (item.child) parts.push(String(item.child));
  if (item.meal_type) parts.push(String(item.meal_type));
  if (item.meal_count !== undefined) parts.push(`${item.meal_count} meals / ${item.attendance_count} present`);
  if (item.expired_on) parts.push(`expires ${item.expired_on}`);
  if (item.reason) parts.push(String(item.reason));
  return parts.join(' · ');
};

const Row: React.FC<{ check: ReadinessCheck }> = ({ check }) => {
  const [open, setOpen] = useState(false);
  const icon = ICON[check.status];
  const hasItems = check.items.length > 0;
  return (
    <li className="py-3">
      <div className="flex items-start gap-3">
        <span aria-label={check.status} className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${icon.cls}`}>
          {icon.mark}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-gray-900">{check.label}</p>
          <p className="text-sm text-gray-600">{check.detail}</p>
          {hasItems && (
            <button type="button" onClick={() => setOpen(o => !o)} className="mt-1 text-xs font-medium text-primary-600 hover:underline print:hidden">
              {open ? 'Hide' : `Show ${check.count > check.items.length ? `first ${check.items.length} of ${check.count}` : check.count}`}
            </button>
          )}
          {hasItems && (
            <ul className={`mt-2 space-y-1 text-xs text-gray-700 ${open ? '' : 'hidden print:block'}`}>
              {check.items.map((item, i) => <li key={i}>{describeItem(item)}</li>)}
            </ul>
          )}
        </div>
      </div>
    </li>
  );
};

export const ClaimReadinessChecklist: React.FC<{ readiness: ClaimReadiness }> = ({ readiness }) => {
  const { ready, failing, warnings, month_in_progress } = readiness;
  const headline = month_in_progress
    ? 'Month in progress'
    : ready ? 'Ready to file' : `${failing} item${failing === 1 ? '' : 's'} to fix before filing`;
  const tone = ready ? 'text-green-700' : failing ? 'text-red-700' : 'text-yellow-800';

  return (
    <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Claim-ready checklist</h2>
          <p className={`text-sm font-medium ${tone}`}>{headline}</p>
        </div>
        {warnings > 0 && (
          <span className="rounded-full bg-yellow-100 px-2.5 py-1 text-xs font-medium text-yellow-800">
            {warnings} note{warnings === 1 ? '' : 's'}
          </span>
        )}
      </div>
      <ul className="mt-2 divide-y divide-gray-100">
        {readiness.checks.map(c => <Row key={c.key} check={c} />)}
      </ul>
    </section>
  );
};
