import { apiRequest } from './api';
import type { SchoolInfo } from '@/types';
import type { Absence, AbsenceInput, CenterEvent, ThreadDetail, ThreadSummary } from './familyCommsService';

export interface ParentAlert {
  id: string;
  title: string;
  content: string;
  category: string;
  priority: string;
  announcement_date: string;
  expires_on: string | null;
  read: boolean;
}

export interface ParentCalendarMonth {
  year: number;
  month: number;
  children: { id: string; first_name: string }[];
  events: CenterEvent[];
  absences: Absence[];
  attendance: { child_id: string; child_name: string; date: string }[];
}

// Parent portal endpoints (#39). Every call is scoped to this family server-side.
export const parentCommsService = {
  calendar: (year: number, month: number) =>
    apiRequest<ParentCalendarMonth>({ method: 'GET', url: '/api/v1/parent/calendar', params: { year, month } }),

  absences: () => apiRequest<Absence[]>({ method: 'GET', url: '/api/v1/parent/absences' }),
  reportAbsence: (data: AbsenceInput) => apiRequest<Absence>({ method: 'POST', url: '/api/v1/parent/absences', data }),
  cancelAbsence: (id: string) => apiRequest<void>({ method: 'DELETE', url: `/api/v1/parent/absences/${id}` }),

  alerts: () => apiRequest<ParentAlert[]>({ method: 'GET', url: '/api/v1/parent/announcements' }),
  markAlertRead: (id: string) => apiRequest<void>({ method: 'POST', url: `/api/v1/parent/announcements/${id}/read` }),

  unread: () => apiRequest<{ announcements: number; messages: number }>({ method: 'GET', url: '/api/v1/parent/unread' }),

  threads: () => apiRequest<ThreadSummary[]>({ method: 'GET', url: '/api/v1/parent/messages/threads' }),
  thread: (id: string) => apiRequest<ThreadDetail>({ method: 'GET', url: `/api/v1/parent/messages/threads/${id}` }),
  startThread: (data: { subject: string; body: string; child_id?: string | null }) =>
    apiRequest<ThreadDetail>({ method: 'POST', url: '/api/v1/parent/messages/threads', data }),
  reply: (id: string, body: string) =>
    apiRequest<ThreadDetail>({ method: 'POST', url: `/api/v1/parent/messages/threads/${id}/messages`, data: { body } }),

  updateSchool: (childId: string, data: SchoolInfo) =>
    apiRequest<SchoolInfo>({ method: 'PUT', url: `/api/v1/parent/children/${childId}/school`, data }),
};
