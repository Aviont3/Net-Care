import React, { useCallback, useEffect, useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { Conversation } from '@/components/messages/Conversation';
import { NotificationSettings } from '@/components/notifications/NotificationSettings';
import { parentsService } from '@/services/parentsService';
import { inboxService, parseUtc, type ThreadDetail, type ThreadSummary } from '@/services/familyCommsService';

const field = 'block w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-primary-500 focus:border-primary-500';

function fmtShort(ts: string): string {
  const d = parseUtc(ts);
  return d.toDateString() === new Date().toDateString()
    ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
    : d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}

/** Center inbox (#39): every staff member sees and answers parent messages. */
export const MessagesPage: React.FC = () => {
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [filter, setFilter] = useState<'open' | 'unread' | 'closed' | 'all'>('open');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<ThreadDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [composing, setComposing] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    inboxService.threads({
      status: filter === 'open' || filter === 'closed' ? filter : undefined,
      unread_only: filter === 'unread',
      q: search.trim() || undefined,
    })
      .then(setThreads)
      .catch(() => setError('Could not load messages.'))
      .finally(() => setLoading(false));
  }, [filter, search]);

  useEffect(() => {
    const t = setTimeout(load, search ? 300 : 0);
    return () => clearTimeout(t);
  }, [load, search]);

  const open = async (id: string) => {
    setComposing(false);
    try {
      const t = await inboxService.thread(id);
      setSelected(t);
      setThreads(ts => ts.map(x => x.id === id ? { ...x, unread: false } : x));
      window.dispatchEvent(new Event('netcare:inbox-read'));
    } catch { setError('Could not open that conversation.'); }
  };

  const reply = async (body: string) => {
    if (!selected) return;
    const t = await inboxService.reply(selected.id, body);
    setSelected(t);
    load();
  };

  const toggleStatus = async () => {
    if (!selected) return;
    const t = await inboxService.setStatus(selected.id, selected.status === 'open' ? 'closed' : 'open');
    setSelected(t);
    load();
  };

  return (
    <AdminLayout>
      <div className="p-6 max-w-6xl mx-auto">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Messages</h1>
            <p className="text-sm text-gray-500 mt-1">One inbox for the center. Parents see replies with your first name and role only.</p>
          </div>
          <button onClick={() => { setComposing(true); setSelected(null); }} className="px-3 py-2 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700">
            New message
          </button>
        </div>
        <NotificationSettings audience="staff" className="mt-4 max-w-xl" />
        {error && <div className="mt-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}

        <div className="mt-6 grid grid-cols-1 md:grid-cols-5 gap-4 min-h-[560px]">
          <div className="md:col-span-2 bg-white rounded-xl shadow-sm border border-gray-100 flex flex-col">
            <div className="p-3 border-b space-y-2">
              <input aria-label="Search messages" className={field} placeholder="Search name, subject or text" value={search} onChange={e => setSearch(e.target.value)} />
              <div className="flex gap-1 text-xs">
                {(['open', 'unread', 'closed', 'all'] as const).map(f => (
                  <button key={f} onClick={() => setFilter(f)} className={`px-2 py-1 rounded-md capitalize ${filter === f ? 'bg-primary-600 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}`}>{f}</button>
                ))}
              </div>
            </div>
            <ul className="flex-1 overflow-y-auto divide-y" data-testid="inbox-list">
              {loading && threads.length === 0 ? (
                <li className="p-6 text-center text-sm text-gray-400">Loading…</li>
              ) : threads.length === 0 ? (
                <li className="p-6 text-center text-sm text-gray-400">No conversations.</li>
              ) : threads.map(t => (
                <li key={t.id}>
                  <button onClick={() => open(t.id)} className={`w-full text-left px-4 py-3 hover:bg-gray-50 ${selected?.id === t.id ? 'bg-primary-50' : ''}`}>
                    <div className="flex justify-between gap-2">
                      <span className={`text-sm truncate ${t.unread ? 'font-semibold text-gray-900' : 'text-gray-700'}`}>{t.parent_name}</span>
                      <span className="text-xs text-gray-400 shrink-0">{fmtShort(t.last_message_at)}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      {t.unread && <span className="w-2 h-2 rounded-full bg-primary-600 shrink-0" aria-label="Unread" />}
                      <span className={`text-sm truncate ${t.unread ? 'font-medium text-gray-900' : 'text-gray-600'}`}>{t.subject}</span>
                    </div>
                    <p className="text-xs text-gray-500 truncate">
                      {t.child_name ? `${t.child_name} · ` : ''}{t.last_sender_role === 'parent' ? '' : 'You: '}{t.last_message_preview}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <div className="md:col-span-3 bg-white rounded-xl shadow-sm border border-gray-100 flex flex-col overflow-hidden">
            {composing ? (
              <NewThread onCancel={() => setComposing(false)} onSent={t => { setComposing(false); setSelected(t); load(); }} />
            ) : selected ? (
              <>
                <div className="px-4 py-3 border-b flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="font-semibold text-gray-900 truncate">{selected.subject}</h2>
                    <p className="text-xs text-gray-500">{selected.parent_name}{selected.child_name ? ` · about ${selected.child_name}` : ''}</p>
                  </div>
                  <button onClick={toggleStatus} className="text-xs px-2 py-1 rounded border border-gray-200 hover:bg-gray-50 shrink-0">
                    {selected.status === 'open' ? 'Mark done' : 'Reopen'}
                  </button>
                </div>
                <div className="flex-1 min-h-0"><Conversation thread={selected} onReply={reply} viewer="staff" /></div>
              </>
            ) : (
              <div className="flex-1 flex items-center justify-center text-gray-400 text-sm p-8 text-center">Pick a conversation, or start a new message to a family.</div>
            )}
          </div>
        </div>
      </div>
    </AdminLayout>
  );
};

const NewThread: React.FC<{ onCancel: () => void; onSent: (t: ThreadDetail) => void }> = ({ onCancel, onSent }) => {
  const [parents, setParents] = useState<{ id: string; name: string }[]>([]);
  const [parentId, setParentId] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);

  useEffect(() => {
    parentsService.getParents({ page_size: 100 })
      .then(ps => setParents(ps.map(p => ({ id: p.id, name: `${p.first_name} ${p.last_name}` })).sort((a, b) => a.name.localeCompare(b.name))))
      .catch(() => setError('Could not load families.'));
  }, []);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!parentId || !subject.trim() || !body.trim()) { setError('Pick a parent and write a subject and message.'); return; }
    setSending(true);
    setError('');
    try {
      onSent(await inboxService.start({ parent_id: parentId, subject: subject.trim(), body: body.trim() }));
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Message not sent.');
      setSending(false);
    }
  };

  return (
    <form onSubmit={send} className="p-5 space-y-4">
      <h2 className="font-semibold text-gray-900">New message to a family</h2>
      {error && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
      <div>
        <label htmlFor="nt-parent" className="block text-sm font-medium text-gray-700 mb-1">Parent</label>
        <select id="nt-parent" className={field} value={parentId} onChange={e => setParentId(e.target.value)}>
          <option value="">Choose…</option>
          {parents.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="nt-subject" className="block text-sm font-medium text-gray-700 mb-1">Subject</label>
        <input id="nt-subject" className={field} value={subject} onChange={e => setSubject(e.target.value)} />
      </div>
      <div>
        <label htmlFor="nt-body" className="block text-sm font-medium text-gray-700 mb-1">Message</label>
        <textarea id="nt-body" rows={6} className={field} value={body} onChange={e => setBody(e.target.value)} />
      </div>
      <p className="text-xs text-gray-500">The parent gets an email saying a message is waiting (the email never includes the message itself).</p>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className="px-4 py-2 text-sm rounded-md border border-gray-300 text-gray-700 hover:bg-gray-50">Cancel</button>
        <button type="submit" disabled={sending} className="px-4 py-2 text-sm rounded-md bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-50">{sending ? 'Sending…' : 'Send'}</button>
      </div>
    </form>
  );
};
