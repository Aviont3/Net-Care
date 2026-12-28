import React, { useState } from 'react';
import { useEscape } from '@/hooks/useEscape';
import { parentsService, type ParentCreate } from '@/services/parentsService';
import type { Parent } from '@/types';
import { errorText } from '@/utils/errors';

interface Props {
  /** Leave out to add a new parent. */
  parent?: Parent;
  onClose: () => void;
  onSaved: () => void;
}

const FIELDS: { key: keyof ParentCreate; label: string; type?: string; required?: boolean; wide?: boolean; autoComplete?: string }[] = [
  { key: 'first_name', label: 'First name', required: true },
  { key: 'last_name', label: 'Last name', required: true },
  { key: 'email', label: 'Email (they sign in with it)', type: 'email' },
  { key: 'phone_primary', label: 'Phone', type: 'tel', required: true },
  { key: 'phone_secondary', label: 'Second phone', type: 'tel' },
  { key: 'address_street', label: 'Street address', wide: true },
  { key: 'address_city', label: 'City' },
  { key: 'address_state', label: 'State (2 letters)' },
  { key: 'address_zip', label: 'ZIP code' },
];

/** Mount it to open it, so it always starts from the parent it was given. */
export const ParentFormModal: React.FC<Props> = ({ parent, onClose, onSaved }) => {
  const [form, setForm] = useState<Record<string, string>>(
    () => Object.fromEntries(FIELDS.map(f => [f.key, parent?.[f.key] ?? ''])));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const title = parent ? 'Edit parent' : 'Add parent';
  useEscape(true, onClose);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    const data = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim()])) as unknown as ParentCreate;
    try {
      if (parent) await parentsService.updateParent(parent.id, data);
      else await parentsService.createParent(data);
      onSaved();
    } catch (err) {
      setError(errorText(err, 'Could not save. Please try again.'));
      setSaving(false);
    }
  };

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={title}>
      <form onSubmit={save} className="modal-panel max-w-2xl p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">{title}</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {FIELDS.map(f => (
            <label key={f.key} className={`block text-sm font-medium text-gray-700 ${f.wide ? 'sm:col-span-2' : ''}`}>
              {f.label}{f.required && ' *'}
              <input type={f.type ?? 'text'} required={f.required} maxLength={f.key === 'address_state' ? 2 : undefined}
                value={form[f.key]} onChange={e => setForm(v => ({ ...v, [f.key]: e.target.value }))}
                className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 font-normal" />
            </label>
          ))}
        </div>
        {error && <p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}
        <div className="mt-6 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700">Cancel</button>
          <button type="submit" disabled={saving} className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700 disabled:opacity-50">
            {saving ? 'Saving…' : parent ? 'Save changes' : 'Add parent'}
          </button>
        </div>
      </form>
    </div>
  );
};
