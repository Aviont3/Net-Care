import React, { useCallback, useEffect, useState } from 'react';
import { SignaturePad } from '@/components/pickup/Signature';
import { fmtDateRange } from '@/services/familyCommsService';
import type { ParentChild } from '@/services/parentService';
import { apiMessage, pickupService, type ParentPass, type SignatureInput } from '@/services/pickupService';

interface Props {
  kids: ParentChild[];
  /** The signed-in parent's full name, which a typed signature must match. */
  myName: string;
  today: string;
}

const names = (p: ParentPass) => p.children.map(c => c.first_name).join(' and ');
const field = 'mt-1 w-full rounded-lg border border-line px-3 py-2.5 font-normal';
const POLL_MS = 15_000;

/** Parent home: sign for someone else to pick up, and answer the front desk when it asks. */
export const PickupPasses: React.FC<Props> = ({ kids, myName, today }) => {
  const [passes, setPasses] = useState<ParentPass[]>([]);
  const [canSign, setCanSign] = useState<string[]>([]);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(() =>
    pickupService.mine().then(r => { setPasses(r.passes); setCanSign(r.can_sign_for); }).catch(() => undefined), []);

  // Someone may be waiting at the door, so look again while the page is open.
  useEffect(() => {
    load();
    const timer = window.setInterval(() => { if (!document.hidden) load(); }, POLL_MS);
    document.addEventListener('visibilitychange', load);
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', load); };
  }, [load]);

  const cancel = async (p: ParentPass) => {
    setError('');
    try { await pickupService.cancel(p.id); } catch (e) { setError(apiMessage(e, 'Could not cancel. Please call the center.')); }
    load();
  };

  const requests = passes.filter(p => p.status === 'requested' && p.children.every(c => canSign.includes(c.id)));
  const upcoming = passes.filter(p => p.status === 'approved');
  const signable = kids.filter(k => canSign.includes(k.id));
  if (signable.length === 0 && upcoming.length === 0) return null;

  return (
    <>
      {requests.map(p => <DeskRequest key={p.id} request={p} myName={myName} onAnswered={load} />)}

      <section className="mb-4 rounded-2xl border border-line bg-white p-4" aria-label="Pickup by someone else">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold text-ink">Someone else picking up?</h2>
            <p className="text-sm text-muted">Sign for them here before they come.</p>
          </div>
          {signable.length > 0 && (
            <button type="button" onClick={() => setAdding(true)}
              className="shrink-0 rounded-lg bg-action px-4 py-2.5 text-sm font-medium text-white hover:bg-action-hover">Sign for a pickup</button>
          )}
        </div>
        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
        {upcoming.length > 0 && (
          <ul className="mt-3 divide-y divide-line-soft">
            {upcoming.map(p => (
              <li key={p.id} className="py-3" data-testid="pickup-pass">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="break-words font-medium text-ink">{p.person_name}</p>
                    <p className="text-sm text-muted">Picking up {names(p)}, {fmtDateRange(p.start_date, p.end_date)}</p>
                    {!p.signed_by_me && <p className="text-sm text-muted">Signed by {p.signed_by}</p>}
                  </div>
                  {p.signed_by_me && <button type="button" onClick={() => cancel(p)} className="shrink-0 py-1 text-sm text-muted underline hover:text-red-700">Cancel</button>}
                </div>
                {p.pickup_code && (
                  <p className="mt-2 rounded-lg bg-canvas px-3 py-2 text-sm text-ink">
                    Give {p.person_name.split(' ')[0]} this pickup code: <strong className="whitespace-nowrap text-lg tracking-widest text-ink">{p.pickup_code}</strong>
                    <span className="block text-muted">They also need a photo ID.</span>
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {adding && (
        <PassForm kids={signable} myName={myName} today={today} onClose={() => setAdding(false)}
          onSaved={() => { setAdding(false); load(); }} />
      )}
    </>
  );
};

const DeskRequest: React.FC<{ request: ParentPass; myName: string; onAnswered: () => void }> = ({ request, myName, onAnswered }) => {
  const [signature, setSignature] = useState<SignatureInput | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const answer = async (send: () => Promise<unknown>) => {
    setBusy(true);
    setError('');
    try { await send(); onAnswered(); }
    catch (e) { setError(apiMessage(e, 'Could not send your answer. Try again, or call the center.')); }
    finally { setBusy(false); }
  };

  return (
    <section role="alert" aria-label="Pickup request" className="mb-4 rounded-2xl border-2 border-amber-400 bg-amber-50 p-4">
      <h2 className="text-lg font-semibold text-ink">{request.person_name} is here to pick up {names(request)}</h2>
      <p className="mb-3 mt-1 text-sm text-ink">The center is waiting for your answer. Sign to approve this pickup for today.</p>
      <SignaturePad name={myName} onChange={setSignature} />
      {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
      <div className="mt-4 flex gap-3">
        <button type="button" disabled={busy} onClick={() => answer(() => pickupService.decline(request.id))}
          className="flex-1 rounded-lg border border-red-300 bg-white px-4 py-3 font-medium text-red-700 disabled:opacity-50">Do not release</button>
        <button type="button" disabled={busy || !signature} onClick={() => answer(() => pickupService.sign(request.id, signature!))}
          className="flex-1 rounded-lg bg-action px-4 py-3 font-medium text-white hover:bg-action-hover disabled:opacity-50">Approve pickup</button>
      </div>
    </section>
  );
};

const PassForm: React.FC<{ kids: ParentChild[]; myName: string; today: string; onClose: () => void; onSaved: () => void }> = ({ kids, myName, today, onClose, onSaved }) => {
  const [childIds, setChildIds] = useState<string[]>(kids.length === 1 ? [kids[0].id] : []);
  const [person, setPerson] = useState('');
  const [relationship, setRelationship] = useState('');
  const [phone, setPhone] = useState('');
  const [note, setNote] = useState('');
  const [frequency, setFrequency] = useState<'regular' | 'occasional'>('occasional');
  const [start, setStart] = useState(today);
  const [end, setEnd] = useState('');
  const [signature, setSignature] = useState<SignatureInput | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!signature) return;
    setBusy(true);
    setError('');
    try {
      await pickupService.create({
        child_ids: childIds, person_name: person, person_relationship: relationship, person_phone: phone, note, pickup_frequency: frequency,
        start_date: start, end_date: end || start, signature,
      });
      onSaved();
    } catch (err) {
      setError(apiMessage(err, 'Could not save. Please try again.'));
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/60 p-4" role="dialog" aria-modal="true" aria-label="Sign for a pickup">
      <form onSubmit={save} className="mx-auto max-w-md space-y-4 rounded-2xl bg-white p-5">
        <h2 className="text-lg font-semibold text-ink">Sign for a pickup</h2>
        {kids.length > 1 && (
          <fieldset>
            <legend className="text-sm font-medium text-ink">Who are they picking up?</legend>
            {kids.map(k => (
              <label key={k.id} className="flex items-center gap-3 py-2 text-ink">
                <input type="checkbox" className="h-5 w-5" checked={childIds.includes(k.id)}
                  onChange={e => setChildIds(ids => (e.target.checked ? [...ids, k.id] : ids.filter(i => i !== k.id)))} />
                {k.first_name}
              </label>
            ))}
          </fieldset>
        )}
        <label className="block text-sm font-medium text-ink">Their full name, as on their photo ID
          <input required value={person} onChange={e => setPerson(e.target.value)} maxLength={255} autoComplete="off" className={field} />
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm font-medium text-ink">Relationship
            <input value={relationship} onChange={e => setRelationship(e.target.value)} maxLength={100} placeholder="Aunt" className={field} />
          </label>
          <label className="block text-sm font-medium text-ink">Phone
            <input type="tel" value={phone} onChange={e => setPhone(e.target.value)} maxLength={20} className={field} />
          </label>
          <label className="block text-sm font-medium text-ink">Day
            <input type="date" required min={today} value={start} onChange={e => setStart(e.target.value)} className={field} />
          </label>
          <label className="block text-sm font-medium text-ink">Last day (optional)
            <input type="date" min={start} value={end} onChange={e => setEnd(e.target.value)} className={field} />
          </label>
        </div>
        <fieldset>
          <legend className="text-sm font-medium text-ink">How often will they pick up?</legend>
          <label className="mr-4 text-sm text-ink"><input type="radio" name="frequency" checked={frequency === 'regular'} onChange={() => setFrequency('regular')} /> Regularly (at least once a week)</label>
          <label className="text-sm text-ink"><input type="radio" name="frequency" checked={frequency === 'occasional'} onChange={() => setFrequency('occasional')} /> Occasionally</label>
        </fieldset>
        <label className="block text-sm font-medium text-ink">Note for the center (optional)
          <input value={note} onChange={e => setNote(e.target.value)} maxLength={500} className={field} />
        </label>
        <SignaturePad name={myName} onChange={setSignature} />
        <p className="text-sm text-muted">By signing, I give the center permission to release my child to this person on the {end && end !== start ? 'days' : 'day'} above.</p>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex gap-3">
          <button type="button" onClick={onClose} className="flex-1 rounded-lg border border-line px-4 py-3 font-medium text-ink">Close</button>
          <button type="submit" disabled={busy || !signature || childIds.length === 0 || !person.trim()}
            className="flex-1 rounded-lg bg-action px-4 py-3 font-medium text-white hover:bg-action-hover disabled:opacity-50">{busy ? 'Saving…' : 'Sign and approve'}</button>
        </div>
      </form>
    </div>
  );
};
