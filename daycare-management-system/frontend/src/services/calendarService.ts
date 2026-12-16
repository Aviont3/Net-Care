import { apiRequest } from './api';

// ─── Types ────────────────────────────────────────────────────────
export interface CalendarMonthDay {
  date: string;
  attendance_count: number;
  meal_count: number;
  activity_count: number;
  incident_count: number;
  medication_count: number;
  report_count: number;
  absence_count?: number;
  closed?: boolean;
  events?: { id: string; title: string; event_type: string }[];
  status: 'normal' | 'attention' | 'incident' | 'closed';
}

export interface DayAttendance {
  child_name: string;
  check_in_time: string;
  check_out_time: string | null;
  is_late_pickup: boolean;
}

export interface DayActivity {
  child_name: string;
  activity_type: string;
  activity_name: string;
  time: string;
  mood: string | null;
  duration_minutes: number | null;
}

export interface DayIncident {
  child_name: string;
  incident_type: string;
  description: string;
  time: string;
  parent_notified: boolean;
}

export interface DayMedication {
  child_name: string;
  medication_name: string;
  dosage_given: string;
  time: string;
  administered_by: string;
}

export interface DayReport {
  child_name: string;
  id: string;
  generated_at: string;
}

export interface CalendarDayDetail {
  date: string;
  attendance: DayAttendance[];
  activities: DayActivity[];
  meals: DayActivity[];
  incidents: DayIncident[];
  medications: DayMedication[];
  reports: DayReport[];
  absences?: {
    id: string;
    child_name: string;
    reason: string;
    note: string | null;
    reported_by_role: string;
    start_date: string;
    end_date: string;
  }[];
  events?: {
    id: string;
    title: string;
    event_type: string;
    start_time: string | null;
    end_time: string | null;
    location: string | null;
    description: string | null;
  }[];
  closed?: boolean;
  summary: {
    total_attendance: number;
    total_activities: number;
    total_meals: number;
    total_incidents: number;
    total_medications: number;
    total_reports: number;
    total_absences?: number;
  };
}

export interface CalendarMonth {
  year: number;
  month: number;
  total_active_children: number;
  days: CalendarMonthDay[];
}

// ─── Service ──────────────────────────────────────────────────────
export const calendarService = {
  getMonth: (year: number, month: number) =>
    apiRequest<CalendarMonth>({
      method: 'GET',
      url: '/api/v1/calendar/month',
      params: { year, month },
    }),

  getDay: (date: string) =>
    apiRequest<CalendarDayDetail>({
      method: 'GET',
      url: '/api/v1/calendar/day',
      params: { date },
    }),

  getChildMonth: (childId: string, year: number, month: number) =>
    apiRequest<CalendarMonth>({
      method: 'GET',
      url: `/api/v1/calendar/child/${childId}/month`,
      params: { year, month },
    }),
};
