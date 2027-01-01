import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AdminLayout } from '@/components/layout/AdminLayout';
import api from '@/services/api';

interface SheetRow {
  record_id: string;
  date: string;
  child: string;
  arrived: string;
  dropped_off_by: string;
  departed: string;
  picked_up_by: string;
  relationship: string;
  initials: string;
  staff: string;
  id_check: string;
  left_by: string;
  notes: string;
}

export const DailySheetPage: React.FC = () => {
  const today = new Date().toISOString().slice(0, 10);
  const [day, setDay] = useState(today);
  const [rows, setRows] = useState<SheetRow[]>([]);
  const [present, setPresent] = useState(0);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/api/v1/attendance/daily-sheet', { params: { day } })
      .then(r => { setRows(r.data.rows); setPresent(r.data.present); setError(''); })
      .catch(() => setError('Could not load the daily sheet.'));
  }, [day]);

  return (
    <AdminLayout>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3 print:hidden">
        <div>
          <h1 className="ui-page-title">Daily sign-in/sign-out sheet</h1>
          <p className="text-muted">Confidential. Keep a paper emergency list as well.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="text-sm font-medium text-ink">Date
            <input type="date" value={day} onChange={e => setDay(e.target.value)} className="ui-input mt-1" />
          </label>
          <button type="button" className="ui-btn-primary" onClick={() => window.print()}>Print</button>
          <Link to="/licensing-report" className="ui-link">Licensing visit report</Link>
        </div>
      </div>
      {error && <p role="alert" className="text-danger">{error}</p>}
      <section className="ui-card p-4 print:border-0">
        <p className="font-extrabold text-ink">Netta's Bounce Around Daycare</p>
        <p className="text-sm text-ink">Date {day}. Children present: {present}. Confidential.</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line">
                {['Child', 'Arrived', 'Dropped off by', 'Departed', 'Picked up by', 'Initials', 'Staff', 'ID check', 'Left by', 'Notes'].map(h => (
                  <th key={h} className="px-2 py-2 font-bold text-ink">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.record_id} className="border-b border-line-soft">
                  <td className="px-2 py-2">{r.child}</td>
                  <td className="px-2 py-2">{r.arrived}</td>
                  <td className="px-2 py-2">{r.dropped_off_by}</td>
                  <td className="px-2 py-2">{r.departed}</td>
                  <td className="px-2 py-2">{r.picked_up_by}{r.relationship ? ` (${r.relationship})` : ''}</td>
                  <td className="px-2 py-2">{r.initials}</td>
                  <td className="px-2 py-2">{r.staff}</td>
                  <td className="px-2 py-2">{r.id_check}</td>
                  <td className="px-2 py-2">{r.left_by}</td>
                  <td className="px-2 py-2">{r.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AdminLayout>
  );
};
