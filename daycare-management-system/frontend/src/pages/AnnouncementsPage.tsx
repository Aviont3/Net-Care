import React, { useEffect, useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { useAuth } from '@/context/AuthContext';
import {
  announcementService, ALERT_CATEGORIES, type Announcement,
} from '@/services/familyCommsService';

const field = 'block w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-primary-500 focus:border-primary-500';

const CATEGORY_STYLES: Record<string, string> = {
  emergency: 'bg-red-100 text-red-800',
  closure: 'bg-rose-100 text-rose-800',
  event: 'bg-violet-100 text-violet-800',
  reminder: 'bg-amber-100 text-amber-800',
  general: 'bg-gray-100 text-gray-700',
};

/** Parent alerts (#39): admins post closures, events and reminders to every family. */
export const AnnouncementsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const [items, setItems] = useState<Announcement[]>([]);
  const [recipients, setRecipients] = useState(0);
  const [loading, setLoading] = useState(true);
  const [showOld, setShowOld] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [category, setCategory] = useState('general');
  const [urgent, setUrgent] = useState(false);
  const [expiresOn, setExpiresOn] = useState('');
  const [sendEmail, setSendEmail] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = () => {
    setLoading(true);
    announcementService.list(showOld)
      .then(r => { setItems(r.announcements); setRecipients(r.recipient_count); })
      .catch(() => setError('Could not load alerts.'))
      .finally(() => setLoading(false));
  };
  useEffect(load, [showOld]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!title.trim() || !content.trim()) { setError('Add a title and a message.'); return; }
    setSaving(true);
    try {
      const a = await announcementService.create({
        title: title.trim(), content: content.trim(), category,
        priority: urgent || category === 'emergency' ? 'urgent' : 'normal',
        expires_on: expiresOn || null, send_email: sendEmail,
      });
      setTitle(''); setContent(''); setCategory('general'); setUrgent(false); setExpiresOn('');
      setNotice(sendEmail ? `Alert posted and emailed to ${a.email_count} famil${a.email_count === 1 ? 'y' : 'ies'}.` : 'Alert posted in the parent portal.');
      load();
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not post the alert.');
    } finally {
      setSaving(false);
    }
  };

  const emailNow = async (a: Announcement) => {
    try {
      const r = await announcementService.email(a.id);
      setNotice(`Emailed "${a.title}" to ${r.email_count} famil${r.email_count === 1 ? 'y' : 'ies'}.`);
      load();
    } catch { setError('Could not email that alert.'); }
  };

  const takeDown = async (a: Announcement) => {
    try {
      await announcementService.remove(a.id);
      setNotice(`"${a.title}" no longer shows to parents.`);
      load();
    } catch { setError('Could not remove that alert.'); }
  };

  return (
    <AdminLayout>
      <div className="p-6 max-w-5xl mx-auto">
        <h1 className="text-2xl font-bold text-gray-900">Parent alerts</h1>
        <p className="text-sm text-gray-500 mt-1">
          Closures, events and reminders for every family. Alerts show at the top of the parent portal.
          {` ${recipients} famil${recipients === 1 ? 'y' : 'ies'} with portal access will get them.`}
        </p>

        {notice && <div className="mt-4 p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg text-sm" role="status">{notice}</div>}
        {error && <div className="mt-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}

        <div className="mt-6 grid grid-cols-1 lg:grid-cols-5 gap-6">
          {isAdmin && (
            <form onSubmit={submit} className="lg:col-span-2 bg-white rounded-xl shadow-sm border border-gray-100 p-5 space-y-4 self-start">
              <h2 className="font-semibold text-gray-900">New alert</h2>
              <div>
                <label htmlFor="al-title" className="block text-sm font-medium text-gray-700 mb-1">Title</label>
                <input id="al-title" className={field} value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Closed Monday for snow" />
              </div>
              <div>
                <label htmlFor="al-body" className="block text-sm font-medium text-gray-700 mb-1">Message</label>
                <textarea id="al-body" rows={5} className={field} value={content} onChange={e => setContent(e.target.value)} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="al-cat" className="block text-sm font-medium text-gray-700 mb-1">Type</label>
                  <select id="al-cat" className={field} value={category} onChange={e => setCategory(e.target.value)}>
                    {Object.entries(ALERT_CATEGORIES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                </div>
                <div>
                  <label htmlFor="al-exp" className="block text-sm font-medium text-gray-700 mb-1">Show until (optional)</label>
                  <input id="al-exp" type="date" className={field} value={expiresOn} onChange={e => setExpiresOn(e.target.value)} />
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm text-gray-800">
                <input type="checkbox" checked={urgent} onChange={e => setUrgent(e.target.checked)} /> Mark as urgent
              </label>
              <label className="flex items-center gap-2 text-sm text-gray-800">
                <input type="checkbox" checked={sendEmail} onChange={e => setSendEmail(e.target.checked)} /> Email it to every family too
              </label>
              <button type="submit" disabled={saving} className="w-full px-4 py-2 text-sm rounded-md bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-50">
                {saving ? 'Posting…' : 'Post alert'}
              </button>
              <p className="text-xs text-gray-500">For a holiday, closure or field trip, add it on the Calendar instead: it can post the alert for you and shows on parents' calendars.</p>
            </form>
          )}

          <div className={isAdmin ? 'lg:col-span-3' : 'lg:col-span-5'}>
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-semibold text-gray-900">{showOld ? 'All alerts' : 'Showing to parents'}</h2>
              <label className="text-sm text-gray-600 flex items-center gap-2">
                <input type="checkbox" checked={showOld} onChange={e => setShowOld(e.target.checked)} /> Include removed
              </label>
            </div>
            {loading ? (
              <p className="text-sm text-gray-400">Loading…</p>
            ) : items.length === 0 ? (
              <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center text-gray-500 text-sm">No alerts yet.</div>
            ) : (
              <ul className="space-y-3">
                {items.map(a => (
                  <li key={a.id} className={`bg-white rounded-xl shadow-sm border p-4 ${a.is_active ? 'border-gray-100' : 'border-gray-100 opacity-60'}`}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className={`text-xs px-2 py-0.5 rounded-full ${CATEGORY_STYLES[a.category] ?? CATEGORY_STYLES.general}`}>{ALERT_CATEGORIES[a.category] ?? a.category}</span>
                          {a.priority === 'urgent' && <span className="text-xs px-2 py-0.5 rounded-full bg-red-600 text-white">Urgent</span>}
                          {!a.is_active && <span className="text-xs text-gray-500">Removed</span>}
                        </div>
                        <h3 className="font-medium text-gray-900 mt-1">{a.title}</h3>
                        <p className="text-sm text-gray-700 whitespace-pre-line mt-1">{a.content}</p>
                        <p className="text-xs text-gray-500 mt-2">
                          Posted {new Date(a.announcement_date + 'T12:00:00').toLocaleDateString()}
                          {a.expires_on ? ` · shows until ${new Date(a.expires_on + 'T12:00:00').toLocaleDateString()}` : ''}
                          {` · seen by ${a.read_count}`}
                          {a.emailed_at ? ` · emailed to ${a.email_count}` : ' · not emailed'}
                        </p>
                      </div>
                      {isAdmin && a.is_active && (
                        <div className="flex flex-col gap-1 shrink-0">
                          {!a.emailed_at && <button onClick={() => emailNow(a)} className="text-xs px-2 py-1 rounded border border-gray-200 hover:bg-gray-50">Email now</button>}
                          <button onClick={() => takeDown(a)} className="text-xs px-2 py-1 rounded border border-gray-200 text-red-600 hover:bg-red-50">Remove</button>
                        </div>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </AdminLayout>
  );
};
