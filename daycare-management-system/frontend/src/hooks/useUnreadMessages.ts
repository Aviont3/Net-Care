import { useEffect, useState } from 'react';
import { inboxService } from '@/services/familyCommsService';

/** Unread parent messages. Refreshes every minute and when the inbox is read. */
export function useUnreadMessages(isStaff: boolean): number {
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    if (!isStaff) return;
    let alive = true;
    const refresh = () => inboxService.unreadCount().then(r => { if (alive) setUnread(r.unread); }).catch(() => {});
    refresh();
    const timer = window.setInterval(refresh, 60000);
    window.addEventListener('netcare:inbox-read', refresh);
    return () => { alive = false; window.clearInterval(timer); window.removeEventListener('netcare:inbox-read', refresh); };
  }, [isStaff]);
  return unread;
}
