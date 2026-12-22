import React, { useEffect, useState } from 'react';
import { localToday } from '@/utils/dates';
import {
  DAYS,
  errorDetail,
  publicInquiryService,
  type DayCode,
  type LeadChildInput,
  type PublicInquiry,
} from '@/services/enrollmentCrmService';

// Public enrollment inquiry form (#43). No login. Centers link to /inquire or
// embed it on their website in an iframe (see Enrollment Settings).

const today = localToday;

const emptyChild = (): LeadChildInput & { unborn: boolean } => ({
  first_name: '', last_name: '', birth_date: '', due_date: '', desired_start_date: '', days_needed: [], unborn: false,
});

type ChildForm = ReturnType<typeof emptyChild>;

const input = 'w-full border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500';

export const InquiryPage: React.FC = () => {
  const embedded = new URLSearchParams(window.location.search).get('embed') === '1';
  const [center, setCenter] = useState<{ center_name: string; center_phone: string; age_groups: string[] } | null>(null);
  const [parent, setParent] = useState({ parent_first_name: '', parent_last_name: '', email: '', phone: '', heard_about: '', message: '' });
  const [preferred, setPreferred] = useState<'' | 'email' | 'phone' | 'text'>('');
  const [sibling, setSibling] = useState(false);
  const [children, setChildren] = useState<ChildForm[]>([emptyChild()]);
  const [website, setWebsite] = useState(''); // honeypot
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState('');
  const [error, setError] = useState('');

  useEffect(() => { publicInquiryService.center().then(setCenter).catch(() => setCenter(null)); }, []);

  const setChild = (i: number, patch: Partial<ChildForm>) =>
    setChildren(prev => prev.map((c, j) => (j === i ? { ...c, ...patch } : c)));

  const toggleDay = (i: number, d: DayCode) =>
    setChild(i, { days_needed: children[i].days_needed.includes(d) ? children[i].days_needed.filter(x => x !== d) : [...children[i].days_needed, d] });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    const body: PublicInquiry = {
      ...parent,
      phone: parent.phone || undefined,
      heard_about: parent.heard_about || undefined,
      message: parent.message || undefined,
      preferred_contact: preferred || undefined,
      has_enrolled_sibling: sibling,
      website,
      children: children.map(({ unborn, ...c }) => ({
        first_name: c.first_name,
        last_name: c.last_name || undefined,
        birth_date: unborn ? undefined : c.birth_date || undefined,
        due_date: unborn ? c.due_date || undefined : undefined,
        desired_start_date: c.desired_start_date || undefined,
        days_needed: c.days_needed,
      })),
    };
    try {
      setDone((await publicInquiryService.submit(body)).message);
    } catch (err) {
      setError(errorDetail(err, 'Something went wrong. Please try again or call us.'));
    } finally {
      setSubmitting(false);
    }
  };

  const shell = embedded ? 'p-4' : 'min-h-screen bg-gray-50 py-10 px-4';

  if (done) {
    return (
      <div className={shell}>
        <div className="max-w-xl mx-auto bg-white rounded-2xl border border-gray-200 p-8 text-center">
          <h1 className="text-2xl font-bold text-gray-900 mb-2">Thank you!</h1>
          <p className="text-gray-700">{done}</p>
          {center?.center_phone && <p className="text-gray-500 mt-4 text-sm">Questions? Call {center.center_phone}.</p>}
        </div>
      </div>
    );
  }

  return (
    <div className={shell}>
      <form onSubmit={submit} className="max-w-2xl mx-auto bg-white rounded-2xl border border-gray-200 p-6 md:p-8 space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">{center ? `Enroll at ${center.center_name}` : 'Enrollment inquiry'}</h1>
          <p className="text-gray-600 mt-1 text-sm">Tell us about your family and we will reach out within two business days.</p>
          {center && center.age_groups.length > 0 && (
            <p className="text-gray-500 mt-2 text-sm">We care for: {center.age_groups.join(', ')}.</p>
          )}
        </div>

        {error && <div role="alert" className="rounded-lg bg-red-50 border border-red-200 text-red-700 px-4 py-3 text-sm">{error}</div>}

        <fieldset className="space-y-3">
          <legend className="font-semibold text-gray-900 mb-1">Parent or guardian</legend>
          <div className="grid md:grid-cols-2 gap-3">
            <label className="text-sm">First name<input required maxLength={100} className={input} value={parent.parent_first_name} onChange={e => setParent({ ...parent, parent_first_name: e.target.value })} /></label>
            <label className="text-sm">Last name<input required maxLength={100} className={input} value={parent.parent_last_name} onChange={e => setParent({ ...parent, parent_last_name: e.target.value })} /></label>
            <label className="text-sm">Email<input required type="email" maxLength={255} className={input} value={parent.email} onChange={e => setParent({ ...parent, email: e.target.value })} /></label>
            <label className="text-sm">Phone<input type="tel" maxLength={20} className={input} value={parent.phone} onChange={e => setParent({ ...parent, phone: e.target.value })} /></label>
          </div>
          <label className="text-sm block">Best way to reach you
            <select className={input} value={preferred} onChange={e => setPreferred(e.target.value as typeof preferred)}>
              <option value="">No preference</option><option value="email">Email</option><option value="phone">Phone call</option><option value="text">Text</option>
            </select>
          </label>
        </fieldset>

        {children.map((c, i) => (
          <fieldset key={i} className="space-y-3 border-t border-gray-100 pt-4">
            <div className="flex justify-between items-center">
              <legend className="font-semibold text-gray-900">{children.length > 1 ? `Child ${i + 1}` : 'Your child'}</legend>
              {children.length > 1 && (
                <button type="button" className="text-sm text-gray-500 hover:underline" onClick={() => setChildren(children.filter((_, j) => j !== i))}>Remove</button>
              )}
            </div>
            <div className="grid md:grid-cols-2 gap-3">
              <label className="text-sm">First name{c.unborn && ' (or "Baby")'}<input required maxLength={100} className={input} value={c.first_name} onChange={e => setChild(i, { first_name: e.target.value })} /></label>
              <label className="text-sm">Last name<input maxLength={100} className={input} value={c.last_name} onChange={e => setChild(i, { last_name: e.target.value })} /></label>
            </div>
            <label className="text-sm flex items-center gap-2">
              <input type="checkbox" checked={c.unborn} onChange={e => setChild(i, { unborn: e.target.checked })} /> Not born yet
            </label>
            <div className="grid md:grid-cols-2 gap-3">
              {c.unborn ? (
                <label className="text-sm">Due date<input required type="date" min={today()} className={input} value={c.due_date} onChange={e => setChild(i, { due_date: e.target.value })} /></label>
              ) : (
                <label className="text-sm">Birth date<input required type="date" max={today()} className={input} value={c.birth_date} onChange={e => setChild(i, { birth_date: e.target.value })} /></label>
              )}
              <label className="text-sm">Hoped-for start date<input type="date" min={today()} className={input} value={c.desired_start_date} onChange={e => setChild(i, { desired_start_date: e.target.value })} /></label>
            </div>
            <div className="text-sm">
              <span className="block mb-1">Days needed</span>
              <div className="flex flex-wrap gap-2">
                {DAYS.map(d => (
                  <button key={d.id} type="button" aria-pressed={c.days_needed.includes(d.id)} onClick={() => toggleDay(i, d.id)}
                          className={`px-3 py-1 rounded-full border text-sm ${c.days_needed.includes(d.id) ? 'bg-blue-600 text-white border-blue-600' : 'border-gray-300 text-gray-700'}`}>
                    {d.label}
                  </button>
                ))}
              </div>
            </div>
          </fieldset>
        ))}
        {children.length < 5 && (
          <button type="button" className="text-sm text-blue-600 hover:underline" onClick={() => setChildren([...children, emptyChild()])}>+ Add another child</button>
        )}

        <fieldset className="space-y-3 border-t border-gray-100 pt-4">
          <label className="text-sm flex items-center gap-2">
            <input type="checkbox" checked={sibling} onChange={e => setSibling(e.target.checked)} /> A brother or sister is already enrolled here
          </label>
          <label className="text-sm block">How did you hear about us?<input maxLength={255} className={input} value={parent.heard_about} onChange={e => setParent({ ...parent, heard_about: e.target.value })} /></label>
          <label className="text-sm block">Anything else we should know?<textarea maxLength={2000} rows={3} className={input} value={parent.message} onChange={e => setParent({ ...parent, message: e.target.value })} /></label>
        </fieldset>

        {/* Honeypot: hidden from people and screen readers; bots fill it in. */}
        <div aria-hidden="true" style={{ position: 'absolute', left: '-10000px', width: 1, height: 1, overflow: 'hidden' }}>
          <label>Website<input tabIndex={-1} autoComplete="off" value={website} onChange={e => setWebsite(e.target.value)} name="website" /></label>
        </div>

        <button type="submit" disabled={submitting} className="w-full bg-blue-600 text-white rounded-lg px-4 py-3 font-semibold hover:bg-blue-700 disabled:opacity-60">
          {submitting ? 'Sending…' : 'Send inquiry'}
        </button>
        <p className="text-xs text-gray-500">We only use your details to contact you about care. We never share them.</p>
      </form>
    </div>
  );
};
