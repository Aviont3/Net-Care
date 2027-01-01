import React, { useEffect, useState } from 'react';
import { SignatureView } from '@/components/pickup/Signature';
import { attendanceService } from '@/services/attendanceService';
import { apiMessage, ID_CHECKS, LEFT_BY, pickupService, type DeskPass, type IdCheck, type LeftBy } from '@/services/pickupService';

interface Props {
  /** The child tapped on the kiosk; absent when the person starts from their pickup code. */
  child?: { id: string; first_name: string; last_name: string; attendance_id?: string };
  onClose: () => void;
  /** Called after a child leaves, so the kiosk grid refreshes. */
  onChanged: () => void;
}

type Step = 'who' | 'code' | 'ask' | 'waiting' | 'release' | 'paper';

const nowTime = () => new Date().toTimeString().split(' ')[0];
const POLL_MS = 3000;
const big = 'w-full rounded-xl px-4 py-4 text-lg font-semibold disabled:opacity-50';
const primary = `${big} bg-action text-white hover:bg-action-hover`;
const secondary = `${big} border border-line bg-white text-ink hover:bg-canvas`;
const field = 'mt-1 w-full rounded-lg border border-line px-3 py-3 text-lg font-normal';

/**
 * Kiosk check-out: a guardian taps their name; anyone else needs a parent's
 * signature, by pickup code or by asking the parent now. The server enforces
 * the same rules (backend app/services/pickup.py).
 */
export const PickupDialog: React.FC<Props> = ({ child, onClose, onChanged }) => {
  const [step, setStep] = useState<Step>(child ? 'who' : 'code');
  const [guardians, setGuardians] = useState<{ id: string; name: string }[] | null>(null);
  const [code, setCode] = useState('');
  const [person, setPerson] = useState('');
  const [relationship, setRelationship] = useState('');
  const [asked, setAsked] = useState<(DeskPass & { parents_asked: string[] }) | null>(null);
  const [passes, setPasses] = useState<DeskPass[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [idCheck, setIdCheck] = useState<IdCheck | ''>('');
  const [leftBy, setLeftBy] = useState<LeftBy | ''>('');
  const [reason, setReason] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const go = (next: Step) => { setError(''); setStep(next); };
  const run = async (work: () => Promise<void>, fallback: string) => {
    setBusy(true);
    setError('');
    try { await work(); } catch (e) { setError(apiMessage(e, fallback)); } finally { setBusy(false); }
  };

  useEffect(() => {
    if (!child) return;
    pickupService.guardians(child.id).then(setGuardians).catch(() => { setGuardians([]); setError('Could not load the parents. Check the connection.'); });
  }, [child]);

  const showRelease = (found: DeskPass[]) => {
    setPasses(found);
    setChosen(found.filter(p => p.attendance_id).map(p => p.id));
    go('release');
  };

  // Wait for the parent's answer.
  const waitingFor = step === 'waiting' ? asked?.id : undefined;
  useEffect(() => {
    if (!waitingFor) return;
    const timer = window.setInterval(async () => {
      try {
        const p = await pickupService.get(waitingFor);
        if (p.status === 'approved') showRelease([p]);
        else if (p.status !== 'requested') {
          setStep('ask');
          setError(p.status === 'declined' ? 'The parent said no. Do not release the child.' : 'This request is no longer open.');
        }
      } catch { /* try again on the next tick */ }
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [waitingFor]);

  const done = () => { onChanged(); onClose(); };

  const releaseTo = (name: string) => run(async () => {
    await attendanceService.checkOut(child!.attendance_id!, { check_out_time: nowTime(), check_out_by_name: name });
    done();
  }, 'Could not check out. Try again.');

  const lookup = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => showRelease(await pickupService.lookup(code)), 'Could not check that code. Try again.');
  };

  const ask = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      const r = await pickupService.request(child!.id, person, relationship);
      setAsked(r);
      if (r.status === 'approved') showRelease([r]);
      else go('waiting');
    }, 'Could not ask the parent. Try again.');
  };

  const release = () => run(async () => {
    for (const p of passes.filter(x => chosen.includes(x.id))) {
      await attendanceService.checkOut(p.attendance_id!, {
        check_out_time: nowTime(), check_out_by_name: p.person_name, pickup_pass_id: p.id,
        pickup_id_check: idCheck || undefined, pickup_left_by: leftBy || undefined,
      });
      setChosen(ids => ids.filter(id => id !== p.id));
      onChanged();
    }
    onClose();
  }, 'Could not check out. Try again.');

  const releaseOnPaper = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      await attendanceService.checkOut(child!.attendance_id!, {
        check_out_time: nowTime(), check_out_by_name: person, override_reason: reason, override_password: password,
        pickup_id_check: idCheck || undefined, pickup_left_by: leftBy || undefined,
      });
      done();
    }, 'Could not check out. Try again.');
  };

  const staffChecks = (
    <div className="space-y-4 rounded-xl bg-canvas p-4">
      <p className="font-semibold text-ink">Staff: check before they leave</p>
      <Choices label="Who are they?" name="id-check" options={ID_CHECKS} value={idCheck} onChange={setIdCheck} />
      <Choices label="How are they leaving?" name="left-by" options={LEFT_BY} value={leftBy} onChange={setLeftBy} />
    </div>
  );

  const signed = passes[0];
  const title = {
    who: `Who is picking up ${child?.first_name}?`,
    code: 'Enter your pickup code',
    ask: 'Ask the parent to sign',
    waiting: 'Waiting for the parent',
    release: `Pickup by ${signed?.person_name}`,
    paper: 'Written permission on paper',
  }[step];

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/60 p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="mx-auto max-w-lg space-y-4 rounded-2xl bg-white p-6">
        <div className="flex items-start justify-between gap-4">
          <h2 className="text-2xl font-bold text-ink">{title}</h2>
          <button type="button" onClick={onClose} className="py-1 text-muted hover:text-ink">Close</button>
        </div>
        {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-800">{error}</p>}

        {step === 'who' && (
          <>
            {!guardians && <p className="text-muted">Loading…</p>}
            {guardians?.map(g => (
              <button key={g.id} type="button" disabled={busy} onClick={() => releaseTo(g.name)} className={primary}>{g.name}</button>
            ))}
            {guardians && <button type="button" onClick={() => go('code')} className={secondary}>Someone else</button>}
          </>
        )}

        {step === 'code' && (
          <form onSubmit={lookup} className="space-y-4">
            <p className="text-ink">The parent who sent you has a 6-digit code in their app.</p>
            <input aria-label="Pickup code" inputMode="numeric" autoComplete="off" autoFocus maxLength={6} value={code}
              onChange={e => setCode(e.target.value.replace(/\D/g, ''))}
              className="w-full rounded-lg border border-line px-3 py-4 text-center text-3xl tracking-[0.4em]" />
            <button type="submit" disabled={busy || code.length !== 6} className={primary}>Continue</button>
            {child
              ? <button type="button" onClick={() => go('ask')} className={secondary}>No code? Ask the parent now</button>
              : <p className="text-muted">No code? Close this, then tap the child's name.</p>}
          </form>
        )}

        {step === 'ask' && (
          <form onSubmit={ask} className="space-y-4">
            <label className="block font-medium text-ink">Full name of the person picking up, from their photo ID
              <input required autoFocus autoComplete="off" value={person} onChange={e => setPerson(e.target.value)} className={field} />
            </label>
            <label className="block font-medium text-ink">Relationship to the child
              <input value={relationship} onChange={e => setRelationship(e.target.value)} maxLength={100} className={field} />
            </label>
            <button type="submit" disabled={busy || !person.trim()} className={primary}>Ask the parent to sign</button>
          </form>
        )}

        {step === 'waiting' && asked && (
          <>
            {asked.parents_asked.length > 0 ? (
              <p role="status" className="text-ink">
                We asked {asked.parents_asked.join(' and ')} to sign for {asked.person_name}. This screen moves on by itself when they answer. Please call them too, in case they miss it.
              </p>
            ) : (
              <p role="status" className="text-ink">No parent of {child?.first_name} can sign in the app yet. Call them, and use written permission on paper.</p>
            )}
            <button type="button" onClick={() => go('paper')} className={secondary}>Staff: use written permission on paper</button>
          </>
        )}

        {step === 'release' && signed && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line p-4">
              <div>
                <p className="text-ink">Approved by <strong>{signed.signed_by}</strong></p>
                {signed.person_relationship && <p className="text-muted">{signed.person_relationship}</p>}
                {signed.note && <p className="text-muted">{signed.note}</p>}
              </div>
              <SignatureView strokes={signed.signature_strokes} name={signed.signed_by} />
            </div>
            <ul>
              {passes.map(p => (
                <li key={p.id}>
                  <label className="flex items-center gap-3 py-2 text-lg text-ink">
                    <input type="checkbox" className="h-6 w-6" disabled={!p.attendance_id || busy} checked={chosen.includes(p.id)}
                      onChange={e => setChosen(ids => (e.target.checked ? [...ids, p.id] : ids.filter(i => i !== p.id)))} />
                    {p.child_name}{!p.attendance_id && <span className="text-base text-muted">{p.checked_out ? 'already picked up' : 'not here today'}</span>}
                  </label>
                </li>
              ))}
            </ul>
            {staffChecks}
            <button type="button" onClick={release} disabled={busy || !idCheck || !leftBy || chosen.length === 0} className={primary}>
              Release to {signed.person_name}
            </button>
          </>
        )}

        {step === 'paper' && (
          <form onSubmit={releaseOnPaper} className="space-y-4">
            <p className="text-ink">Only for a parent who can't sign in the app. Keep the note in the child's file. Releasing {child?.first_name} to <strong>{person}</strong>.</p>
            <label className="block font-medium text-ink">What did the parent give you?
              <input required minLength={5} maxLength={500} value={reason} onChange={e => setReason(e.target.value)} placeholder="Signed note brought at drop-off" className={field} />
            </label>
            {staffChecks}
            <label className="block font-medium text-ink">Password of the staff member signed in here
              <input required type="password" autoComplete="off" value={password} onChange={e => setPassword(e.target.value)} className={field} />
            </label>
            <button type="submit" disabled={busy || !idCheck || !leftBy || !password || reason.trim().length < 5} className={primary}>Release to {person}</button>
          </form>
        )}
      </div>
    </div>
  );
};

function Choices<T extends string>({ label, name, options, value, onChange }: {
  label: string; name: string; options: Record<T, string>; value: T | ''; onChange: (v: T) => void;
}) {
  return (
    <fieldset>
      <legend className="text-ink">{label}</legend>
      <div className="mt-2 grid grid-cols-2 gap-2">
        {(Object.keys(options) as T[]).map(k => (
          <label key={k} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-3 ${value === k ? 'border-action bg-info-wash' : 'border-line bg-white'}`}>
            <input type="radio" name={name} checked={value === k} onChange={() => onChange(k)} />
            {options[k]}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
