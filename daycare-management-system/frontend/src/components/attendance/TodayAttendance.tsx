import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useEscape } from '@/hooks/useEscape';
import { attendanceService } from '@/services/attendanceService';
import { childrenService } from '@/services/childrenService';
import { ABSENCE_REASONS, absenceService } from '@/services/familyCommsService';
import type { Attendance, Child } from '@/types';
import { fmtTime, localTime } from '@/utils/dates';
import { errorText } from '@/utils/errors';

type Status = 'expected' | 'here' | 'left' | 'out';
type Filter = 'all' | Status;

interface Row {
  child: Child;
  record?: Attendance;
  absence?: string;
  status: Status;
}

const FILTERS: { key: Filter; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'expected', label: 'Not here yet' },
  { key: 'here', label: 'Here' },
  { key: 'left', label: 'Left' },
  { key: 'out', label: 'Reported out' },
];

/** Today's roster: one tap checks a child in, two check them out. */
export const TodayAttendance: React.FC = () => {
  const { user } = useAuth();
  const [children, setChildren] = useState<Child[]>([]);
  const [records, setRecords] = useState<Attendance[]>([]);
  const [absences, setAbsences] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  const [query, setQuery] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [leaving, setLeaving] = useState<Row | null>(null);
  const [pickupName, setPickupName] = useState('');

  const closeCheckout = () => { setLeaving(null); setPickupName(''); setError(''); };
  useEscape(!!leaving, closeCheckout);

  const load = useCallback(async () => {
    try {
      const [kids, today, out] = await Promise.all([
        childrenService.getAllActive(),
        attendanceService.getTodayAttendance(),
        absenceService.today(),
      ]);
      setChildren(kids);
      setRecords(today);
      setAbsences(Object.fromEntries(out.map(a => [a.child_id, a.reason])));
      setLoadError('');
    } catch (err) {
      setLoadError(errorText(err, "Could not load today's attendance."));
    } finally {
      setLoading(false);
    }
  }, []);

  // The kiosk and other tablets change attendance too, so catch up on return.
  useEffect(() => {
    load();
    const onFocus = () => { if (document.visibilityState === 'visible') load(); };
    document.addEventListener('visibilitychange', onFocus);
    return () => document.removeEventListener('visibilitychange', onFocus);
  }, [load]);

  const rows = useMemo<Row[]>(() => {
    const byChild = new Map(records.map(r => [r.child_id, r]));
    return children.map(child => {
      const record = byChild.get(child.id);
      const absence = absences[child.id];
      const status: Status = record ? (record.check_out_time ? 'left' : 'here') : absence ? 'out' : 'expected';
      return { child, record, absence, status };
    });
  }, [children, records, absences]);

  const count = (f: Filter) => (f === 'all' ? rows.length : rows.filter(r => r.status === f).length);
  const q = query.trim().toLowerCase();
  const visible = rows.filter(r =>
    (filter === 'all' || r.status === filter) &&
    `${r.child.first_name} ${r.child.last_name}`.toLowerCase().includes(q));

  const checkIn = async ({ child }: Row) => {
    setBusyId(child.id);
    setError('');
    try {
      const record = await attendanceService.checkIn({
        child_id: child.id,
        check_in_time: localTime(),
        check_in_by_name: `${user?.first_name} ${user?.last_name} (staff)`,
      });
      setRecords(rs => [...rs, record]);
      setNotice(`${child.first_name} checked in at ${fmtTime(record.check_in_time)}.`);
    } catch (err) {
      setNotice('');
      setError(errorText(err, `Could not check in ${child.first_name}. Try again.`));
      load();
    } finally {
      setBusyId(null);
    }
  };

  const checkOut = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!leaving?.record) return;
    const { child, record } = leaving;
    setBusyId(child.id);
    setError('');
    try {
      const updated = await attendanceService.checkOut(record.id, {
        check_out_time: localTime(),
        check_out_by_name: pickupName.trim(),
      });
      setRecords(rs => rs.map(r => (r.id === updated.id ? updated : r)));
      setNotice(`${child.first_name} checked out at ${fmtTime(updated.check_out_time)}.`);
      closeCheckout();
    } catch (err) {
      setError(errorText(err, `Could not check out ${child.first_name}. Try again.`));
    } finally {
      setBusyId(null);
    }
  };

  const detail = (r: Row) => {
    if (r.status === 'here') return `Here since ${fmtTime(r.record!.check_in_time)}`;
    if (r.status === 'left') return `Left at ${fmtTime(r.record!.check_out_time)}`;
    if (r.status === 'out') return `Reported out: ${ABSENCE_REASONS[r.absence!] ?? r.absence}`;
    return 'Not here yet';
  };

  if (loading) {
    return <p className="py-12 text-center text-gray-500">Loading today's attendance…</p>;
  }
  if (loadError) {
    return (
      <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-6 text-center text-red-700">
        <p>{loadError}</p>
        <button type="button" onClick={load} className="mt-3 rounded-lg bg-white border border-red-300 px-4 py-2 text-sm font-medium">Try again</button>
      </div>
    );
  }

  return (
    <div>
      <input type="search" value={query} onChange={e => setQuery(e.target.value)} aria-label="Search children"
        placeholder="Search children" className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5" />
      <div className="my-4 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        {FILTERS.map(f => (
          <button key={f.key} type="button" onClick={() => setFilter(f.key)} aria-pressed={filter === f.key}
            className={`rounded-full border px-3.5 py-2 text-sm font-medium ${filter === f.key
              ? 'border-primary-600 bg-primary-600 text-white' : 'border-gray-300 bg-white text-gray-700 hover:bg-gray-50'}`}>
            {f.label} {count(f.key)}
          </button>
        ))}
      </div>

      {notice && <p role="status" className="mb-3 rounded-lg border border-green-200 bg-green-50 px-4 py-2.5 text-sm text-green-800">{notice}</p>}
      {error && !leaving && <p role="alert" className="mb-3 rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">{error}</p>}

      {visible.length === 0 ? (
        <p className="rounded-lg border border-gray-200 bg-white py-10 text-center text-gray-500">
          {children.length === 0 ? 'No active children yet.' : 'No children match.'}
        </p>
      ) : (
        <ul aria-label="Children today" className="grid gap-2 lg:grid-cols-2">
          {visible.map(r => (
            <li key={r.child.id} className="flex items-center gap-3 rounded-lg border border-gray-200 bg-white p-3">
              <span aria-hidden className={`h-3 w-3 shrink-0 rounded-full ${{ here: 'bg-green-500', left: 'bg-gray-400', out: 'bg-amber-400', expected: 'border-2 border-gray-300' }[r.status]}`} />
              <div className="min-w-0 flex-1">
                <p className="break-words font-medium text-gray-900">{r.child.first_name} {r.child.last_name}</p>
                <p className="text-sm text-gray-500">{detail(r)}</p>
                {r.child.allergies && <p className="text-sm font-medium text-red-700">Allergies: {r.child.allergies}</p>}
              </div>
              {r.status === 'here' ? (
                <button type="button" onClick={() => { setNotice(''); setError(''); setLeaving(r); }} disabled={busyId !== null}
                  aria-label={`Check out ${r.child.first_name} ${r.child.last_name}`}
                  className="min-h-[44px] shrink-0 rounded-lg border border-gray-300 px-4 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:opacity-50">
                  Check out
                </button>
              ) : r.status !== 'left' && (
                <button type="button" onClick={() => checkIn(r)} disabled={busyId !== null}
                  aria-label={`Check in ${r.child.first_name} ${r.child.last_name}`}
                  className="min-h-[44px] shrink-0 rounded-lg bg-green-700 px-4 text-sm font-semibold text-white hover:bg-green-800 disabled:opacity-50">
                  {busyId === r.child.id ? 'Saving…' : 'Check in'}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {leaving && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={`Check out ${leaving.child.first_name}`}>
          <form onSubmit={checkOut} className="modal-panel max-w-sm p-6">
            <h2 className="text-lg font-semibold text-gray-900">Check out {leaving.child.first_name} {leaving.child.last_name}</h2>
            <label className="mt-4 block text-sm font-medium text-gray-700">
              Who is picking up?
              <input required autoFocus value={pickupName} onChange={e => setPickupName(e.target.value)} placeholder="Full name"
                className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2.5 font-normal" />
            </label>
            <p className="mt-2 text-sm text-gray-500">Enter a parent or guardian who may pick up. Anyone else needs a parent's signature at the kiosk.</p>
            {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
            <div className="mt-5 flex gap-3">
              <button type="button" onClick={closeCheckout} className="flex-1 rounded-lg border border-gray-300 px-4 py-2.5 font-medium text-gray-700">Cancel</button>
              <button type="submit" disabled={busyId !== null || !pickupName.trim()}
                className="flex-1 rounded-lg bg-primary-600 px-4 py-2.5 font-medium text-white hover:bg-primary-700 disabled:opacity-50">Check out</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
