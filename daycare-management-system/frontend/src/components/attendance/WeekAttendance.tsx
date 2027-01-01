import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { attendanceService } from '@/services/attendanceService';
import { childrenService } from '@/services/childrenService';
import type { Attendance, Child } from '@/types';
import { fmtDay, fmtTime, localToday, toDay } from '@/utils/dates';
import { errorText } from '@/utils/errors';

const mondayOf = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate() - ((d.getDay() + 6) % 7));
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/** Monday to Friday for every child. Times show on wider screens, marks on phones. */
export const WeekAttendance: React.FC = () => {
  const [monday, setMonday] = useState(() => mondayOf(new Date()));
  const [children, setChildren] = useState<Child[]>([]);
  const [records, setRecords] = useState<Attendance[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const today = localToday();

  const days = useMemo(() => Array.from({ length: 5 }, (_, i) => toDay(addDays(monday, i))), [monday]);

  useEffect(() => {
    let current = true; // ignore a slow answer for a week already left
    setLoading(true);
    setError('');
    Promise.all([
      childrenService.getAllActive(),
      attendanceService.getAttendance({ start_date: days[0], end_date: days[4], page_size: 2000 }),
    ])
      .then(([kids, recs]) => { if (current) { setChildren(kids); setRecords(recs); } })
      .catch(err => { if (current) setError(errorText(err, 'Could not load this week.')); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [days, attempt]);

  const byCell = useMemo(() => new Map(records.map(r => [`${r.child_id} ${r.attendance_date}`, r])), [records]);
  const cell = useCallback((childId: string, day: string) => byCell.get(`${childId} ${day}`), [byCell]);

  const mark = (record: Attendance | undefined, day: string) => {
    if (!record) {
      const upcoming = day >= today;
      return <span className="text-faint" aria-label={upcoming ? 'Not recorded yet' : 'Did not attend'}>{upcoming ? '' : '–'}</span>;
    }
    const out = record.check_out_time;
    const label = out ? `In ${fmtTime(record.check_in_time)}, out ${fmtTime(out)}` : `In ${fmtTime(record.check_in_time)}, no check-out`;
    return (
      <span title={label} aria-label={label}>
        <span aria-hidden className={`mx-auto flex h-7 w-7 items-center justify-center rounded-full text-sm font-bold ${out ? 'bg-green-100 text-green-800' : 'bg-blue-600 text-white'}`}>✓</span>
        <span aria-hidden className="mt-1 hidden whitespace-nowrap text-xs text-muted md:block">
          {fmtTime(record.check_in_time)}{out ? ` – ${fmtTime(out)}` : ''}
        </span>
      </span>
    );
  };

  const arrow = 'rounded-lg border border-line bg-white px-4 py-2.5 text-ink hover:bg-canvas';

  return (
    <div>
      <div className="mb-4 flex items-center justify-between gap-2">
        <button type="button" onClick={() => setMonday(m => addDays(m, -7))} aria-label="Previous week" className={arrow}>‹</button>
        <div className="text-center">
          <h2 className="font-semibold text-ink">
            {fmtDay(days[0], { month: 'short', day: 'numeric' })} – {fmtDay(days[4])}
          </h2>
          {!days.includes(today) && (
            <button type="button" onClick={() => setMonday(mondayOf(new Date()))} className="text-sm font-medium text-action">Go to this week</button>
          )}
        </div>
        <button type="button" onClick={() => setMonday(m => addDays(m, 7))} aria-label="Next week" className={arrow}>›</button>
      </div>

      {error ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-6 text-center text-red-700">
          <p>{error}</p>
          <button type="button" onClick={() => setAttempt(n => n + 1)} className="mt-3 rounded-lg border border-red-300 bg-white px-4 py-2 text-sm font-medium">Try again</button>
        </div>
      ) : loading ? (
        <p className="py-12 text-center text-muted">Loading the week…</p>
      ) : (
        <div className="overflow-hidden rounded-lg border border-line bg-white">
          <table className="w-full table-fixed">
            <thead className="border-b border-line bg-canvas text-sm text-muted">
              <tr>
                <th scope="col" className="w-[34%] px-3 py-3 text-left font-medium">Child</th>
                {days.map(day => (
                  <th key={day} scope="col" className={`py-3 text-center font-medium ${day === today ? 'text-action' : ''}`}>
                    <span className="block text-xs">{fmtDay(day, { weekday: 'short' })}</span>
                    <span className="block text-base">{fmtDay(day, { day: 'numeric' })}</span>
                  </th>
                ))}
                <th scope="col" className="w-12 py-3 text-center font-medium">Days</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line-soft">
              {children.map(c => (
                <tr key={c.id}>
                  <th scope="row" className="break-words px-3 py-3 text-left text-sm font-medium text-ink">{c.first_name} {c.last_name}</th>
                  {days.map(day => <td key={day} className="py-3 text-center">{mark(cell(c.id, day), day)}</td>)}
                  <td className="py-3 text-center text-sm font-semibold text-ink">{days.filter(d => cell(c.id, d)).length}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {children.length === 0 && <p className="py-10 text-center text-muted">No active children yet.</p>}
        </div>
      )}
      <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
        <span><span aria-hidden className="mr-1.5 inline-block h-3 w-3 rounded-full bg-green-200" />Checked in and out</span>
        <span><span aria-hidden className="mr-1.5 inline-block h-3 w-3 rounded-full bg-blue-600" />No check-out</span>
        <span>– Did not attend</span>
      </p>
    </div>
  );
};
