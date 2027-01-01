import React, { useEffect, useState } from 'react';
import { Conversation } from '@/components/messages/Conversation';
import { parentCommsService } from '@/services/parentCommsService';
import { parseUtc, type ThreadDetail, type ThreadSummary } from '@/services/familyCommsService';
import type { ParentChild } from '@/services/parentService';

const field = 'block w-full px-3 py-2 border border-line rounded-lg text-sm focus:outline-none focus:ring-action focus:border-action';

/** Parent ↔ center messaging (#39). Any staff member can answer. */
export const ParentMessages: React.FC<{ kids: ParentChild[]; onRead: () => void }> = ({ kids, onRead }) => {
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [open, setOpen] = useState<ThreadDetail | null>(null);
  const [composing, setComposing] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = () => parentCommsService.threads().then(setThreads).catch(() => setThreads([])).finally(() => setLoading(false));
  useEffect(() => { load(); }, []);

  const openThread = async (id: string) => {
    const t = await parentCommsService.thread(id);
    setOpen(t);
    setThreads(ts => ts.map(x => x.id === id ? { ...x, unread: false } : x));
    onRead();
  };

  if (open) {
    return (
      <div className="ui-card overflow-hidden flex flex-col h-[70vh]">
        <div className="px-4 py-3 border-b flex items-center gap-2">
          <button onClick={() => { setOpen(null); load(); }} className="text-sm text-action" aria-label="Back to messages">‹ Back</button>
          <div className="min-w-0">
            <h2 className="font-semibold text-ink truncate">{open.subject}</h2>
            {open.child_name && <p className="text-xs text-muted">About {open.child_name.split(' ')[0]}</p>}
          </div>
        </div>
        <div className="flex-1 min-h-0">
          <Conversation thread={open} viewer="parent" onReply={async body => setOpen(await parentCommsService.reply(open.id, body))} />
        </div>
      </div>
    );
  }

  if (composing) {
    return <NewMessage kids={kids} onCancel={() => setComposing(false)} onSent={t => { setComposing(false); setOpen(t); load(); }} />;
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted">Message the center. Any of our staff can answer.</p>
        <button onClick={() => setComposing(true)} className="text-sm px-3 py-1.5 rounded-lg bg-action text-white hover:bg-action-hover">New message</button>
      </div>
      <div className="ui-card overflow-hidden">
        {loading ? (
          <p className="p-6 text-center text-sm text-faint">Loading…</p>
        ) : threads.length === 0 ? (
          <p className="p-6 text-center text-sm text-faint">No messages yet.</p>
        ) : (
          <ul className="divide-y" data-testid="parent-threads">
            {threads.map(t => (
              <li key={t.id}>
                <button onClick={() => openThread(t.id)} className="w-full text-left px-4 py-3 hover:bg-canvas">
                  <div className="flex justify-between gap-2">
                    <span className={`text-sm truncate ${t.unread ? 'font-semibold text-ink' : 'text-ink'}`}>
                      {t.unread && <span className="inline-block w-2 h-2 rounded-full bg-action mr-1.5 align-middle" />}
                      {t.subject}
                    </span>
                    <span className="text-xs text-faint shrink-0">{parseUtc(t.last_message_at).toLocaleDateString([], { month: 'short', day: 'numeric' })}</span>
                  </div>
                  <p className="text-xs text-muted truncate">{t.last_sender_role === 'parent' ? 'You: ' : ''}{t.last_message_preview}</p>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
};

const NewMessage: React.FC<{ kids: ParentChild[]; onCancel: () => void; onSent: (t: ThreadDetail) => void }> = ({ kids, onCancel, onSent }) => {
  const [childId, setChildId] = useState(kids.length === 1 ? kids[0].id : '');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subject.trim() || !body.trim()) { setError('Add a subject and a message.'); return; }
    setSending(true);
    setError('');
    try {
      onSent(await parentCommsService.startThread({ subject: subject.trim(), body: body.trim(), child_id: childId || null }));
    } catch {
      setError('Message not sent. Try again.');
      setSending(false);
    }
  };

  return (
    <form onSubmit={send} className="ui-card p-4 space-y-3">
      <h2 className="font-semibold text-ink">New message to the center</h2>
      {error && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
      {kids.length > 1 && (
        <div>
          <label htmlFor="pm-child" className="block text-sm font-medium text-ink mb-1">About</label>
          <select id="pm-child" className={field} value={childId} onChange={e => setChildId(e.target.value)}>
            <option value="">Our family</option>
            {kids.map(k => <option key={k.id} value={k.id}>{k.first_name}</option>)}
          </select>
        </div>
      )}
      <div>
        <label htmlFor="pm-subject" className="block text-sm font-medium text-ink mb-1">Subject</label>
        <input id="pm-subject" className={field} value={subject} onChange={e => setSubject(e.target.value)} placeholder="e.g. Pickup change on Friday" />
      </div>
      <div>
        <label htmlFor="pm-body" className="block text-sm font-medium text-ink mb-1">Message</label>
        <textarea id="pm-body" rows={5} className={field} value={body} onChange={e => setBody(e.target.value)} />
      </div>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className="px-4 py-2 text-sm rounded-lg border border-line text-ink hover:bg-canvas">Cancel</button>
        <button type="submit" disabled={sending} className="px-4 py-2 text-sm rounded-lg bg-action text-white hover:bg-action-hover disabled:opacity-50">{sending ? 'Sending…' : 'Send'}</button>
      </div>
    </form>
  );
};
