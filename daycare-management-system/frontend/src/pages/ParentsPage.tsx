import React, { useCallback, useEffect, useState } from 'react';
import { ShareLinkDialog } from '@/components/account/ShareLinkDialog';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { ParentFormModal } from '@/components/parents/ParentFormModal';
import { useAuth } from '@/context/AuthContext';
import { useEscape } from '@/hooks/useEscape';
import { accountService, type AccountLink } from '@/services/accountService';
import { checkinCodeService } from '@/services/checkinCodeService';
import { parentsService } from '@/services/parentsService';
import type { Parent } from '@/types';
import { errorText } from '@/utils/errors';

const PAGE_SIZE = 100;
const action = 'rounded-lg border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50';

export const ParentsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const [parents, setParents] = useState<Parent[]>([]);
  const [more, setMore] = useState(false);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [search, setSearch] = useState('');
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [editing, setEditing] = useState<Parent | 'new' | null>(null);
  const [deleting, setDeleting] = useState<Parent | null>(null);
  const [busy, setBusy] = useState(false);
  const [shared, setShared] = useState<{ link: AccountLink; name: string } | null>(null);
  useEscape(!!deleting, () => setDeleting(null));

  const load = useCallback(async (nextPage: number, isCurrent: () => boolean = () => true) => {
    setLoadError('');
    try {
      const batch = await parentsService.getParents({ search: search.trim() || undefined, page: nextPage, page_size: PAGE_SIZE });
      if (!isCurrent()) return;
      setParents(old => (nextPage === 1 ? batch : [...old, ...batch]));
      setMore(batch.length === PAGE_SIZE);
      setPage(nextPage);
    } catch (err) {
      if (isCurrent()) setLoadError(errorText(err, 'Could not load parents.'));
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    let current = true;
    const timer = window.setTimeout(() => load(1, () => current), search ? 250 : 0);
    return () => { current = false; window.clearTimeout(timer); };
  }, [load, search]);

  const run = async (work: () => Promise<void>, fallback: string) => {
    setBusy(true);
    setNotice(null);
    try {
      await work();
    } catch (err) {
      setNotice({ ok: false, text: errorText(err, fallback) });
    } finally {
      setBusy(false);
    }
  };

  const sendLink = (p: Parent) =>
    run(async () => setShared({ link: await accountService.parentLink(p.id), name: p.first_name }), 'Could not create the link.');

  // Issue a new kiosk QR code (e.g. lost phone); the old one stops working.
  const resetQr = (p: Parent) => {
    if (!window.confirm(`Reset the check-in QR code for ${p.first_name} ${p.last_name}? Their old code will stop working.`)) return;
    run(async () => {
      await checkinCodeService.rotate(p.id);
      setNotice({ ok: true, text: `New QR code issued for ${p.first_name}. They will see it in the parent portal.` });
    }, 'Could not reset the QR code. Try again.');
  };

  const remove = () => {
    if (!deleting) return;
    const p = deleting;
    run(async () => {
      await parentsService.deleteParent(p.id);
      setNotice({ ok: true, text: `${p.first_name} ${p.last_name} was deleted.` });
      await load(1);
    }, 'Could not delete this parent.').finally(() => setDeleting(null));
  };

  return (
    <AdminLayout>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-gray-900 sm:text-3xl">Parents & Guardians</h1>
        <button type="button" onClick={() => setEditing('new')} className="rounded-lg bg-primary-600 px-4 py-2 font-medium text-white hover:bg-primary-700">Add parent</button>
      </div>

      <input type="search" value={search} onChange={e => setSearch(e.target.value)} aria-label="Search parents"
        placeholder="Search by name, email or phone" className="mb-4 w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5" />

      {notice && (
        <p role={notice.ok ? 'status' : 'alert'} className={`mb-4 rounded-lg border px-4 py-2.5 text-sm ${notice.ok
          ? 'border-green-200 bg-green-50 text-green-800' : 'border-red-200 bg-red-50 text-red-700'}`}>{notice.text}</p>
      )}

      {loadError ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-6 text-center text-red-700">
          <p>{loadError}</p>
          <button type="button" onClick={() => load(1)} className="mt-3 rounded-lg border border-red-300 bg-white px-4 py-2 text-sm font-medium">Try again</button>
        </div>
      ) : loading ? (
        <p className="py-12 text-center text-gray-500">Loading parents…</p>
      ) : parents.length === 0 ? (
        <p className="rounded-lg border border-gray-200 bg-white py-10 text-center text-gray-500">{search ? 'No parents match.' : 'No parents yet.'}</p>
      ) : (
        <ul aria-label="Parents" className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {parents.map(p => (
            <li key={p.id} className="flex flex-col gap-3 p-4 lg:flex-row lg:items-center">
              <div className="min-w-0 flex-1 lg:grid lg:grid-cols-2 lg:gap-6">
                <div className="min-w-0">
                  <p className="font-medium text-gray-900">{p.first_name} {p.last_name}</p>
                  {p.email && <p className="break-all text-sm text-gray-500">{p.email}</p>}
                  <p className="text-sm text-gray-500">{p.has_portal_account ? 'Has a portal account' : 'No portal account yet'}</p>
                </div>
                <div className="mt-1 text-sm lg:mt-0">
                  {[p.phone_primary, p.phone_secondary].filter(Boolean).map(n => (
                    <a key={n} href={`tel:${n}`} className="mr-4 inline-block py-1 font-medium text-primary-600 hover:underline">{n}</a>
                  ))}
                  {p.address_street && (
                    <p className="text-gray-500">{[p.address_street, p.address_city, [p.address_state, p.address_zip].filter(Boolean).join(' ')].filter(Boolean).join(', ')}</p>
                  )}
                </div>
              </div>
              <div className="flex flex-wrap gap-2" role="group" aria-label={`Actions for ${p.first_name} ${p.last_name}`}>
                {isAdmin && (p.has_portal_account || p.email) && (
                  <button type="button" disabled={busy} onClick={() => sendLink(p)} className={action}>{p.has_portal_account ? 'Password link' : 'Invite'}</button>
                )}
                {isAdmin && p.has_portal_account && <button type="button" disabled={busy} onClick={() => resetQr(p)} className={action}>Reset QR</button>}
                <button type="button" onClick={() => setEditing(p)} className={action}>Edit</button>
                {isAdmin && <button type="button" onClick={() => setDeleting(p)} className={`${action} text-red-700`}>Delete</button>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {more && !loading && !loadError && (
        <button type="button" onClick={() => load(page + 1)} className={`${action} mx-auto mt-4 block bg-white`}>Show more</button>
      )}

      {editing && (
        <ParentFormModal parent={editing === 'new' ? undefined : editing} onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(1); }} />
      )}
      {deleting && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Delete parent">
          <div className="modal-panel max-w-md p-6">
            <h2 className="text-lg font-semibold text-gray-900">Delete {deleting.first_name} {deleting.last_name}?</h2>
            <p className="mt-2 text-sm text-gray-600">Their contact details and links to children are removed. This can't be undone.</p>
            <div className="mt-6 flex justify-end gap-3">
              <button type="button" onClick={() => setDeleting(null)} className={action}>Cancel</button>
              <button type="button" onClick={remove} disabled={busy} className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50">Delete</button>
            </div>
          </div>
        </div>
      )}
      {shared && <ShareLinkDialog {...shared} onClose={() => { setShared(null); load(1); }} />}
    </AdminLayout>
  );
};
