import React, { useState } from 'react';
import type { SchoolInfo } from '@/types';
import { SCHOOL_TRANSPORT_LABELS } from '@/types';
import { SchoolInfoCard } from '@/components/children/SchoolInfoCard';
import { parentCommsService } from '@/services/parentCommsService';

const field = 'block w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-primary-500 focus:border-primary-500';

const TEXT_FIELDS: [keyof SchoolInfo, string, string?][] = [
  ['school_name', 'School'],
  ['school_grade', 'Grade'],
  ['school_teacher', 'Teacher'],
  ['school_phone', 'School phone', 'tel'],
  ['school_address', 'School address'],
];

/** School details for a school-age child; guardians with full access can edit them. */
export const SchoolSection: React.FC<{ childId: string; school?: SchoolInfo }> = ({ childId, school }) => {
  const [current, setCurrent] = useState<SchoolInfo>(school ?? {});
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<SchoolInfo>({});
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const start = () => {
    setForm({
      ...current,
      school_start_time: current.school_start_time?.slice(0, 5) ?? '',
      school_dismissal_time: current.school_dismissal_time?.slice(0, 5) ?? '',
    });
    setError('');
    setEditing(true);
  };

  const set = (k: keyof SchoolInfo, v: string) => setForm(f => ({ ...f, [k]: v }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    const payload: SchoolInfo = {};
    (Object.keys(form) as (keyof SchoolInfo)[]).forEach(k => { payload[k] = (form[k] as string) || null; });
    try {
      setCurrent(await parentCommsService.updateSchool(childId, payload));
      setEditing(false);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not save. Check the details and try again.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="px-4 pb-4">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-sm font-semibold text-gray-700">School</h3>
        {!editing && <button onClick={start} className="text-xs text-primary-700 hover:underline">{current.school_name ? 'Edit' : 'Add school'}</button>}
      </div>
      {editing ? (
        <form onSubmit={save} className="bg-white rounded-xl p-4 shadow-sm border border-gray-100 space-y-3">
          {error && <p className="text-sm text-red-600">{error}</p>}
          {TEXT_FIELDS.map(([k, label, type]) => (
            <div key={k}>
              <label htmlFor={`sc-${k}-${childId}`} className="block text-xs font-medium text-gray-600 mb-1">{label}</label>
              <input id={`sc-${k}-${childId}`} type={type ?? 'text'} className={field} value={(form[k] as string) ?? ''} onChange={e => set(k, e.target.value)} />
            </div>
          ))}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`sc-start-${childId}`} className="block text-xs font-medium text-gray-600 mb-1">School starts</label>
              <input id={`sc-start-${childId}`} type="time" className={field} value={form.school_start_time ?? ''} onChange={e => set('school_start_time', e.target.value)} />
            </div>
            <div>
              <label htmlFor={`sc-end-${childId}`} className="block text-xs font-medium text-gray-600 mb-1">Dismissal</label>
              <input id={`sc-end-${childId}`} type="time" className={field} value={form.school_dismissal_time ?? ''} onChange={e => set('school_dismissal_time', e.target.value)} />
            </div>
          </div>
          <div>
            <label htmlFor={`sc-tr-${childId}`} className="block text-xs font-medium text-gray-600 mb-1">Gets to and from school by</label>
            <select id={`sc-tr-${childId}`} className={field} value={form.school_transport ?? ''} onChange={e => set('school_transport', e.target.value)}>
              <option value="">Not set</option>
              {Object.entries(SCHOOL_TRANSPORT_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor={`sc-notes-${childId}`} className="block text-xs font-medium text-gray-600 mb-1">Notes</label>
            <textarea id={`sc-notes-${childId}`} rows={2} className={field} value={form.school_notes ?? ''} onChange={e => set('school_notes', e.target.value)} placeholder="Early dismissal days, bus number..." />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setEditing(false)} className="px-3 py-1.5 text-sm rounded-lg border border-gray-300 text-gray-700">Cancel</button>
            <button type="submit" disabled={saving} className="px-3 py-1.5 text-sm rounded-lg bg-primary-600 text-white disabled:opacity-50">{saving ? 'Saving…' : 'Save'}</button>
          </div>
        </form>
      ) : (
        <div className="bg-white rounded-xl p-4 shadow-sm border border-gray-100">
          <SchoolInfoCard school={current} emptyText="No school on file. Add it if your child goes to school." />
        </div>
      )}
    </div>
  );
};
