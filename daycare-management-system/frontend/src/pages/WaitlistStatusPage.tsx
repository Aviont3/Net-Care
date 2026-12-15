import React, { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { errorDetail, waitlistStatusService, type WaitlistStatus } from '@/services/enrollmentCrmService';

// Parent waitlist status page (#43, PR 3). No login: reached by the private
// link in the family's emails. Shows place in line and any offered spot, and
// lets the parent accept or decline, confirm they're still interested, or leave.

const day = (d: string) => new Date(d + 'T00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' });
function ordinal(n: number): string {
  const teen = n % 100 >= 11 && n % 100 <= 13;
  const suffix = teen ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] ?? 'th';
  return `${n}${suffix}`;
}

export const WaitlistStatusPage: React.FC = () => {
  const { token = '' } = useParams();
  const [status, setStatus] = useState<WaitlistStatus | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [declining, setDeclining] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [reason, setReason] = useState('');

  useEffect(() => {
    waitlistStatusService.get(token).then(setStatus).catch(err => setError(errorDetail(err, "We couldn't load your status.")));
  }, [token]);

  const run = async (fn: () => Promise<WaitlistStatus>, done: string) => {
    setBusy(true);
    setError('');
    try {
      setStatus(await fn());
      setNotice(done);
      setDeclining(false);
      setLeaving(false);
    } catch (err) { setError(errorDetail(err, 'Something went wrong. Please call us.')); }
    setBusy(false);
  };

  const btn = 'px-4 py-2 rounded-lg font-medium disabled:opacity-50';

  if (!status) {
    return (
      <main className="min-h-screen bg-gray-50 flex items-center justify-center p-6">
        <p className={error ? 'text-red-700' : 'text-gray-600'} role={error ? 'alert' : undefined}>{error || 'Loading…'}</p>
      </main>
    );
  }

  const offer = status.offer;
  return (
    <main className="min-h-screen bg-gray-50 py-10 px-4">
      <div className="max-w-lg mx-auto space-y-5">
        <header className="text-center">
          <h1 className="text-2xl font-bold text-gray-900">{status.center_name}</h1>
          <p className="text-gray-600">Hi {status.parent_first_name}, here is where things stand.</p>
        </header>

        {notice && <div className="rounded-lg bg-green-50 border border-green-200 text-green-800 px-4 py-3 text-sm" role="status">{notice}</div>}
        {error && <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 px-4 py-3 text-sm" role="alert">{error}</div>}

        {offer?.status === 'open' && (
          <section className="bg-white rounded-xl border-2 border-blue-500 p-5 space-y-3" aria-label="Spot offered">
            <h2 className="text-lg font-semibold text-gray-900">A spot is open for {offer.child_first_name}!</h2>
            <p className="text-gray-700">
              We can offer {offer.child_first_name} a place in our {offer.age_group_name} group starting {day(offer.start_date)}.
              Please answer by <strong>{offer.expires_label}</strong>.
            </p>
            {!declining ? (
              <div className="flex flex-wrap gap-2">
                <button disabled={busy} onClick={() => run(() => waitlistStatusService.answer(token, 'accept'), "Wonderful! We'll be in touch soon to finish enrollment.")} className={`${btn} bg-blue-600 text-white`}>Accept the spot</button>
                <button disabled={busy} onClick={() => setDeclining(true)} className={`${btn} border border-gray-300 text-gray-700`}>Decline</button>
              </div>
            ) : (
              <div className="space-y-2">
                <p className="text-sm text-gray-700">Would you like to stay on the waitlist? If you stay, you'll move to the back of the line.</p>
                <div className="flex flex-wrap gap-2">
                  <button disabled={busy} onClick={() => run(() => waitlistStatusService.answer(token, 'decline', true), "Got it. You're still on the waitlist.")} className={`${btn} border border-gray-300`}>Decline, keep me on the waitlist</button>
                  <button disabled={busy} onClick={() => run(() => waitlistStatusService.answer(token, 'decline', false), 'Thanks for letting us know. We wish you the best.')} className={`${btn} border border-red-300 text-red-700`}>Decline and leave the waitlist</button>
                  <button onClick={() => setDeclining(false)} className="text-sm text-gray-500 underline">Back</button>
                </div>
              </div>
            )}
          </section>
        )}

        {offer?.status === 'accepted' && (
          <section className="bg-white rounded-xl border border-green-300 p-5" aria-label="Spot accepted">
            <h2 className="text-lg font-semibold text-green-800">You accepted a spot for {offer.child_first_name}</h2>
            <p className="text-gray-700">Starting {day(offer.start_date)} in our {offer.age_group_name} group. We'll contact you to finish enrollment.</p>
          </section>
        )}

        <section className="bg-white rounded-xl border border-gray-200 p-5 space-y-3" aria-label="Status">
          <p className="text-sm text-gray-500">Status</p>
          <p className="text-xl font-semibold text-gray-900">{status.stage_label}</p>
          <ul className="space-y-1 text-gray-700">
            {status.children.map(c => (
              <li key={c.first_name}>
                <span className="font-medium">{c.first_name}</span>
                {c.age_group_name && ` · ${c.age_group_name}`}
                {c.position && c.waitlist_size && ` · ${ordinal(c.position)} of ${c.waitlist_size} in line`}
              </li>
            ))}
          </ul>
          {status.stage === 'waitlisted' && (
            <p className="text-xs text-gray-500">Families with a sibling already enrolled are offered spots first. Your place can change as families join or leave.</p>
          )}
          {status.can_confirm && (
            <div className="pt-2 border-t border-gray-100">
              {status.interest_confirmed_at ? (
                <p className="text-sm text-green-700">Thanks, you told us you're still interested.</p>
              ) : (
                <button disabled={busy} onClick={() => run(() => waitlistStatusService.confirm(token), "Thanks! We've noted that you're still interested.")} className={`${btn} border border-gray-300 text-sm`}>I'm still interested</button>
              )}
            </div>
          )}
        </section>

        {status.can_withdraw && (
          <section className="text-center text-sm">
            {!leaving ? (
              <button onClick={() => setLeaving(true)} className="text-gray-500 underline">Leave the waitlist</button>
            ) : (
              <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-2 text-left">
                <label className="block">
                  <span className="text-gray-700">Mind telling us why? (optional)</span>
                  <input value={reason} onChange={e => setReason(e.target.value)} maxLength={200} className="w-full border border-gray-300 rounded-lg px-3 py-2 mt-1" />
                </label>
                <div className="flex gap-2">
                  <button disabled={busy} onClick={() => run(() => waitlistStatusService.withdraw(token, reason || undefined), "You've been removed from our list. Thank you for considering us.")} className={`${btn} border border-red-300 text-red-700`}>Remove us from the list</button>
                  <button onClick={() => setLeaving(false)} className="text-gray-500 underline">Cancel</button>
                </div>
              </div>
            )}
          </section>
        )}

        {status.center_phone && <p className="text-center text-sm text-gray-500">Questions? Call us at <a className="text-blue-600" href={`tel:${status.center_phone}`}>{status.center_phone}</a>.</p>}
      </div>
    </main>
  );
};
