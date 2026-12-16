import React, { useState } from 'react';
import { ABSENCE_REASONS, type AbsenceInput } from '@/services/familyCommsService';

interface Props {
  children: { id: string; name: string }[];
  initialDate: string;
  minDate?: string;
  title: string;
  submitLabel: string;
  onSubmit: (data: AbsenceInput) => Promise<void>;
  onClose: () => void;
}

const field = 'block w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-primary-500 focus:border-primary-500';

/** "My child won't be coming": used by parents, and by staff on a family's behalf. */
export const AbsenceForm: React.FC<Props> = ({ children, initialDate, minDate, title, submitLabel, onSubmit, onClose }) => {
  const [childId, setChildId] = useState(children[0]?.id ?? '');
  const [start, setStart] = useState(initialDate);
  const [end, setEnd] = useState(initialDate);
  const [reason, setReason] = useState('sick');
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!childId) { setError('Pick a child.'); return; }
    setSaving(true);
    setError('');
    try {
      await onSubmit({ child_id: childId, start_date: start, end_date: end < start ? start : end, reason, note: note.trim() || undefined });
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not save. Check the dates and try again.');
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-0 sm:p-4" role="dialog" aria-label={title}>
      <form onSubmit={submit} className="bg-white w-full sm:max-w-md rounded-t-2xl sm:rounded-xl shadow-xl">
        <div className="px-5 py-4 border-b flex items-center justify-between">
          <h3 className="text-lg font-semibold text-gray-900">{title}</h3>
          <button type="button" onClick={onClose} className="text-gray-400 hover:text-gray-600" aria-label="Close">✕</button>
        </div>
        <div className="p-5 space-y-4">
          {error && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
          {children.length > 1 ? (
            <div>
              <label htmlFor="abs-child" className="block text-sm font-medium text-gray-700 mb-1">Child</label>
              <select id="abs-child" className={field} value={childId} onChange={e => setChildId(e.target.value)}>
                {children.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
          ) : (
            <p className="text-sm text-gray-700">For <span className="font-medium">{children[0]?.name}</span></p>
          )}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="abs-start" className="block text-sm font-medium text-gray-700 mb-1">First day out</label>
              <input id="abs-start" type="date" min={minDate} className={field} value={start} onChange={e => { setStart(e.target.value); if (end < e.target.value) setEnd(e.target.value); }} />
            </div>
            <div>
              <label htmlFor="abs-end" className="block text-sm font-medium text-gray-700 mb-1">Last day out</label>
              <input id="abs-end" type="date" min={start} className={field} value={end} onChange={e => setEnd(e.target.value)} />
            </div>
          </div>
          <div>
            <label htmlFor="abs-reason" className="block text-sm font-medium text-gray-700 mb-1">Reason</label>
            <select id="abs-reason" className={field} value={reason} onChange={e => setReason(e.target.value)}>
              {Object.entries(ABSENCE_REASONS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="abs-note" className="block text-sm font-medium text-gray-700 mb-1">Note (optional)</label>
            <textarea id="abs-note" rows={2} className={field} value={note} onChange={e => setNote(e.target.value)} placeholder="Anything the staff should know" />
          </div>
        </div>
        <div className="px-5 py-4 border-t flex justify-end gap-2">
          <button type="button" onClick={onClose} className="px-4 py-2 text-sm rounded-md border border-gray-300 text-gray-700 hover:bg-gray-50">Cancel</button>
          <button type="submit" disabled={saving} className="px-4 py-2 text-sm rounded-md bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-50">
            {saving ? 'Saving…' : submitLabel}
          </button>
        </div>
      </form>
    </div>
  );
};
