import React, { useCallback, useEffect, useState } from 'react';
import { ShareLinkDialog } from '@/components/account/ShareLinkDialog';
import { useAuth } from '@/context/AuthContext';
import { accountService, type AccountLink, type StaffAccount } from '@/services/accountService';
import { errorText } from '@/utils/errors';

const BLANK = { first_name: '', last_name: '', email: '', role: 'staff' as StaffAccount['role'] };
const field = 'mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 font-normal';

/** Who can sign in as staff: add people, send password links, turn accounts off. */
export const StaffAccountsCard: React.FC = () => {
  const { user } = useAuth();
  const [staff, setStaff] = useState<StaffAccount[] | null>(null);
  const [error, setError] = useState('');
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState(BLANK);
  const [busy, setBusy] = useState(false);
  const [shared, setShared] = useState<{ link: AccountLink; name: string } | null>(null);

  const load = useCallback(() => {
    accountService.listStaff().then(setStaff).catch(err => setError(errorText(err, 'Could not load staff accounts.')));
  }, []);
  useEffect(load, [load]);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (err) {
      setError(errorText(err, 'That did not work. Please try again.'));
    } finally {
      setBusy(false);
    }
  };

  const add = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      const link = await accountService.addStaff({ ...form, email: form.email.trim() });
      setShared({ link, name: form.first_name.trim() });
      setForm(BLANK);
      setAdding(false);
      load();
    });
  };

  const sendLink = (s: StaffAccount) =>
    run(async () => setShared({ link: await accountService.staffResetLink(s.id), name: s.first_name }));

  const toggle = (s: StaffAccount) => {
    if (s.is_active && !window.confirm(`Turn off ${s.first_name} ${s.last_name}'s account? They are signed out and can't sign in until you turn it back on.`)) return;
    run(async () => { await accountService.setStaffActive(s.id, !s.is_active); load(); });
  };

  const text = (key: 'first_name' | 'last_name' | 'email', label: string, type = 'text') => (
    <label className="block text-sm font-medium text-gray-700">
      {label}
      <input required type={type} value={form[key]} onChange={e => setForm(f => ({ ...f, [key]: e.target.value }))} className={field} />
    </label>
  );

  return (
    <section aria-label="Staff accounts" className="max-w-2xl rounded-xl border border-gray-100 bg-white p-6 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Staff accounts</h2>
          <p className="mt-1 text-sm text-gray-600">Give each person their own account. Admins also manage billing, settings and accounts.</p>
        </div>
        {!adding && (
          <button type="button" onClick={() => setAdding(true)} className="shrink-0 rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700">Add staff</button>
        )}
      </div>

      {error && <p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}

      {adding && (
        <form onSubmit={add} aria-label="Add staff" className="mt-4 rounded-lg border border-gray-200 bg-gray-50 p-4">
          <div className="grid gap-3 sm:grid-cols-2">
            {text('first_name', 'First name')}
            {text('last_name', 'Last name')}
            {text('email', 'Email', 'email')}
            <label className="block text-sm font-medium text-gray-700">
              Role
              <select value={form.role} onChange={e => setForm(f => ({ ...f, role: e.target.value as StaffAccount['role'] }))} className={field}>
                <option value="staff">Staff</option>
                <option value="admin">Admin</option>
              </select>
            </label>
          </div>
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" onClick={() => setAdding(false)} className="rounded-lg border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700">Cancel</button>
            <button type="submit" disabled={busy} className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700 disabled:opacity-50">Add and get link</button>
          </div>
        </form>
      )}

      {staff && (
        <ul className="mt-4 divide-y divide-gray-100">
          {staff.map(s => (
            <li key={s.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <p className={`font-medium ${s.is_active ? 'text-gray-900' : 'text-gray-500'}`}>
                  {s.first_name} {s.last_name}
                  <span className="ml-2 text-sm font-normal text-gray-500">{s.role === 'admin' ? 'Admin' : 'Staff'}{s.is_active ? '' : ', turned off'}</span>
                </p>
                <p className="break-all text-sm text-gray-500">{s.email}</p>
              </div>
              <div className="flex gap-2 text-sm font-medium">
                {s.is_active && (
                  <button type="button" disabled={busy} onClick={() => sendLink(s)} className="rounded-lg border border-gray-300 px-3 py-2 text-gray-700 hover:bg-gray-50 disabled:opacity-50">Password link</button>
                )}
                {s.id !== user?.id && (
                  <button type="button" disabled={busy} onClick={() => toggle(s)} className="rounded-lg border border-gray-300 px-3 py-2 text-gray-700 hover:bg-gray-50 disabled:opacity-50">{s.is_active ? 'Turn off' : 'Turn on'}</button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {shared && <ShareLinkDialog {...shared} onClose={() => setShared(null)} />}
    </section>
  );
};
