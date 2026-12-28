import React, { useCallback, useEffect, useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { useAuth } from '@/context/AuthContext';
import {
  enrollmentCrmService,
  errorDetail,
  type AgeGroupCapacity,
  type AgeGroupInput,
  type EmailTemplate,
} from '@/services/enrollmentCrmService';

// Enrollment settings (#43, PR 1): licensed age groups with open spots, and
// the wording of the automatic waitlist emails.

type Tab = 'groups' | 'emails' | 'form';

const EMPTY_GROUP: AgeGroupInput = { name: '', min_age_months: 0, max_age_months: 12, licensed_capacity: 4 };

function ageLabel(months: number): string {
  if (months < 24) return `${months} mo`;
  const y = Math.floor(months / 12);
  const m = months % 12;
  return m ? `${y} yr ${m} mo` : `${y} yr`;
}

const AgeGroupsTab: React.FC = () => {
  const [groups, setGroups] = useState<AgeGroupCapacity[]>([]);
  const [form, setForm] = useState<AgeGroupInput>(EMPTY_GROUP);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setGroups(await enrollmentCrmService.getCapacity());
    } catch (err) {
      setError(errorDetail(err, 'Could not load age groups.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      if (editingId) await enrollmentCrmService.updateAgeGroup(editingId, form);
      else await enrollmentCrmService.createAgeGroup(form);
      setForm(EMPTY_GROUP);
      setEditingId(null);
      await load();
    } catch (err) {
      setError(errorDetail(err, 'Could not save the age group.'));
    }
  };

  const edit = (g: AgeGroupCapacity) => {
    setEditingId(g.id);
    setForm({ name: g.name, min_age_months: g.min_age_months, max_age_months: g.max_age_months, licensed_capacity: g.licensed_capacity });
  };

  const remove = async (g: AgeGroupCapacity) => {
    if (!window.confirm(`Hide the ${g.name} group? Waitlist history is kept.`)) return;
    try {
      await enrollmentCrmService.deactivateAgeGroup(g.id);
      await load();
    } catch (err) {
      setError(errorDetail(err, 'Could not hide the age group.'));
    }
  };

  const num = (field: keyof AgeGroupInput) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm(f => ({ ...f, [field]: Number(e.target.value) }));

  const totalCap = groups.reduce((s, g) => s + g.licensed_capacity, 0);
  const totalEnrolled = groups.reduce((s, g) => s + g.enrolled_count, 0);
  const totalHeld = groups.reduce((s, g) => s + g.held_spots, 0);
  const totalOpen = groups.reduce((s, g) => s + g.open_spots, 0);

  return (
    <div className="space-y-6">
      {error && <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 px-4 py-3 text-sm">{error}</div>}

      <div className="bg-white rounded-xl border border-gray-200 overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead className="bg-gray-50 text-gray-600">
            <tr>
              <th className="text-left px-4 py-3 font-medium">Age group</th>
              <th className="text-left px-4 py-3 font-medium">Ages</th>
              <th className="text-right px-4 py-3 font-medium">Capacity</th>
              <th className="text-right px-4 py-3 font-medium">Enrolled</th>
              <th className="text-right px-4 py-3 font-medium">Held</th>
              <th className="text-right px-4 py-3 font-medium">Open spots</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {loading && <tr><td colSpan={7} className="px-4 py-6 text-center text-gray-500">Loading…</td></tr>}
            {!loading && groups.length === 0 && (
              <tr><td colSpan={7} className="px-4 py-6 text-center text-gray-500">No age groups yet. Add your licensed groups below.</td></tr>
            )}
            {groups.map(g => (
              <tr key={g.id}>
                <td className="px-4 py-3 font-medium text-gray-900">{g.name}</td>
                <td className="px-4 py-3 text-gray-600">{ageLabel(g.min_age_months)} to {ageLabel(g.max_age_months)}</td>
                <td className="px-4 py-3 text-right">{g.licensed_capacity}</td>
                <td className="px-4 py-3 text-right">{g.enrolled_count}</td>
                <td className="px-4 py-3 text-right">{g.held_spots}</td>
                <td className="px-4 py-3 text-right">
                  <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${g.open_spots > 0 ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-600'}`}>
                    {g.open_spots}
                  </span>
                </td>
                <td className="px-4 py-3 text-right whitespace-nowrap">
                  <button onClick={() => edit(g)} className="text-blue-600 hover:underline mr-3">Edit</button>
                  <button onClick={() => remove(g)} className="text-gray-500 hover:underline">Hide</button>
                </td>
              </tr>
            ))}
          </tbody>
          {groups.length > 0 && (
            <tfoot className="bg-gray-50 font-medium">
              <tr>
                <td className="px-4 py-3" colSpan={2}>Total</td>
                <td className="px-4 py-3 text-right">{totalCap}</td>
                <td className="px-4 py-3 text-right">{totalEnrolled}</td>
                <td className="px-4 py-3 text-right">{totalHeld}</td>
                <td className="px-4 py-3 text-right">{totalOpen}</td>
                <td />
              </tr>
            </tfoot>
          )}
        </table>
      </div>
      <p className="text-xs text-gray-500">Enrolled counts active children by their age today. Held spots are open or accepted waitlist offers. Open spots = capacity − enrolled − held. A child counts in a group from its starting age up to, but not including, its ending age.</p>

      <form onSubmit={save} className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-2 md:grid-cols-5 gap-3 items-end">
        <label className="col-span-2 md:col-span-1 text-sm">
          <span className="block text-gray-600 mb-1">Name</span>
          <input required value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                 className="w-full border border-gray-300 rounded-lg px-3 py-2" placeholder="Toddler" />
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">From (months)</span>
          <input type="number" min={0} required value={form.min_age_months} onChange={num('min_age_months')} className="w-full border border-gray-300 rounded-lg px-3 py-2" />
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Up to (months)</span>
          <input type="number" min={1} required value={form.max_age_months} onChange={num('max_age_months')} className="w-full border border-gray-300 rounded-lg px-3 py-2" />
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Licensed capacity</span>
          <input type="number" min={0} required value={form.licensed_capacity} onChange={num('licensed_capacity')} className="w-full border border-gray-300 rounded-lg px-3 py-2" />
        </label>
        <div className="flex gap-2">
          <button type="submit" className="flex-1 bg-blue-600 text-white rounded-lg px-4 py-2 font-medium hover:bg-blue-700">
            {editingId ? 'Save' : 'Add group'}
          </button>
          {editingId && (
            <button type="button" onClick={() => { setEditingId(null); setForm(EMPTY_GROUP); }} className="px-3 py-2 rounded-lg border border-gray-300">Cancel</button>
          )}
        </div>
      </form>
    </div>
  );
};

const EmailsTab: React.FC = () => {
  const { user } = useAuth();
  const [templates, setTemplates] = useState<EmailTemplate[]>([]);
  const [selectedKey, setSelectedKey] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [preview, setPreview] = useState<{ subject: string; body: string } | null>(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const selected = templates.find(t => t.key === selectedKey);

  useEffect(() => {
    enrollmentCrmService.getTemplates()
      .then(list => {
        setTemplates(list);
        if (list[0]) setSelectedKey(list[0].key);
      })
      .catch(err => setError(errorDetail(err, 'Could not load email templates.')));
  }, []);

  useEffect(() => {
    if (selected) { setSubject(selected.subject); setBody(selected.body); setPreview(null); setMessage(''); setError(''); }
  }, [selectedKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const replace = (t: EmailTemplate) => setTemplates(prev => prev.map(p => (p.key === t.key ? t : p)));

  const run = async (fn: () => Promise<void>) => {
    setError(''); setMessage('');
    try { await fn(); } catch (err) { setError(errorDetail(err, 'Something went wrong.')); }
  };

  const save = () => run(async () => {
    replace(await enrollmentCrmService.updateTemplate(selectedKey, { subject, body }));
    setMessage('Saved.');
  });
  const reset = () => run(async () => {
    const t = await enrollmentCrmService.resetTemplate(selectedKey);
    replace(t); setSubject(t.subject); setBody(t.body);
    setMessage('Restored the default wording.');
  });
  const toggle = () => run(async () => {
    if (!selected) return;
    replace(await enrollmentCrmService.updateTemplate(selectedKey, { is_active: !selected.is_active }));
  });
  const showPreview = () => run(async () => {
    await enrollmentCrmService.updateTemplate(selectedKey, { subject, body }).then(replace);
    setPreview(await enrollmentCrmService.previewTemplate(selectedKey));
  });
  const sendTest = () => run(async () => {
    if (!user?.email) return;
    const r = await enrollmentCrmService.sendTest(selectedKey, user.email);
    setMessage(r.status === 'sent' ? `Test sent to ${user.email}.`
      : r.status === 'logged' ? 'Email sending is not switched on yet, so the test was logged instead of sent.'
      : `The test did not send: ${r.error ?? r.status}`);
  });

  return (
    <div className="grid md:grid-cols-3 gap-6">
      <ul className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100 h-fit">
        {templates.map(t => (
          <li key={t.key}>
            <button onClick={() => setSelectedKey(t.key)}
                    className={`w-full text-left px-4 py-3 text-sm flex justify-between items-center ${t.key === selectedKey ? 'bg-blue-50 text-blue-700 font-medium' : 'hover:bg-gray-50'}`}>
              <span>{t.name}</span>
              {!t.is_active && <span className="text-xs text-gray-500">Off</span>}
            </button>
          </li>
        ))}
      </ul>

      {selected && (
        <div className="md:col-span-2 space-y-4">
          {error && <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 px-4 py-3 text-sm">{error}</div>}
          {message && <div className="rounded-lg bg-green-50 border border-green-200 text-green-700 px-4 py-3 text-sm">{message}</div>}
          <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
            <div className="flex justify-between items-center">
              <h3 className="font-semibold text-gray-900">{selected.name}</h3>
              <label className="text-sm flex items-center gap-2">
                <input type="checkbox" checked={selected.is_active} onChange={toggle} />
                Send this email
              </label>
            </div>
            <label className="block text-sm">
              <span className="block text-gray-600 mb-1">Subject</span>
              <input value={subject} onChange={e => setSubject(e.target.value)} className="w-full border border-gray-300 rounded-lg px-3 py-2" />
            </label>
            <label className="block text-sm">
              <span className="block text-gray-600 mb-1">Message</span>
              <textarea value={body} onChange={e => setBody(e.target.value)} rows={10} className="w-full border border-gray-300 rounded-lg px-3 py-2 font-mono text-sm" />
            </label>
            <p className="text-xs text-gray-500">
              You can use: {selected.placeholders.map(p => `{{${p}}}`).join(', ')}
            </p>
            <div className="flex flex-wrap gap-2">
              <button onClick={save} className="bg-blue-600 text-white rounded-lg px-4 py-2 text-sm font-medium hover:bg-blue-700">Save</button>
              <button onClick={showPreview} className="border border-gray-300 rounded-lg px-4 py-2 text-sm">Save and preview</button>
              <button onClick={sendTest} className="border border-gray-300 rounded-lg px-4 py-2 text-sm">Send me a test</button>
              <button onClick={reset} className="text-gray-500 text-sm px-2 hover:underline">Restore default</button>
            </div>
          </div>
          {preview && (
            <div className="bg-gray-50 rounded-xl border border-gray-200 p-4 text-sm">
              <p className="text-gray-500 mb-1">Preview with sample family</p>
              <p className="font-semibold mb-3">{preview.subject}</p>
              <pre className="whitespace-pre-wrap font-sans text-gray-800">{preview.body}</pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const InquiryFormTab: React.FC = () => {
  const link = `${window.location.origin}/inquire`;
  const embed = `<iframe src="${link}?embed=1" title="Enrollment inquiry" style="width:100%;min-height:1100px;border:0"></iframe>`;
  const [copied, setCopied] = useState('');
  const copy = (text: string, what: string) => {
    navigator.clipboard?.writeText(text).then(() => setCopied(what)).catch(() => setCopied(''));
  };
  return (
    <div className="space-y-4 max-w-3xl">
      <p className="text-sm text-gray-600">Families fill in this form to join your pipeline. Each inquiry lands in the Inquiry column on the Enrollment page and gets the "Inquiry received" email.</p>
      <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-2">
        <h3 className="font-semibold text-gray-900">Share a link</h3>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <input readOnly value={link} className="min-w-0 w-full flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm bg-gray-50" aria-label="Inquiry form link" />
          <div className="flex shrink-0 gap-2">
            <button onClick={() => copy(link, 'link')} className="border border-gray-300 rounded-lg px-3 py-2 text-sm">{copied === 'link' ? 'Copied' : 'Copy'}</button>
            <a href={link} target="_blank" rel="noreferrer" className="border border-gray-300 rounded-lg px-3 py-2 text-sm">Open</a>
          </div>
        </div>
      </div>
      <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-2">
        <h3 className="font-semibold text-gray-900">Put it on your website</h3>
        <p className="text-sm text-gray-600">Paste this code where you want the form to appear.</p>
        <textarea readOnly rows={3} value={embed} className="w-full border border-gray-300 rounded-lg px-3 py-2 text-xs font-mono bg-gray-50" aria-label="Embed code" />
        <button onClick={() => copy(embed, 'embed')} className="border border-gray-300 rounded-lg px-3 py-2 text-sm">{copied === 'embed' ? 'Copied' : 'Copy code'}</button>
      </div>
    </div>
  );
};

export const EnrollmentSettingsPage: React.FC = () => {
  const [tab, setTab] = useState<Tab>('groups');
  return (
    <AdminLayout>
      <div className="max-w-6xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Enrollment settings</h1>
          <p className="text-gray-600 text-sm mt-1">Set your licensed age groups and the emails families get as they move through the waitlist.</p>
        </div>
        <div className="flex flex-wrap gap-2 border-b border-gray-200">
          {([['groups', 'Age groups and capacity'], ['emails', 'Waitlist emails'], ['form', 'Inquiry form']] as [Tab, string][]).map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)}
                    className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${tab === id ? 'border-blue-600 text-blue-700' : 'border-transparent text-gray-500 hover:text-gray-700'}`}>
              {label}
            </button>
          ))}
        </div>
        {tab === 'groups' ? <AgeGroupsTab /> : tab === 'emails' ? <EmailsTab /> : <InquiryFormTab />}
      </div>
    </AdminLayout>
  );
};
