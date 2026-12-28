import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ShareLinkDialog } from '@/components/account/ShareLinkDialog';
import { useAuth } from '@/context/AuthContext';
import { accountService, type AccountLink } from '@/services/accountService';
import { errorText } from '@/utils/errors';

export interface EnrolledFamily {
  guardians: { id: string; name: string; email: string | null }[];
  children: { id: string; name: string }[];
}

/** What to do right after enrolling: invite the parents to the portal. */
export const EnrolledPanel: React.FC<{ family: EnrolledFamily; doneTo: string }> = ({ family, doneTo }) => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const [shared, setShared] = useState<{ link: AccountLink; name: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const invite = async (id: string, name: string) => {
    setBusy(true);
    setError('');
    try {
      setShared({ link: await accountService.parentLink(id), name });
    } catch (err) {
      setError(errorText(err, 'Could not create the invite.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl rounded-xl border border-gray-100 bg-white p-6 shadow-sm">
      <h1 className="text-2xl font-bold text-gray-900">{family.children.map(c => c.name).join(' and ')} enrolled</h1>
      <h2 className="mt-6 font-semibold text-gray-900">Parent portal</h2>
      <p className="mt-1 text-sm text-gray-600">
        {isAdmin ? 'Invite each parent so they can follow the day, send messages and pay bills.' : 'An admin can invite these parents from the Parents page.'}
      </p>
      <ul className="mt-3 divide-y divide-gray-100">
        {family.guardians.map(g => (
          <li key={g.id} className="flex items-center justify-between gap-3 py-3">
            <span className="min-w-0">
              <span className="block font-medium text-gray-900">{g.name}</span>
              <span className="block break-all text-sm text-gray-500">{g.email ?? 'No email on file. Add one on the Parents page to invite them.'}</span>
            </span>
            {isAdmin && g.email && (
              <button type="button" disabled={busy} onClick={() => invite(g.id, g.name)} className="shrink-0 rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">Invite</button>
            )}
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      <Link to={doneTo} className="mt-6 inline-block rounded-lg bg-primary-600 px-5 py-2.5 font-medium text-white hover:bg-primary-700">Done</Link>
      {shared && <ShareLinkDialog {...shared} onClose={() => setShared(null)} />}
    </div>
  );
};
