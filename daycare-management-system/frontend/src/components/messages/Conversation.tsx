import React, { useEffect, useRef, useState } from 'react';
import { parseUtc, type ThreadDetail } from '@/services/familyCommsService';

interface Props {
  thread: ThreadDetail;
  onReply: (body: string) => Promise<void>;
  viewer: 'parent' | 'staff';
}

function fmtWhen(ts: string): string {
  const d = parseUtc(ts);
  const sameDay = d.toDateString() === new Date().toDateString();
  return sameDay
    ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
    : d.toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

/** Message bubbles plus a reply box, shared by the center inbox and the parent portal. */
export const Conversation: React.FC<Props> = ({ thread, onReply, viewer }) => {
  const [body, setBody] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView?.({ block: 'end' }); }, [thread.messages.length]);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!body.trim()) return;
    setSending(true);
    setError('');
    try {
      await onReply(body.trim());
      setBody('');
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Message not sent. Try again.');
    } finally {
      setSending(false);
    }
  };

  const lastMine = [...thread.messages].reverse().find(m => m.from_me);

  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto space-y-3 p-4" data-testid="conversation">
        {thread.messages.map(m => (
          <div key={m.id} className={`flex ${m.from_me ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm ${m.from_me ? 'bg-primary-600 text-white rounded-br-sm' : 'bg-gray-100 text-gray-900 rounded-bl-sm'}`}>
              {!m.from_me && (
                <p className="text-[11px] font-medium opacity-70 mb-0.5">
                  {m.sender.name}{m.sender.role && m.sender.role !== 'parent' ? ` · ${m.sender.role}` : ''}
                </p>
              )}
              <p className="whitespace-pre-line break-words">{m.body}</p>
              <p className={`text-[10px] mt-1 ${m.from_me ? 'text-primary-100' : 'text-gray-500'}`}>{fmtWhen(m.created_at)}</p>
            </div>
          </div>
        ))}
        {lastMine && (
          <p className="text-right text-[11px] text-gray-400">
            {lastMine.read_at ? `Seen ${fmtWhen(lastMine.read_at)}` : 'Not seen yet'}
          </p>
        )}
        <div ref={endRef} />
      </div>
      <form onSubmit={send} className="border-t p-3 flex gap-2 items-end bg-white">
        <label htmlFor={`reply-${thread.id}`} className="sr-only">Write a reply</label>
        <textarea
          id={`reply-${thread.id}`}
          rows={2}
          value={body}
          onChange={e => setBody(e.target.value)}
          placeholder={viewer === 'parent' ? 'Write to the center…' : 'Write a reply…'}
          className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-primary-500 focus:border-primary-500"
        />
        <button type="submit" disabled={sending || !body.trim()} className="px-4 py-2 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-50">
          {sending ? 'Sending…' : 'Send'}
        </button>
      </form>
      {error && <p className="px-3 pb-2 text-xs text-red-600">{error}</p>}
    </div>
  );
};
