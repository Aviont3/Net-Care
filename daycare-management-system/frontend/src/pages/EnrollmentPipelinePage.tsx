import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import {
  enrollmentCrmService,
  errorDetail,
  leadService,
  STAGES,
  type AgeGroup,
  type Lead,
  type LeadDetail,
  type ManualStage,
  type Stage,
  type StaffLeadInput,
} from '@/services/enrollmentCrmService';

// Enrollment pipeline board (#43, PR 2). Staff drag families between stages,
// open a family to see its timeline, add notes and book tours.

const BOARD: Stage[] = ['inquiry', 'tour', 'applied', 'waitlisted', 'offered'];
const LABEL = Object.fromEntries(STAGES.map(s => [s.id, s.label])) as Record<Stage, string>;
const MANUAL = new Set(STAGES.filter(s => s.manual).map(s => s.id));
const TIER_LABEL: Record<string, string> = { sibling: 'Sibling', staff: 'Staff child', standard: 'Standard' };

function ageText(birth?: string | null, due?: string | null): string {
  if (!birth) return due ? `due ${new Date(due + 'T00:00').toLocaleDateString()}` : '';
  const b = new Date(birth + 'T00:00');
  const now = new Date();
  let m = (now.getFullYear() - b.getFullYear()) * 12 + (now.getMonth() - b.getMonth());
  if (now.getDate() < b.getDate()) m -= 1;
  return m < 24 ? `${m} mo` : `${Math.floor(m / 12)} yr`;
}

function eventText(type: string, detail?: string | null): string {
  let d: Record<string, unknown> = {};
  try { d = detail ? JSON.parse(detail) : {}; } catch { /* plain text */ }
  switch (type) {
    case 'created': return `Added (${String(d.source ?? '')})`;
    case 'stage_changed': return `Moved from ${LABEL[d.from as Stage] ?? d.from} to ${LABEL[d.to as Stage] ?? d.to}${d.reason ? `: ${d.reason}` : ''}`;
    case 'note': return String(d.text ?? '');
    case 'email': return `Email sent: ${String(d.template ?? '').replace(/_/g, ' ')} (${String(d.status ?? '')})`;
    case 'tour_scheduled': return `Tour booked for ${new Date(String(d.tour_at) + 'Z').toLocaleString()}`;
    case 'tour_outcome': return `Tour ${String(d.outcome ?? '').replace('_', ' ')}${d.note ? `: ${d.note}` : ''}`;
    case 'priority_changed': return `Priority ${TIER_LABEL[String(d.from)]} to ${TIER_LABEL[String(d.to)]}: ${String(d.reason ?? '')}`;
    case 'edited': return `Edited ${(d.fields as string[] | undefined)?.join(', ') ?? 'details'}`;
    case 'child_edited': return `Edited ${String(d.child ?? 'child')}`;
    case 'offer_made': return `Offered ${String(d.age_group)} spot to ${String(d.child)}, starting ${new Date(String(d.start_date) + 'T00:00').toLocaleDateString()}`;
    case 'offer_out_of_order': return `Offered out of order (ahead: ${(d.skipped as string[] | undefined)?.join(', ') ?? ''}): ${String(d.reason ?? '')}`;
    case 'offer_accepted': return `${String(d.child)}'s offer accepted${d.by === 'parent' ? ' by the parent online' : ''}`;
    case 'offer_declined': return `${String(d.child)}'s offer declined${d.by === 'parent' ? ' by the parent online' : ''}${d.keep_on_waitlist ? ', stays on the waitlist' : ''}`;
    case 'offer_withdrawn': return `Offer to ${String(d.child)} withdrawn: ${String(d.reason ?? '')}`;
    case 'offer_expired': return `Offer to ${String(d.child)} expired without an answer`;
    case 'interest_confirmed': return 'Parent confirmed they are still interested';
    case 'enrolled': return `${String(d.child)} enrolled, starting ${new Date(String(d.start_date) + 'T00:00').toLocaleDateString()}`;
    case 'parent_withdrew': return `Parent left the waitlist${d.reason ? `: ${d.reason}` : ''}`;
    default: return type;
  }
}

const utc = (iso?: string | null) => (iso ? new Date(iso.endsWith('Z') ? iso : iso + 'Z') : null);

const AddFamilyModal: React.FC<{ onClose: () => void; onSaved: (l: LeadDetail) => void }> = ({ onClose, onSaved }) => {
  const [f, setF] = useState({ parent_first_name: '', parent_last_name: '', email: '', phone: '', child_first_name: '', birth_date: '', notes: '' });
  const [source, setSource] = useState<StaffLeadInput['source']>('phone');
  const [sendEmail, setSendEmail] = useState(true);
  const [error, setError] = useState('');
  const field = 'w-full border border-gray-300 rounded-lg px-3 py-2';
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      onSaved(await leadService.create({
        parent_first_name: f.parent_first_name, parent_last_name: f.parent_last_name,
        email: f.email || undefined, phone: f.phone || undefined, source, notes: f.notes || undefined,
        send_email: sendEmail && !!f.email,
        children: [{ first_name: f.child_first_name, birth_date: f.birth_date, days_needed: [] }],
      }));
    } catch (err) { setError(errorDetail(err, 'Could not add the family.')); }
  };
  return (
    <div className="fixed inset-0 bg-black/40 z-40 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <form onSubmit={save} className="bg-white rounded-xl p-6 w-full max-w-lg space-y-3">
        <h2 className="text-lg font-semibold">Add a family</h2>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="grid grid-cols-2 gap-3 text-sm">
          <label>Parent first name<input required className={field} value={f.parent_first_name} onChange={e => setF({ ...f, parent_first_name: e.target.value })} /></label>
          <label>Parent last name<input required className={field} value={f.parent_last_name} onChange={e => setF({ ...f, parent_last_name: e.target.value })} /></label>
          <label>Email<input type="email" className={field} value={f.email} onChange={e => setF({ ...f, email: e.target.value })} /></label>
          <label>Phone<input className={field} value={f.phone} onChange={e => setF({ ...f, phone: e.target.value })} /></label>
          <label>Child first name<input required className={field} value={f.child_first_name} onChange={e => setF({ ...f, child_first_name: e.target.value })} /></label>
          <label>Child birth date<input required type="date" className={field} value={f.birth_date} onChange={e => setF({ ...f, birth_date: e.target.value })} /></label>
          <label className="col-span-2">How they reached us
            <select className={field} value={source} onChange={e => setSource(e.target.value as StaffLeadInput['source'])}>
              <option value="phone">Phone call</option><option value="walk_in">Walk-in</option><option value="referral">Referral</option><option value="website">Website</option><option value="other">Other</option>
            </select>
          </label>
          <label className="col-span-2">Notes<textarea rows={2} className={field} value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} /></label>
          <label className="col-span-2 flex items-center gap-2"><input type="checkbox" checked={sendEmail} onChange={e => setSendEmail(e.target.checked)} /> Send the welcome-inquiry email</label>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-gray-300">Cancel</button>
          <button type="submit" className="px-4 py-2 rounded-lg bg-blue-600 text-white font-medium">Add family</button>
        </div>
      </form>
    </div>
  );
};

const LeadDrawer: React.FC<{ id: string; onClose: () => void; onChanged: (l: LeadDetail) => void }> = ({ id, onClose, onChanged }) => {
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [note, setNote] = useState('');
  const [tourAt, setTourAt] = useState('');
  const [error, setError] = useState('');

  useEffect(() => { leadService.get(id).then(setLead).catch(err => setError(errorDetail(err, 'Could not load this family.'))); }, [id]);

  const apply = async (fn: () => Promise<LeadDetail>) => {
    setError('');
    try { const l = await fn(); setLead(l); onChanged(l); } catch (err) { setError(errorDetail(err, 'That did not work.')); }
  };

  const move = (stage: ManualStage) => {
    if (stage === 'lost') {
      const reason = window.prompt('Why is this family no longer interested?');
      if (!reason) return;
      apply(() => leadService.changeStage(id, stage, reason));
    } else apply(() => leadService.changeStage(id, stage));
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/30" onClick={onClose}>
      <aside className="w-full max-w-md h-full bg-white overflow-y-auto p-5 space-y-5" onClick={e => e.stopPropagation()} aria-label="Family details">
        <div className="flex justify-between items-start">
          <div>
            <h2 className="text-lg font-semibold text-gray-900">{lead ? `${lead.parent_first_name} ${lead.parent_last_name}` : 'Loading…'}</h2>
            {lead && <p className="text-sm text-gray-500">{LABEL[lead.stage]} for {lead.days_in_stage} day{lead.days_in_stage === 1 ? '' : 's'} · {TIER_LABEL[lead.priority_tier]}</p>}
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 text-xl leading-none" aria-label="Close">×</button>
        </div>
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        {lead && (
          <>
            <section className="text-sm space-y-1">
              {lead.email && <p><a className="text-blue-600" href={`mailto:${lead.email}`}>{lead.email}</a></p>}
              {lead.phone && <p><a className="text-blue-600" href={`tel:${lead.phone}`}>{lead.phone}</a>{lead.preferred_contact && <span className="text-gray-500"> · prefers {lead.preferred_contact}</span>}</p>}
              {lead.heard_about && <p className="text-gray-600">Heard about us: {lead.heard_about}</p>}
              {lead.message && <p className="text-gray-700 bg-gray-50 rounded p-2">“{lead.message}”</p>}
              <button type="button" onClick={() => navigator.clipboard?.writeText(lead.status_link)} className="text-blue-600 hover:underline"
                      title="The private page where the family sees their place in line and answers offers">
                Copy parent status link
              </button>
            </section>
            <section className="text-sm">
              <h3 className="font-medium text-gray-900 mb-1">Children</h3>
              <ul className="space-y-1">
                {lead.children.map(c => (
                  <li key={c.id}>
                    <span className="font-medium">{c.first_name}</span> · {ageText(c.birth_date, c.due_date)}
                    {c.age_group_name ? ` · ${c.age_group_name}` : ' · no age group'}
                    {c.desired_start_date && ` · start ${new Date(c.desired_start_date + 'T00:00').toLocaleDateString()}`}
                    {c.days_needed.length > 0 && ` · ${c.days_needed.join(', ')}`}
                  </li>
                ))}
              </ul>
            </section>
            <section className="text-sm">
              <h3 className="font-medium text-gray-900 mb-2">Stage</h3>
              {MANUAL.has(lead.stage) ? (
                <div className="flex flex-wrap gap-2">
                  {STAGES.filter(s => s.manual && s.id !== lead.stage).map(s => (
                    <button key={s.id} onClick={() => move(s.id as ManualStage)} className="px-3 py-1 rounded-full border border-gray-300 hover:bg-gray-50">Move to {s.label}</button>
                  ))}
                </div>
              ) : <p className="text-gray-500">This family is {LABEL[lead.stage].toLowerCase()}; it moves through its offer on the Waitlist page.</p>}
              {lead.lost_reason && <p className="text-gray-600 mt-2">Lost: {lead.lost_reason}</p>}
            </section>
            {lead.offers.length > 0 && (
              <section className="text-sm space-y-1">
                <h3 className="font-medium text-gray-900">Offers</h3>
                {lead.offers.map(o => (
                  <p key={o.id}>
                    {o.child_first_name} · {o.age_group_name} · starts {new Date(o.start_date + 'T00:00').toLocaleDateString()} ·{' '}
                    <span className="font-medium">{o.status === 'open' ? `waiting until ${utc(o.expires_at)!.toLocaleString()}` : o.status}</span>
                  </p>
                ))}
                <a href="/waitlist" className="text-blue-600">Manage on the Waitlist page</a>
              </section>
            )}
            <section className="text-sm space-y-2">
              <h3 className="font-medium text-gray-900">Tour</h3>
              {lead.tour_at && (
                <p>{utc(lead.tour_at)!.toLocaleString()}{lead.tour_outcome ? ` · ${lead.tour_outcome.replace('_', ' ')}` : ''}</p>
              )}
              {lead.tour_at && !lead.tour_outcome && (
                <div className="flex gap-2">
                  {(['attended', 'no_show', 'cancelled'] as const).map(o => (
                    <button key={o} onClick={() => apply(() => leadService.tourOutcome(id, o))} className="px-3 py-1 rounded-full border border-gray-300 hover:bg-gray-50">{o === 'no_show' ? 'No-show' : o[0].toUpperCase() + o.slice(1)}</button>
                  ))}
                </div>
              )}
              <div className="flex gap-2">
                <input type="datetime-local" value={tourAt} onChange={e => setTourAt(e.target.value)} className="border border-gray-300 rounded-lg px-2 py-1 flex-1" aria-label="Tour date and time" />
                <button disabled={!tourAt} onClick={() => apply(() => leadService.scheduleTour(id, new Date(tourAt).toISOString()))} className="px-3 py-1 rounded-lg bg-blue-600 text-white disabled:opacity-50">{lead.tour_at ? 'Rebook' : 'Book tour'}</button>
              </div>
            </section>
            <section className="text-sm space-y-2">
              <h3 className="font-medium text-gray-900">Timeline</h3>
              <form onSubmit={e => { e.preventDefault(); if (note.trim()) apply(() => leadService.addNote(id, note)).then(() => setNote('')); }} className="flex gap-2">
                <input value={note} onChange={e => setNote(e.target.value)} placeholder="Add a note" className="border border-gray-300 rounded-lg px-2 py-1 flex-1" />
                <button className="px-3 py-1 rounded-lg border border-gray-300">Add</button>
              </form>
              <ol className="space-y-2">
                {lead.events.map(ev => (
                  <li key={ev.id} className="border-l-2 border-gray-200 pl-3">
                    <p className="text-gray-800">{eventText(ev.type, ev.detail)}</p>
                    <p className="text-xs text-gray-500">{utc(ev.created_at)!.toLocaleString()}{ev.actor_name ? ` · ${ev.actor_name}` : ''}</p>
                  </li>
                ))}
              </ol>
            </section>
          </>
        )}
      </aside>
    </div>
  );
};

export const EnrollmentPipelinePage: React.FC = () => {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [groups, setGroups] = useState<AgeGroup[]>([]);
  const [q, setQ] = useState('');
  const [groupId, setGroupId] = useState('');
  const [showClosed, setShowClosed] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [dragId, setDragId] = useState<string | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setLeads(await leadService.list({ q: q || undefined, age_group_id: groupId || undefined, include_closed: showClosed }));
    } catch (err) { setError(errorDetail(err, 'Could not load the pipeline.')); }
  }, [q, groupId, showClosed]);

  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  useEffect(() => { enrollmentCrmService.getCapacity().then(setGroups).catch(() => setGroups([])); }, []);

  const columns = useMemo(() => (showClosed ? [...BOARD, 'enrolled', 'lost'] as Stage[] : BOARD), [showClosed]);
  const byStage = useMemo(() => {
    const m = new Map<Stage, Lead[]>(columns.map(c => [c, []]));
    leads.forEach(l => m.get(l.stage)?.push(l));
    return m;
  }, [leads, columns]);

  const upsert = (l: Lead) => setLeads(prev => (prev.some(p => p.id === l.id) ? prev.map(p => (p.id === l.id ? l : p)) : [l, ...prev]));

  const drop = async (stage: Stage) => {
    const lead = leads.find(l => l.id === dragId);
    setDragId(null);
    if (!lead || lead.stage === stage) return;
    if (!MANUAL.has(stage) || !MANUAL.has(lead.stage)) { setError('Offered and enrolled families move through their offer, not by dragging.'); return; }
    let reason: string | undefined;
    if (stage === 'lost') { reason = window.prompt('Why is this family no longer interested?') || undefined; if (!reason) return; }
    try { upsert(await leadService.changeStage(lead.id, stage as ManualStage, reason)); setError(''); }
    catch (err) { setError(errorDetail(err, 'Could not move this family.')); }
  };

  return (
    <AdminLayout>
      <div className="p-4 md:p-6 space-y-4">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Enrollment</h1>
            <p className="text-sm text-gray-600">Every family from first inquiry to enrolled. Drag a card to move it.</p>
          </div>
          <button onClick={() => setAdding(true)} className="bg-blue-600 text-white rounded-lg px-4 py-2 font-medium hover:bg-blue-700">+ Add family</button>
        </div>
        <div className="flex flex-wrap gap-3 items-center text-sm">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search parent, child, email or phone" className="border border-gray-300 rounded-lg px-3 py-2 w-64" />
          <select value={groupId} onChange={e => setGroupId(e.target.value)} className="border border-gray-300 rounded-lg px-3 py-2" aria-label="Age group">
            <option value="">All age groups</option>
            {groups.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
          </select>
          <label className="flex items-center gap-2"><input type="checkbox" checked={showClosed} onChange={e => setShowClosed(e.target.checked)} /> Show enrolled and lost</label>
        </div>
        {error && <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 px-4 py-2 text-sm" role="alert">{error}</div>}

        <div className="flex gap-3 overflow-x-auto pb-4">
          {columns.map(stage => (
            <section key={stage} aria-label={LABEL[stage]}
                     onDragOver={e => { if (dragId) e.preventDefault(); }} onDrop={() => drop(stage)}
                     className="bg-gray-100 rounded-xl p-2 w-64 flex-shrink-0 min-h-[300px]">
              <h2 className="text-sm font-semibold text-gray-700 px-2 py-1 flex justify-between">
                <span>{LABEL[stage]}</span><span className="text-gray-500">{byStage.get(stage)?.length ?? 0}</span>
              </h2>
              <ul className="space-y-2 mt-1">
                {byStage.get(stage)?.map(l => (
                  <li key={l.id} draggable={MANUAL.has(l.stage)} onDragStart={() => setDragId(l.id)}
                      className="bg-white rounded-lg border border-gray-200 p-3 text-sm cursor-pointer hover:border-blue-300"
                      onClick={() => setOpenId(l.id)}>
                    <p className="font-medium text-gray-900">{l.parent_first_name} {l.parent_last_name}</p>
                    <p className="text-gray-600">{l.children.map(c => `${c.first_name} (${ageText(c.birth_date, c.due_date)})`).join(', ')}</p>
                    <p className="text-xs text-gray-500 mt-1">
                      {l.children[0]?.age_group_name ?? 'No age group'} · {l.days_in_stage}d in stage
                      {l.priority_tier !== 'standard' && <span className="ml-1 text-amber-700">· {TIER_LABEL[l.priority_tier]}</span>}
                    </p>
                    {l.tour_at && !l.tour_outcome && <p className="text-xs text-blue-700 mt-1">Tour {utc(l.tour_at)!.toLocaleDateString()}</p>}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </div>
      {openId && <LeadDrawer id={openId} onClose={() => setOpenId(null)} onChanged={upsert} />}
      {adding && <AddFamilyModal onClose={() => setAdding(false)} onSaved={l => { setAdding(false); upsert(l); setOpenId(l.id); }} />}
    </AdminLayout>
  );
};
