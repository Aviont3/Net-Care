import React, { useState } from 'react';
import { errorText } from '@/utils/errors';

interface Props {
  submitLabel: string;
  /** Rejects with the API error to show it on the form. */
  onSubmit: (password: string) => Promise<void>;
}

export const NewPasswordForm: React.FC<Props> = ({ submitLabel, onSubmit }) => {
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 10) { setError('Use at least 10 characters.'); return; }
    setSaving(true);
    setError('');
    try {
      await onSubmit(password);
    } catch (err) {
      setError(errorText(err, 'That did not work. Please try again.'));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div>
        <div className="mb-2 flex items-center justify-between">
          <label htmlFor="new-password" className="text-sm font-medium text-gray-700">New password</label>
          <button type="button" onClick={() => setShow(s => !s)} aria-pressed={show} className="px-1 text-sm font-medium text-primary-600">
            {show ? 'Hide' : 'Show'} password
          </button>
        </div>
        <input id="new-password" type={show ? 'text' : 'password'} autoComplete="new-password" required className="input"
          aria-describedby="password-help" value={password} onChange={e => { setPassword(e.target.value); setError(''); }} />
        <p id="password-help" className="mt-2 text-sm text-gray-500">At least 10 characters. A few words together works well.</p>
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <button type="submit" disabled={saving} className="btn btn-primary w-full disabled:opacity-50">{saving ? 'Saving…' : submitLabel}</button>
    </form>
  );
};
