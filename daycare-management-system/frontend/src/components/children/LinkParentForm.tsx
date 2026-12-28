import React, { useEffect, useState } from 'react';
import { parentsService } from '@/services/parentsService';
import type { Parent } from '@/types';
import { errorText } from '@/utils/errors';

const RELATIONSHIPS = ['mother', 'father', 'guardian', 'grandparent', 'other'];

/** Connects a parent already on file to a child. New parents are added on the Parents page. */
export const LinkParentForm: React.FC<{ childId: string; linkedIds: string[]; onAdded: () => void }> = ({ childId, linkedIds, onAdded }) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Parent[]>([]);
  const [relationship, setRelationship] = useState(RELATIONSHIPS[0]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (query.trim().length < 2) { setResults([]); return; }
    let current = true;
    const timer = window.setTimeout(() => {
      parentsService.getParents({ search: query.trim(), page_size: 10 })
        .then(found => { if (current) setResults(found); })
        .catch(err => { if (current) setError(errorText(err, 'Could not search.')); });
    }, 250);
    return () => { current = false; window.clearTimeout(timer); };
  }, [query]);

  const link = async (parentId: string) => {
    setBusy(true);
    setError('');
    try {
      await parentsService.linkToChild({ child_id: childId, parent_id: parentId, relationship_type: relationship });
      setOpen(false);
      setQuery('');
      onAdded();
    } catch (err) {
      setError(errorText(err, 'Could not connect this parent.'));
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)}
        className="w-full rounded-lg border border-dashed border-gray-300 px-4 py-3 text-sm font-medium text-primary-600 hover:bg-gray-50">
        + Connect a parent
      </button>
    );
  }
  const field = 'mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 font-normal';
  return (
    <div role="group" aria-label="Connect a parent" className="rounded-lg border border-gray-200 bg-gray-50 p-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm font-medium text-gray-700">
          Find a parent
          <input type="search" autoFocus value={query} onChange={e => setQuery(e.target.value)} placeholder="Name, email or phone" className={field} />
        </label>
        <label className="block text-sm font-medium text-gray-700">
          Relationship
          <select value={relationship} onChange={e => setRelationship(e.target.value)} className={`${field} capitalize`}>
            {RELATIONSHIPS.map(r => <option key={r}>{r}</option>)}
          </select>
        </label>
      </div>
      <ul className="mt-3 space-y-2">
        {results.map(p => (
          <li key={p.id} className="flex items-center justify-between gap-3 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm">
            <span className="min-w-0 break-words">{p.first_name} {p.last_name}, {p.phone_primary}</span>
            {linkedIds.includes(p.id)
              ? <span className="text-gray-500">Already connected</span>
              : <button type="button" disabled={busy} onClick={() => link(p.id)} className="rounded-lg bg-primary-600 px-3 py-2 font-medium text-white disabled:opacity-50">Connect</button>}
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
      <div className="mt-3 flex items-center justify-between gap-3 text-sm text-gray-500">
        <span>They get full access to this child until an admin limits it. Not on file? Add them on the Parents page first.</span>
        <button type="button" onClick={() => setOpen(false)} className="shrink-0 rounded-lg border border-gray-300 bg-white px-4 py-2 font-medium text-gray-700">Cancel</button>
      </div>
    </div>
  );
};
