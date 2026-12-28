import React, { useState } from 'react';
import { childrenService } from '@/services/childrenService';
import { errorText } from '@/utils/errors';

interface Props {
  kind: 'emergency' | 'pickup';
  childId: string;
  /** Order for the next emergency contact (1 is called first). */
  nextPriority: number;
  onAdded: () => void;
}

const BLANK = { name: '', relationship: '', phone: '', notes: '' };

/** Adds an emergency contact or an authorized pickup person to a child. */
export const AddContactForm: React.FC<Props> = ({ kind, childId, nextPriority, onAdded }) => {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(BLANK);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const title = kind === 'emergency' ? 'Add emergency contact' : 'Add authorized pickup';

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    const base = { child_id: childId, name: form.name.trim(), relationship_type: form.relationship.trim() };
    const notes = form.notes.trim() || undefined;
    try {
      if (kind === 'emergency') {
        await childrenService.createEmergencyContact({ ...base, phone_primary: form.phone.trim(), priority_order: nextPriority, notes });
      } else {
        await childrenService.createAuthorizedPickup({ ...base, phone: form.phone.trim(), identification_notes: notes });
      }
      setForm(BLANK);
      setOpen(false);
      onAdded();
    } catch (err) {
      setError(errorText(err, 'Could not save. Try again.'));
    } finally {
      setSaving(false);
    }
  };

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)}
        className="w-full rounded-lg border border-dashed border-gray-300 px-4 py-3 text-sm font-medium text-primary-600 hover:bg-gray-50">
        + {title}
      </button>
    );
  }

  const field = (key: keyof typeof BLANK, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <label className="block text-sm font-medium text-gray-700">
      {label}
      <input {...props} value={form[key]} onChange={e => setForm(f => ({ ...f, [key]: e.target.value }))}
        className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 font-normal" />
    </label>
  );

  return (
    <form onSubmit={save} aria-label={title} className="rounded-lg border border-gray-200 bg-gray-50 p-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {field('name', 'Full name', { required: true, autoFocus: true })}
        {field('relationship', 'Relationship', { required: true, placeholder: 'e.g. Grandmother' })}
        {field('phone', 'Phone', { required: true, type: 'tel' })}
        {field('notes', kind === 'emergency' ? 'Notes (optional)' : 'How to identify them (optional)')}
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" onClick={() => setOpen(false)} className="rounded-lg border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700">Cancel</button>
        <button type="submit" disabled={saving} className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700 disabled:opacity-50">{saving ? 'Saving…' : 'Save'}</button>
      </div>
    </form>
  );
};
