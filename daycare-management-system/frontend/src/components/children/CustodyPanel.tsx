import React, { useCallback, useEffect, useState } from 'react';
import { errorText } from '@/utils/errors';
import { useAuth } from '@/context/AuthContext';
import { custodyService, type AccessLevel, type CustodyChange, type GuardianAccess } from '@/services/custodyService';

const LEVELS: { value: AccessLevel; label: string; help: string }[] = [
  { value: 'full', label: 'Full', help: 'Parent app and pickup' },
  { value: 'joint', label: 'Joint custody', help: 'Same as full, recorded as shared custody' },
  { value: 'restricted', label: 'Restricted', help: 'Parent app only, no pickup. Front desk is alerted.' },
  { value: 'revoked', label: 'Revoked', help: 'No parent app, no pickup. The child is hidden from them.' },
];

const BADGE: Record<AccessLevel, string> = {
  full: 'bg-green-100 text-green-700',
  joint: 'bg-blue-100 text-blue-700',
  restricted: 'bg-yellow-100 text-yellow-800',
  revoked: 'bg-red-100 text-red-700',
};

const fieldLabel: Record<string, string> = {
  access_level: 'Access', can_pickup: 'Pickup', has_custody: 'Custody',
  custody_notes: 'Notes', court_order_reference: 'Court order',
};

const fmt = (v: unknown) => (v === true ? 'yes' : v === false ? 'no' : v == null || v === '' ? '(none)' : String(v));

const Editor: React.FC<{ g: GuardianAccess; onSaved: () => void }> = ({ g, onSaved }) => {
  const [level, setLevel] = useState<AccessLevel>(g.access_level);
  const [canPickup, setCanPickup] = useState(g.can_pickup);
  const [hasCustody, setHasCustody] = useState(g.has_custody);
  const [notes, setNotes] = useState(g.custody_notes ?? '');
  const [order, setOrder] = useState(g.court_order_reference ?? '');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const save = async () => {
    if (reason.trim().length < 5) { setError('Add a reason (at least 5 characters). It is kept in the custody history.'); return; }
    if (level === 'revoked' && level !== g.access_level &&
        !window.confirm(`Revoke ${g.guardian_name}'s access? They will be signed out and will no longer see this child.`)) return;
    setBusy(true);
    setError('');
    try {
      await custodyService.update(g.child_parent_id, {
        access_level: level, can_pickup: canPickup, has_custody: hasCustody,
        custody_notes: notes || null, court_order_reference: order || null, reason: reason.trim(),
      });
      setReason('');
      onSaved();
    } catch (e: any) {
      setError(errorText(e, 'Could not save the change.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-3 space-y-3 border-t border-gray-100 pt-3 text-sm">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="text-gray-600">Access level</span>
          <select value={level} onChange={e => setLevel(e.target.value as AccessLevel)} className="mt-1 w-full rounded-lg border-gray-300 text-sm">
            {LEVELS.map(l => <option key={l.value} value={l.value}>{l.label}</option>)}
          </select>
          <span className="mt-1 block text-xs text-gray-500">{LEVELS.find(l => l.value === level)?.help}</span>
        </label>
        <div className="space-y-2 pt-6">
          <label className="flex items-center gap-2"><input type="checkbox" checked={canPickup} onChange={e => setCanPickup(e.target.checked)} /> May pick up</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={hasCustody} onChange={e => setHasCustody(e.target.checked)} /> Has legal custody</label>
        </div>
        <label className="block">
          <span className="text-gray-600">Court order reference</span>
          <input value={order} onChange={e => setOrder(e.target.value)} maxLength={255} placeholder="Case number, where the order is filed"
            className="mt-1 w-full rounded-lg border-gray-300 text-sm" />
        </label>
        <label className="block">
          <span className="text-gray-600">Director notes</span>
          <input value={notes} onChange={e => setNotes(e.target.value)} className="mt-1 w-full rounded-lg border-gray-300 text-sm" />
        </label>
      </div>
      <label className="block">
        <span className="text-gray-600">Reason for change (required)</span>
        <input value={reason} onChange={e => setReason(e.target.value)} placeholder="e.g. Court order received 12/15"
          className="mt-1 w-full rounded-lg border-gray-300 text-sm" />
      </label>
      {error && <p className="text-red-700">{error}</p>}
      <button type="button" onClick={save} disabled={busy}
        className="px-4 py-2 rounded-lg bg-primary-600 text-white font-medium hover:bg-primary-700 disabled:opacity-50">
        {busy ? 'Saving…' : 'Save change'}
      </button>
      <p className="text-xs text-gray-500">Changing access or pickup signs this guardian out of the parent app everywhere.</p>
    </div>
  );
};

/** Custody and guardian access for one child (#26). Editing and history are director-only. */
export const CustodyPanel: React.FC<{ childId: string }> = ({ childId }) => {
  const { user } = useAuth();
  const isDirector = user?.role === 'admin';
  const [guardians, setGuardians] = useState<GuardianAccess[]>([]);
  const [history, setHistory] = useState<CustodyChange[]>([]);
  const [editing, setEditing] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);

  const load = useCallback(async () => {
    try {
      setGuardians(await custodyService.forChild(childId));
      if (isDirector) setHistory(await custodyService.history(childId));
    } catch { /* panel is optional; the rest of the tab still works */ }
  }, [childId, isDirector]);

  useEffect(() => { load(); }, [load]);

  if (guardians.length === 0) return null;
  const names = Object.fromEntries(guardians.map(g => [g.child_parent_id, g.guardian_name]));

  return (
    <div className="rounded-lg border border-gray-200 p-4">
      <h5 className="font-medium text-gray-900">Custody and access</h5>
      <ul className="mt-2 divide-y divide-gray-100">
        {guardians.map(g => (
          <li key={g.child_parent_id} className="py-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm">
                <span className="font-medium text-gray-900">{g.guardian_name}</span>
                <span className="text-gray-500"> · {g.relationship_type}</span>
                <span className={`ml-2 rounded-full px-2 py-0.5 text-xs font-medium ${BADGE[g.access_level]}`}>
                  {LEVELS.find(l => l.value === g.access_level)?.label}
                </span>
                {!g.pickup_allowed && <span className="ml-2 text-xs font-medium text-red-700">No pickup</span>}
              </div>
              {isDirector && (
                <button type="button" onClick={() => setEditing(editing === g.child_parent_id ? null : g.child_parent_id)}
                  className="text-sm font-medium text-primary-600 hover:underline">
                  {editing === g.child_parent_id ? 'Close' : 'Change'}
                </button>
              )}
            </div>
            {isDirector && (g.court_order_reference || g.custody_notes) && (
              <p className="mt-1 text-xs text-gray-600">
                {g.court_order_reference && <>Court order: {g.court_order_reference}. </>}
                {g.custody_notes}
              </p>
            )}
            {editing === g.child_parent_id && (
              <Editor g={g} onSaved={() => { setEditing(null); load(); }} />
            )}
          </li>
        ))}
      </ul>

      {isDirector && history.length > 0 && (
        <div className="mt-3">
          <button type="button" onClick={() => setShowHistory(s => !s)} className="text-sm font-medium text-primary-600 hover:underline">
            {showHistory ? 'Hide' : 'Show'} custody history ({history.length})
          </button>
          {showHistory && (
            <ul className="mt-2 space-y-2 text-xs text-gray-700">
              {history.map(h => (
                <li key={h.id} className="rounded bg-gray-50 p-2">
                  <p className="font-medium">
                    {new Date(h.changed_at + 'Z').toLocaleString()} · {h.changed_by} · {names[h.child_parent_id] ?? 'Guardian'}
                  </p>
                  <p>
                    {Object.keys(h.after).map(k => `${fieldLabel[k] ?? k}: ${fmt(h.before[k])} → ${fmt(h.after[k])}`).join('; ')}
                  </p>
                  <p className="text-gray-500">Reason: {h.reason}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
};
