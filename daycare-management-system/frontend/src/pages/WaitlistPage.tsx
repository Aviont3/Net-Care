import React, { useCallback, useEffect, useState } from 'react';
import { useEscape } from '@/hooks/useEscape';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { useAuth } from '@/context/AuthContext';
import {
  errorDetail,
  waitlistService,
  type Offer,
  type WaitlistEntry,
  type WaitlistGroup,
} from '@/services/enrollmentCrmService';

// Ranked waitlist and spot offers (#43, PR 3). Families are ranked inside each
// age group by priority (sibling, staff child, standard), then by the date
// they joined. Admins offer open spots; staff record answers taken by phone.

const TIER_LABEL: Record<string, string> = { sibling: 'Sibling', staff: 'Staff child', standard: 'Standard' };
const STATUS_STYLE: Record<string, string> = {
  open: 'bg-blue-50 text-blue-700', accepted: 'bg-green-50 text-green-700',
};

const utc = (iso?: string | null) => (iso ? new Date(iso.endsWith('Z') ? iso : iso + 'Z') : null);
const day = (d?: string | null) => (d ? new Date(d + 'T00:00').toLocaleDateString() : '');
const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

function ageText(birth?: string | null, due?: string | null): string {
  if (!birth) return due ? `due ${day(due)}` : '';
  const b = new Date(birth + 'T00:00');
  const now = new Date();
  let m = (now.getFullYear() - b.getFullYear()) * 12 + (now.getMonth() - b.getMonth());
  if (now.getDate() < b.getDate()) m -= 1;
  return m < 24 ? `${m} mo` : `${Math.floor(m / 12)} yr`;
}

function timeLeft(expires: string): string {
  const ms = utc(expires)!.getTime() - Date.now();
  if (ms <= 0) return 'expired';
  const hours = Math.floor(ms / 3_600_000);
  return hours < 48 ? `${hours}h left` : `${Math.floor(hours / 24)} days left`;
}

const OfferModal: React.FC<{
  group: WaitlistGroup; entry: WaitlistEntry; onClose: () => void; onSaved: () => void;
}> = ({ group, entry, onClose, onSaved }) => {
  const soonest = new Date(); soonest.setDate(soonest.getDate() + 7);
  const preferred = entry.desired_start_date && entry.desired_start_date > isoDay(new Date()) ? entry.desired_start_date : isoDay(soonest);
  const [startDate, setStartDate] = useState(preferred);
  const [days, setDays] = useState(3);
  const [note, setNote] = useState('');
  const [skipReason, setSkipReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const outOfOrder = entry.position > 1;
  const field = 'w-full border border-gray-300 rounded-lg px-3 py-2';

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      await waitlistService.makeOffer({
        lead_id: entry.lead_id, lead_child_id: entry.lead_child_id, start_date: startDate, respond_days: days,
        note: note || undefined, skip_reason: outOfOrder ? skipReason : undefined,
      });
      onSaved();
    } catch (err) { setError(errorDetail(err, 'Could not make the offer.')); }
    setSaving(false);
  };

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Offer a spot">
      <form onSubmit={save} className="modal-panel max-w-md p-6 space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Offer a {group.age_group_name} spot to {entry.child_first_name}</h2>
          <p className="text-sm text-gray-600">{entry.parent_name} gets an email with a link to accept or decline.</p>
        </div>
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        <label className="block text-sm">
          <span className="font-medium text-gray-700">Start date</span>
          <input type="date" required min={isoDay(new Date())} value={startDate} onChange={e => setStartDate(e.target.value)} className={field} />
        </label>
        <label className="block text-sm">
          <span className="font-medium text-gray-700">Days to answer</span>
          <input type="number" min={1} max={14} required value={days} onChange={e => setDays(Number(e.target.value))} className={field} />
          <span className="text-xs text-gray-500">The offer closes at 11:59 PM on the last day. Unanswered offers go back to the waitlist.</span>
        </label>
        {outOfOrder && (
          <label className="block text-sm">
            <span className="font-medium text-amber-800">{entry.position - 1} {entry.position === 2 ? 'family is' : 'families are'} ahead in line. Why offer to this family first?</span>
            <input required value={skipReason} onChange={e => setSkipReason(e.target.value)} maxLength={255} className={field} placeholder="e.g. Needs part-time, only full-time is open" />
            <span className="text-xs text-gray-500">Saved on the family's timeline.</span>
          </label>
        )}
        <label className="block text-sm">
          <span className="font-medium text-gray-700">Note for staff (optional)</span>
          <textarea value={note} onChange={e => setNote(e.target.value)} rows={2} className={field} />
        </label>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-gray-300">Cancel</button>
          <button disabled={saving} className="px-4 py-2 rounded-lg bg-blue-600 text-white font-medium disabled:opacity-50">{saving ? 'Sending…' : 'Send offer'}</button>
        </div>
      </form>
    </div>
  );
};

export const WaitlistPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const [groups, setGroups] = useState<WaitlistGroup[]>([]);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [offering, setOffering] = useState<{ group: WaitlistGroup; entry: WaitlistEntry } | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    try {
      const [g, o] = await Promise.all([waitlistService.list(), waitlistService.offers()]);
      setGroups(g);
      setOffers(o);
    } catch (err) { setError(errorDetail(err, 'Could not load the waitlist.')); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const act = async (fn: () => Promise<unknown>, done: string) => {
    setError('');
    try { await fn(); setNotice(done); await load(); } catch (err) { setError(errorDetail(err, 'That did not work.')); }
  };

  const [declining, setDeclining] = useState<Offer | null>(null);
  useEscape(!!declining, () => setDeclining(null));
  const decline = (o: Offer, stay: boolean) => {
    setDeclining(null);
    act(() => waitlistService.respond(o.id, 'decline', stay), `${o.child_first_name}'s offer was declined.`);
  };

  const withdraw = (o: Offer) => {
    const reason = window.prompt(`Why are you taking back the offer to ${o.child_first_name}? The family keeps its place in line.`);
    if (reason) act(() => waitlistService.withdraw(o.id, reason), `Offer to ${o.child_first_name} withdrawn.`);
  };

  const runDaily = () => act(async () => {
    const r = await waitlistService.runDaily();
    setNotice(`Daily job ran: ${r.offers_expired} offers expired, ${r.expiring_reminders} offer reminders, ${r.waitlist_checkins} check-ins, ${r.tour_reminders} tour reminders.`);
  }, '');

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Waitlist</h1>
            <p className="text-sm text-gray-600">Families in line for each age group, ranked by priority, then by the date they joined.</p>
          </div>
          {isAdmin && (
            <button onClick={runDaily} className="px-4 py-2 rounded-lg border border-gray-300 text-sm hover:bg-gray-50"
                    title="Expires old offers and sends reminders and monthly check-ins. It also runs on its own each day once turned on.">
              Run daily job now
            </button>
          )}
        </div>
        {error && <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 px-4 py-2 text-sm" role="alert">{error}</div>}
        {notice && <div className="rounded-lg bg-green-50 border border-green-200 text-green-800 px-4 py-2 text-sm" role="status">{notice}</div>}

        <section aria-label="Offers">
          <h2 className="text-lg font-semibold text-gray-900 mb-2">Offers waiting on families</h2>
          {offers.length === 0 ? (
            <p className="text-sm text-gray-500">No open or accepted offers.</p>
          ) : (
            <div className="overflow-x-auto bg-white rounded-xl border border-gray-200">
              <table className="min-w-full text-sm">
                <thead className="bg-gray-50 text-left text-gray-600">
                  <tr><th className="px-3 py-2">Child</th><th className="px-3 py-2">Group</th><th className="px-3 py-2">Start</th><th className="px-3 py-2">Status</th><th className="px-3 py-2" /></tr>
                </thead>
                <tbody>
                  {offers.map(o => (
                    <tr key={o.id} className="border-t border-gray-100">
                      <td className="px-3 py-2"><span className="font-medium">{o.child_first_name}</span><span className="text-gray-500"> · {o.parent_name}</span></td>
                      <td className="px-3 py-2">{o.age_group_name}</td>
                      <td className="px-3 py-2">{day(o.start_date)}</td>
                      <td className="px-3 py-2">
                        <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_STYLE[o.status] ?? 'bg-gray-100 text-gray-700'}`}>
                          {o.status === 'open' ? `Waiting · ${timeLeft(o.expires_at)}` : 'Accepted · ready to enroll'}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right whitespace-nowrap space-x-2">
                        {o.status === 'open' && (
                          <>
                            <button onClick={() => act(() => waitlistService.respond(o.id, 'accept'), `${o.child_first_name}'s family accepted.`)} className="text-green-700 hover:underline">Accepted</button>
                            <button onClick={() => setDeclining(o)} className="text-gray-700 hover:underline">Declined</button>
                          </>
                        )}
                        {o.status === 'accepted' && (
                          <a href={`/enroll?offer=${o.id}&lead=${o.lead_id}`} className="px-3 py-1 rounded-lg bg-green-600 text-white font-medium">Enroll</a>
                        )}
                        {isAdmin && <button onClick={() => withdraw(o)} className="text-red-600 hover:underline">Withdraw</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {groups.length === 0 && <p className="text-sm text-gray-500">Add age groups in Enrollment Settings to start a waitlist.</p>}
        {groups.map(g => (
          <section key={g.age_group_id ?? 'none'} aria-label={g.age_group_name} className="bg-white rounded-xl border border-gray-200">
            <header className="flex flex-wrap justify-between items-center gap-2 px-4 py-3 border-b border-gray-100">
              <h2 className="font-semibold text-gray-900">{g.age_group_name} <span className="text-gray-500 font-normal">· {g.entries.length} waiting</span></h2>
              {g.licensed_capacity != null && (
                <p className="text-sm text-gray-600">
                  {g.enrolled_count} enrolled · {g.held_spots} held by offers ·{' '}
                  <span className={g.open_spots ? 'text-green-700 font-medium' : ''}>{g.open_spots} open</span> of {g.licensed_capacity}
                </p>
              )}
            </header>
            {g.entries.length === 0 ? (
              <p className="px-4 py-3 text-sm text-gray-500">Nobody waiting.</p>
            ) : (
              <ol className="divide-y divide-gray-100">
                {g.entries.map(e => (
                  <li key={e.lead_child_id} className="px-4 py-3 flex flex-wrap items-center gap-3 text-sm">
                    <span className="w-8 text-center font-semibold text-gray-500">#{e.position}</span>
                    <div className="flex-1 min-w-[200px]">
                      <p className="font-medium text-gray-900">
                        {e.child_first_name} {e.child_last_name ?? ''} <span className="text-gray-500 font-normal">({ageText(e.birth_date, e.due_date)})</span>
                        {e.priority_tier !== 'standard' && <span className="ml-2 text-xs px-2 py-0.5 rounded-full bg-amber-50 text-amber-800">{TIER_LABEL[e.priority_tier]}</span>}
                      </p>
                      <p className="text-gray-600">
                        {e.parent_name}
                        {e.desired_start_date && ` · wants ${day(e.desired_start_date)}`}
                        {e.days_needed.length > 0 && ` · ${e.days_needed.join(', ')}`}
                      </p>
                      <p className="text-xs text-gray-500">
                        Joined {utc(e.waitlist_added_at)?.toLocaleDateString() ?? '?'}
                        {e.interest_confirmed_at && ` · confirmed interest ${utc(e.interest_confirmed_at)!.toLocaleDateString()}`}
                        {!e.interest_confirmed_at && e.last_checkin_sent_at && ` · check-in sent ${utc(e.last_checkin_sent_at)!.toLocaleDateString()}, no answer`}
                      </p>
                    </div>
                    {isAdmin && g.age_group_id && (
                      <button onClick={() => setOffering({ group: g, entry: e })}
                              className={`px-3 py-1.5 rounded-lg font-medium ${g.open_spots ? 'bg-blue-600 text-white' : 'border border-gray-300 text-gray-700'}`}>
                        Offer spot
                      </button>
                    )}
                  </li>
                ))}
              </ol>
            )}
          </section>
        ))}
      </div>
      {offering && (
        <OfferModal group={offering.group} entry={offering.entry} onClose={() => setOffering(null)}
                    onSaved={() => { setNotice(`Offer sent to ${offering.entry.parent_name}.`); setOffering(null); load(); }} />
      )}
      {declining && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Offer declined">
          <div className="modal-panel max-w-md p-6">
            <h2 className="text-lg font-semibold text-gray-900">{declining.child_first_name}'s family declined</h2>
            <p className="mt-2 text-sm text-gray-600">Should they stay on the waitlist? They would go to the back of the line.</p>
            <div className="mt-6 flex flex-col gap-2">
              <button type="button" onClick={() => decline(declining, true)} className="rounded-lg bg-primary-600 px-4 py-2.5 font-medium text-white hover:bg-primary-700">Keep on the waitlist</button>
              <button type="button" onClick={() => decline(declining, false)} className="rounded-lg border border-red-300 px-4 py-2.5 font-medium text-red-700 hover:bg-red-50">Remove from the waitlist</button>
              <button type="button" onClick={() => setDeclining(null)} className="rounded-lg px-4 py-2.5 font-medium text-gray-700 hover:bg-gray-50">Go back</button>
            </div>
          </div>
        </div>
      )}
    </AdminLayout>
  );
};
