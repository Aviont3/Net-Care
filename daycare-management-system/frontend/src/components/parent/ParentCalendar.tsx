import React, { useEffect, useState } from 'react';
import { parentCommsService, type ParentCalendarMonth } from '@/services/parentCommsService';
import {
  ABSENCE_REASONS, EVENT_COLORS, EVENT_TYPE_LABELS, fmtClock, fmtDateRange, type CenterEvent,
} from '@/services/familyCommsService';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const DOW = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];

function iso(y: number, m: number, d: number) {
  return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function eventWhen(e: CenterEvent): string {
  let s = fmtDateRange(e.start_date, e.end_date);
  if (e.event_type === 'early_closure' && e.end_time) s += ` · closes ${fmtClock(e.end_time)}`;
  else if (e.start_time) s += ` · ${fmtClock(e.start_time)}${e.end_time ? `–${fmtClock(e.end_time)}` : ''}`;
  return s;
}

/**
 * The family calendar: holidays, closures, field trips and events from the
 * center, plus this family's own absences and attendance days.
 */
export const ParentCalendar: React.FC<{ reloadKey?: number; onReportAbsence: (date: string) => void }> = ({ reloadKey = 0, onReportAbsence }) => {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [data, setData] = useState<ParentCalendarMonth | null>(null);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    setError('');
    let current = true; // a slow answer for the month just left must not replace this one
    parentCommsService.calendar(year, month)
      .then(d => { if (current) setData(d); })
      .catch(() => { if (current) { setData(null); setError('Could not load the calendar.'); } });
    return () => { current = false; };
  }, [year, month, reloadKey]);

  const prev = () => { setSelected(null); if (month === 1) { setMonth(12); setYear(y => y - 1); } else setMonth(m => m - 1); };
  const next = () => { setSelected(null); if (month === 12) { setMonth(1); setYear(y => y + 1); } else setMonth(m => m + 1); };

  const daysIn = new Date(year, month, 0).getDate();
  const firstDow = new Date(year, month - 1, 1).getDay();
  const todayStr = iso(now.getFullYear(), now.getMonth() + 1, now.getDate());

  const eventsOn = (d: string) => (data?.events ?? []).filter(e => e.start_date <= d && e.end_date >= d);
  const absencesOn = (d: string) => (data?.absences ?? []).filter(a => a.start_date <= d && a.end_date >= d);
  const attendedOn = (d: string) => (data?.attendance ?? []).filter(a => a.date === d);

  const cells: (string | null)[] = [...Array(firstDow).fill(null), ...Array.from({ length: daysIn }, (_, i) => iso(year, month, i + 1))];
  while (cells.length % 7) cells.push(null);

  const multipleKids = (data?.children.length ?? 0) > 1;
  const sel = selected;

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b">
          <button onClick={prev} aria-label="Previous month" className="p-2 rounded-lg hover:bg-gray-100">‹</button>
          <h2 className="font-semibold text-gray-900">{MONTHS[month - 1]} {year}</h2>
          <button onClick={next} aria-label="Next month" className="p-2 rounded-lg hover:bg-gray-100">›</button>
        </div>
        {error && <p className="p-4 text-sm text-red-600">{error}</p>}
        <div className="grid grid-cols-7 text-center text-[11px] text-gray-500 py-1 border-b">
          {DOW.map((d, i) => <div key={i}>{d}</div>)}
        </div>
        <div className="grid grid-cols-7" data-testid="parent-calendar">
          {cells.map((d, i) => {
            if (!d) return <div key={i} className="h-16 border-b border-r border-gray-50" />;
            const evs = eventsOn(d);
            const closed = evs.some(e => e.closed);
            const out = absencesOn(d).length > 0;
            const here = attendedOn(d).length > 0;
            return (
              <button
                key={d}
                onClick={() => setSelected(sel === d ? null : d)}
                data-testid={`parent-day-${d}`}
                className={`h-16 border-b border-r border-gray-50 p-1 text-left relative ${closed ? 'bg-rose-50' : ''} ${sel === d ? 'ring-2 ring-inset ring-primary-500' : ''}`}
              >
                <span className={`text-xs ${d === todayStr ? 'bg-primary-600 text-white rounded-full w-5 h-5 inline-flex items-center justify-center' : 'text-gray-700'}`}>
                  {Number(d.slice(8))}
                </span>
                <div className="mt-0.5 space-y-0.5">
                  {evs.slice(0, 1).map(e => (
                    <div key={e.id} className={`text-[9px] leading-tight px-0.5 rounded border truncate ${EVENT_COLORS[e.event_type]}`}>{e.title}</div>
                  ))}
                  {evs.length > 1 && <div className="text-[9px] text-gray-500">+{evs.length - 1}</div>}
                </div>
                <div className="absolute bottom-1 right-1 flex gap-0.5">
                  {out && <span className="w-1.5 h-1.5 rounded-full bg-amber-500" title="Reported absent" />}
                  {here && <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" title="Attended" />}
                </div>
              </button>
            );
          })}
        </div>
        <div className="flex flex-wrap gap-3 px-4 py-2 text-[11px] text-gray-500">
          <span className="flex items-center gap-1"><span className="w-2 h-2 rounded bg-rose-200" /> Closed</span>
          <span className="flex items-center gap-1"><span className="w-2 h-2 rounded bg-sky-200" /> Field trip</span>
          <span className="flex items-center gap-1"><span className="w-2 h-2 rounded bg-violet-200" /> Event</span>
          <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-500" /> Absent</span>
          <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500" /> Attended</span>
        </div>
      </div>

      {sel && (
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4" data-testid="parent-day-detail">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-gray-900">{new Date(sel + 'T12:00:00').toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}</h3>
            {sel >= todayStr && !eventsOn(sel).some(e => e.closed) && (
              <button onClick={() => onReportAbsence(sel)} className="text-xs px-2 py-1 rounded-lg border border-gray-200 hover:bg-gray-50">Report absence</button>
            )}
          </div>
          <ul className="mt-2 space-y-2 text-sm">
            {eventsOn(sel).map(e => (
              <li key={e.id} className={`rounded-lg border p-2 ${EVENT_COLORS[e.event_type]}`}>
                <p className="font-medium">{e.title}</p>
                <p className="text-xs opacity-80">{EVENT_TYPE_LABELS[e.event_type]} · {eventWhen(e)}{e.location ? ` · ${e.location}` : ''}</p>
                {e.description && <p className="text-xs mt-1 whitespace-pre-line">{e.description}</p>}
              </li>
            ))}
            {absencesOn(sel).map(a => (
              <li key={a.id} className="text-amber-800">{a.child_name?.split(' ')[0]} is out ({ABSENCE_REASONS[a.reason] ?? a.reason})</li>
            ))}
            {attendedOn(sel).map(a => (
              <li key={a.child_id} className="text-emerald-700">{multipleKids ? `${a.child_name} attended` : 'Attended'}</li>
            ))}
            {eventsOn(sel).length + absencesOn(sel).length + attendedOn(sel).length === 0 && (
              <li className="text-gray-400">Nothing on the calendar.</li>
            )}
          </ul>
        </div>
      )}

      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4">
        <h3 className="font-semibold text-gray-900 mb-2">Coming up in {MONTHS[month - 1]}</h3>
        {(data?.events ?? []).filter(e => e.end_date >= (year === now.getFullYear() && month === now.getMonth() + 1 ? todayStr : '0000')).length === 0 ? (
          <p className="text-sm text-gray-400">No holidays, closures or events.</p>
        ) : (
          <ul className="space-y-2">
            {(data?.events ?? [])
              .filter(e => e.end_date >= (year === now.getFullYear() && month === now.getMonth() + 1 ? todayStr : '0000'))
              .map(e => (
                <li key={e.id} className="flex items-start gap-2 text-sm">
                  <span className={`mt-1 w-2 h-2 rounded-full shrink-0 ${e.closed ? 'bg-rose-400' : e.event_type === 'field_trip' ? 'bg-sky-400' : e.event_type === 'early_closure' ? 'bg-orange-400' : 'bg-violet-400'}`} />
                  <div>
                    <p className="font-medium text-gray-900">{e.title}</p>
                    <p className="text-xs text-gray-500">{EVENT_TYPE_LABELS[e.event_type]} · {eventWhen(e)}</p>
                  </div>
                </li>
              ))}
          </ul>
        )}
      </div>
    </div>
  );
};
