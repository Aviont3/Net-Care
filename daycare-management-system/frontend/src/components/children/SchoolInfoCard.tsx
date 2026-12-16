import React from 'react';
import type { SchoolInfo } from '@/types';
import { SCHOOL_TRANSPORT_LABELS } from '@/types';

function fmtTime(t?: string | null): string | null {
  if (!t) return null;
  const [h, m] = t.split(':').map(Number);
  const d = new Date();
  d.setHours(h, m, 0, 0);
  return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}

const SCHOOL_KEYS: (keyof SchoolInfo)[] = [
  'school_name', 'school_grade', 'school_teacher', 'school_phone', 'school_address',
  'school_start_time', 'school_dismissal_time', 'school_transport', 'school_notes',
];

export function hasSchoolInfo(s?: SchoolInfo | null): boolean {
  return !!s && SCHOOL_KEYS.some(k => !!s[k]);
}

/** Read-only school details, shared by the staff child record and the parent portal. */
export const SchoolInfoCard: React.FC<{ school?: SchoolInfo | null; emptyText?: string }> = ({ school, emptyText }) => {
  if (!hasSchoolInfo(school)) {
    return <p className="text-sm text-gray-500 italic">{emptyText ?? 'No school on file.'}</p>;
  }
  const s = school as SchoolInfo;
  const rows: [string, string | null | undefined][] = [
    ['School', s.school_name],
    ['Grade', s.school_grade],
    ['Teacher', s.school_teacher],
    ['Phone', s.school_phone],
    ['Address', s.school_address],
    ['School starts', fmtTime(s.school_start_time)],
    ['Dismissal', fmtTime(s.school_dismissal_time)],
    ['Gets there by', s.school_transport ? SCHOOL_TRANSPORT_LABELS[s.school_transport] ?? s.school_transport : null],
  ];
  return (
    <div data-testid="school-info">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        {rows.filter(([, v]) => v).map(([label, v]) => (
          <div key={label}>
            <dt className="text-xs text-gray-500">{label}</dt>
            <dd className="text-gray-900">{label === 'Phone' ? <a className="text-primary-700 hover:underline" href={`tel:${v}`}>{v}</a> : v}</dd>
          </div>
        ))}
      </dl>
      {s.school_notes && <p className="mt-2 text-sm text-gray-700 whitespace-pre-line">{s.school_notes}</p>}
    </div>
  );
};
