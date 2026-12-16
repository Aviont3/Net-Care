import React, { useEffect, useState } from 'react';
import { parentCommsService } from '@/services/parentCommsService';
import { ABSENCE_REASONS, fmtDateRange, type Absence } from '@/services/familyCommsService';

/** "Reported absences" on the parent home screen, with a way to undo one. */
export const UpcomingAbsences: React.FC<{ reloadKey: number; onReport: () => void; onChanged: () => void }> = ({ reloadKey, onReport, onChanged }) => {
  const [items, setItems] = useState<Absence[]>([]);

  useEffect(() => {
    parentCommsService.absences().then(setItems).catch(() => setItems([]));
  }, [reloadKey]);

  const cancel = async (a: Absence) => {
    try {
      await parentCommsService.cancelAbsence(a.id);
      onChanged();
    } catch { /* stays in the list */ }
  };

  return (
    <section className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4 mb-4" aria-label="Absences">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-gray-900">Not coming in?</h2>
        <button onClick={onReport} className="text-sm px-3 py-1.5 rounded-lg bg-primary-600 text-white hover:bg-primary-700">Report an absence</button>
      </div>
      {items.length > 0 && (
        <ul className="mt-3 divide-y divide-gray-100">
          {items.map(a => (
            <li key={a.id} className="py-2 flex items-center justify-between gap-2 text-sm" data-testid="upcoming-absence">
              <div>
                <p className="text-gray-900">{a.child_name?.split(' ')[0]} · {fmtDateRange(a.start_date, a.end_date)}</p>
                <p className="text-xs text-gray-500">{ABSENCE_REASONS[a.reason] ?? a.reason}{a.reported_by_role !== 'parent' ? ' · recorded by the center' : ''}{a.note ? ` · ${a.note}` : ''}</p>
              </div>
              <button onClick={() => cancel(a)} className="text-xs text-gray-500 hover:text-red-600 shrink-0">Coming after all</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
