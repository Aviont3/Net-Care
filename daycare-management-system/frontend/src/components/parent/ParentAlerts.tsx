import React, { useEffect, useState } from 'react';
import { parentCommsService, type ParentAlert } from '@/services/parentCommsService';

const STYLE: Record<string, string> = {
  emergency: 'border-red-300 bg-red-50',
  closure: 'border-rose-200 bg-rose-50',
  event: 'border-violet-200 bg-violet-50',
  reminder: 'border-amber-200 bg-amber-50',
  general: 'border-sky-200 bg-sky-50',
};

const ICON: Record<string, string> = { emergency: '🚨', closure: '🏠', event: '🎉', reminder: '⏰', general: '📣' };

/** Center alerts at the top of the parent home screen. */
export const ParentAlerts: React.FC<{ onChange?: () => void }> = ({ onChange }) => {
  const [alerts, setAlerts] = useState<ParentAlert[]>([]);
  const [showRead, setShowRead] = useState(false);

  useEffect(() => {
    let current = true; // Strict Mode remounts; ignore the first request if it finishes late
    parentCommsService.alerts()
      .then(list => { if (current) setAlerts(list); })
      .catch(() => { if (current) setAlerts([]); });
    return () => { current = false; };
  }, []);

  const dismiss = async (a: ParentAlert) => {
    setAlerts(list => list.map(x => x.id === a.id ? { ...x, read: true } : x));
    try { await parentCommsService.markAlertRead(a.id); onChange?.(); } catch { /* shown as read locally */ }
  };

  const unread = alerts.filter(a => !a.read);
  const read = alerts.filter(a => a.read);
  if (alerts.length === 0) return null;

  const card = (a: ParentAlert) => (
    <div key={a.id} className={`rounded-2xl border p-4 ${STYLE[a.category] ?? STYLE.general} ${a.read ? 'opacity-75' : ''}`} data-testid="parent-alert">
      <div className="flex items-start gap-3">
        <span className="text-xl leading-none" aria-hidden>{ICON[a.category] ?? ICON.general}</span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="font-semibold text-ink">{a.title}</h3>
            {a.priority === 'urgent' && <span className="text-[10px] uppercase tracking-wide px-1.5 py-0.5 rounded bg-red-600 text-white">Urgent</span>}
          </div>
          <p className="text-sm text-ink mt-1 whitespace-pre-line">{a.content}</p>
          <p className="text-xs text-muted mt-1">{new Date(a.announcement_date + 'T12:00:00').toLocaleDateString([], { month: 'short', day: 'numeric' })}</p>
        </div>
        {!a.read && (
          <button onClick={() => dismiss(a)} className="text-xs px-2 py-1 rounded-lg bg-white/70 border border-line text-ink hover:bg-white shrink-0">Got it</button>
        )}
      </div>
    </div>
  );

  return (
    <section className="mb-4 space-y-2" aria-label="Alerts from the center">
      {unread.map(card)}
      {read.length > 0 && (
        <div>
          <button onClick={() => setShowRead(v => !v)} className="text-xs text-muted hover:text-ink">
            {showRead ? 'Hide earlier alerts' : `Earlier alerts (${read.length})`}
          </button>
          {showRead && <div className="mt-2 space-y-2">{read.map(card)}</div>}
        </div>
      )}
    </section>
  );
};
