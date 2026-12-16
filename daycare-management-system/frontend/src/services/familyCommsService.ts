import { apiRequest } from './api';

// ─── Shared types (#39) ───────────────────────────────────────────
export type EventType = 'holiday' | 'closure' | 'early_closure' | 'field_trip' | 'event';

export const EVENT_TYPE_LABELS: Record<EventType, string> = {
  holiday: 'Holiday (closed)',
  closure: 'Closure',
  early_closure: 'Early closure',
  field_trip: 'Field trip',
  event: 'Event',
};

export const EVENT_COLORS: Record<string, string> = {
  holiday: 'bg-rose-100 text-rose-800 border-rose-200',
  closure: 'bg-rose-100 text-rose-800 border-rose-200',
  early_closure: 'bg-orange-100 text-orange-800 border-orange-200',
  field_trip: 'bg-sky-100 text-sky-800 border-sky-200',
  event: 'bg-violet-100 text-violet-800 border-violet-200',
};

export interface CenterEvent {
  id: string;
  title: string;
  description: string | null;
  event_type: EventType;
  start_date: string;
  end_date: string;
  start_time: string | null;
  end_time: string | null;
  location: string | null;
  closed: boolean;
}

export interface CenterEventInput {
  title: string;
  description?: string;
  event_type: EventType;
  start_date: string;
  end_date?: string;
  start_time?: string | null;
  end_time?: string | null;
  location?: string;
  notify_parents?: boolean;
  send_email?: boolean;
}

export const ABSENCE_REASONS: Record<string, string> = {
  sick: 'Sick',
  vacation: 'Vacation',
  appointment: 'Appointment',
  family: 'Family',
  other: 'Other',
};

export interface Absence {
  id: string;
  child_id: string;
  child_name: string | null;
  start_date: string;
  end_date: string;
  reason: string;
  note: string | null;
  reported_by_role: string;
  reported_by: string | null;
  status: string;
  created_at: string | null;
}

export interface AbsenceInput {
  child_id: string;
  start_date: string;
  end_date?: string;
  reason: string;
  note?: string;
}

export const ALERT_CATEGORIES: Record<string, string> = {
  general: 'General',
  closure: 'Closure',
  event: 'Event',
  reminder: 'Reminder',
  emergency: 'Emergency',
};

export interface Announcement {
  id: string;
  title: string;
  content: string;
  category: string;
  priority: string;
  announcement_date: string;
  expires_on: string | null;
  is_active: boolean;
  event_id: string | null;
  emailed_at: string | null;
  email_count: number;
  read_count: number;
  created_at: string | null;
}

export interface AnnouncementInput {
  title: string;
  content: string;
  category: string;
  priority: string;
  announcement_date?: string;
  expires_on?: string | null;
  send_email: boolean;
}

export interface ThreadSummary {
  id: string;
  subject: string;
  status: 'open' | 'closed';
  parent_id: string;
  parent_name: string | null;
  child_id: string | null;
  child_name: string | null;
  last_message_at: string;
  last_message_preview: string;
  last_sender_role: string | null;
  unread: boolean;
  message_count: number;
}

export interface ThreadMessage {
  id: string;
  body: string;
  sender: { name: string; role: string };
  from_me: boolean;
  created_at: string;
  read_at: string | null;
}

export interface ThreadDetail extends ThreadSummary {
  messages: ThreadMessage[];
}

/** Server times are UTC without a zone suffix. */
export function parseUtc(ts: string): Date {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(ts) ? ts : ts + 'Z');
}

export function fmtDateRange(start: string, end: string): string {
  const s = new Date(start + 'T12:00:00');
  const e = new Date(end + 'T12:00:00');
  const opts: Intl.DateTimeFormatOptions = { weekday: 'short', month: 'short', day: 'numeric' };
  return start === end ? s.toLocaleDateString([], opts) : `${s.toLocaleDateString([], opts)} – ${e.toLocaleDateString([], opts)}`;
}

export function fmtClock(t: string | null | undefined): string {
  if (!t) return '';
  const [h, m] = t.split(':').map(Number);
  const d = new Date();
  d.setHours(h, m, 0, 0);
  return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}

// ─── Staff services ───────────────────────────────────────────────
export const centerEventService = {
  list: (start: string, end: string) =>
    apiRequest<CenterEvent[]>({ method: 'GET', url: '/api/v1/center-events/', params: { start, end } }),
  create: (data: CenterEventInput) =>
    apiRequest<CenterEvent & { announcement_id?: string; emailed?: number }>({ method: 'POST', url: '/api/v1/center-events/', data }),
  update: (id: string, data: Partial<CenterEventInput>) =>
    apiRequest<CenterEvent>({ method: 'PUT', url: `/api/v1/center-events/${id}`, data }),
  remove: (id: string) => apiRequest<void>({ method: 'DELETE', url: `/api/v1/center-events/${id}` }),
};

export const absenceService = {
  list: (params: { start?: string; end?: string; child_id?: string } = {}) =>
    apiRequest<Absence[]>({ method: 'GET', url: '/api/v1/absences/', params }),
  today: () => apiRequest<Absence[]>({ method: 'GET', url: '/api/v1/absences/today' }),
  create: (data: AbsenceInput) => apiRequest<Absence>({ method: 'POST', url: '/api/v1/absences/', data }),
  cancel: (id: string) => apiRequest<void>({ method: 'DELETE', url: `/api/v1/absences/${id}` }),
};

export const announcementService = {
  list: (includeInactive = false) =>
    apiRequest<{ recipient_count: number; announcements: Announcement[] }>({
      method: 'GET', url: '/api/v1/announcements/', params: { include_inactive: includeInactive },
    }),
  create: (data: AnnouncementInput) => apiRequest<Announcement>({ method: 'POST', url: '/api/v1/announcements/', data }),
  email: (id: string) => apiRequest<Announcement>({ method: 'POST', url: `/api/v1/announcements/${id}/email` }),
  remove: (id: string) => apiRequest<void>({ method: 'DELETE', url: `/api/v1/announcements/${id}` }),
};

export const inboxService = {
  threads: (params: { status?: string; unread_only?: boolean; q?: string } = {}) =>
    apiRequest<ThreadSummary[]>({ method: 'GET', url: '/api/v1/messages/threads', params }),
  unreadCount: () => apiRequest<{ unread: number }>({ method: 'GET', url: '/api/v1/messages/unread-count' }),
  thread: (id: string) => apiRequest<ThreadDetail>({ method: 'GET', url: `/api/v1/messages/threads/${id}` }),
  reply: (id: string, body: string) =>
    apiRequest<ThreadDetail>({ method: 'POST', url: `/api/v1/messages/threads/${id}/messages`, data: { body } }),
  start: (data: { parent_id: string; child_id?: string | null; subject: string; body: string }) =>
    apiRequest<ThreadDetail>({ method: 'POST', url: '/api/v1/messages/threads', data }),
  setStatus: (id: string, status: 'open' | 'closed') =>
    apiRequest<ThreadDetail>({ method: 'PATCH', url: `/api/v1/messages/threads/${id}`, data: { status } }),
};
