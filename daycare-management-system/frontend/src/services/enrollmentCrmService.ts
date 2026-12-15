import api from './api';

// Enrollment CRM foundations (#43): age groups, capacity and email templates.

export interface AgeGroup {
  id: string;
  name: string;
  min_age_months: number;
  max_age_months: number;
  licensed_capacity: number;
  sort_order: number;
  is_active: boolean;
}

export interface AgeGroupCapacity extends AgeGroup {
  enrolled_count: number;
  held_spots: number; // open or accepted waitlist offers
  open_spots: number;
}

export type AgeGroupInput = Pick<AgeGroup, 'name' | 'min_age_months' | 'max_age_months' | 'licensed_capacity'> & {
  sort_order?: number;
};

export interface EmailTemplate {
  id: string;
  key: string;
  name: string;
  subject: string;
  body: string;
  is_active: boolean;
  placeholders: string[];
  updated_at: string;
}

export const enrollmentCrmService = {
  async getCapacity(): Promise<AgeGroupCapacity[]> {
    return (await api.get('/api/v1/age-groups/capacity')).data;
  },
  async createAgeGroup(data: AgeGroupInput): Promise<AgeGroup> {
    return (await api.post('/api/v1/age-groups/', data)).data;
  },
  async updateAgeGroup(id: string, data: Partial<AgeGroupInput> & { is_active?: boolean }): Promise<AgeGroup> {
    return (await api.put(`/api/v1/age-groups/${id}`, data)).data;
  },
  async deactivateAgeGroup(id: string): Promise<void> {
    await api.delete(`/api/v1/age-groups/${id}`);
  },
  async getTemplates(): Promise<EmailTemplate[]> {
    return (await api.get('/api/v1/email-templates/')).data;
  },
  async updateTemplate(key: string, data: Partial<Pick<EmailTemplate, 'subject' | 'body' | 'is_active'>>): Promise<EmailTemplate> {
    return (await api.put(`/api/v1/email-templates/${key}`, data)).data;
  },
  async resetTemplate(key: string): Promise<EmailTemplate> {
    return (await api.post(`/api/v1/email-templates/${key}/reset`)).data;
  },
  async previewTemplate(key: string): Promise<{ subject: string; body: string }> {
    return (await api.get(`/api/v1/email-templates/${key}/preview`)).data;
  },
  async sendTest(key: string, to_email: string): Promise<{ status: string; error?: string }> {
    return (await api.post(`/api/v1/email-templates/${key}/test`, { to_email })).data;
  },
};

export function errorDetail(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
  return fallback;
}

// ── Leads and pipeline (PR 2) ───────────────────────────────

export type Stage = 'inquiry' | 'tour' | 'applied' | 'waitlisted' | 'offered' | 'enrolled' | 'lost';
export type ManualStage = 'inquiry' | 'tour' | 'applied' | 'waitlisted' | 'lost';
export type Tier = 'sibling' | 'staff' | 'standard';
export type DayCode = 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun';

export const STAGES: { id: Stage; label: string; manual: boolean }[] = [
  { id: 'inquiry', label: 'Inquiry', manual: true },
  { id: 'tour', label: 'Tour', manual: true },
  { id: 'applied', label: 'Applied', manual: true },
  { id: 'waitlisted', label: 'Waitlisted', manual: true },
  { id: 'offered', label: 'Offered', manual: false },
  { id: 'enrolled', label: 'Enrolled', manual: false },
  { id: 'lost', label: 'Lost', manual: true },
];

export const DAYS: { id: DayCode; label: string }[] = [
  { id: 'mon', label: 'Mon' }, { id: 'tue', label: 'Tue' }, { id: 'wed', label: 'Wed' },
  { id: 'thu', label: 'Thu' }, { id: 'fri', label: 'Fri' }, { id: 'sat', label: 'Sat' }, { id: 'sun', label: 'Sun' },
];

export interface LeadChildInput {
  first_name: string;
  last_name?: string;
  birth_date?: string;
  due_date?: string;
  desired_start_date?: string;
  days_needed: DayCode[];
}

export interface LeadChild extends LeadChildInput {
  id: string;
  age_group_id?: string | null;
  age_group_name?: string | null;
  converted_child_id?: string | null;
}

export interface LeadEvent {
  id: string;
  type: string;
  detail?: string | null;
  actor_name?: string | null;
  created_at: string;
}

export interface Lead {
  id: string;
  parent_first_name: string;
  parent_last_name: string;
  email?: string | null;
  phone?: string | null;
  preferred_contact?: string | null;
  source: string;
  heard_about?: string | null;
  message?: string | null;
  notes?: string | null;
  stage: Stage;
  stage_changed_at: string;
  days_in_stage: number;
  priority_tier: Tier;
  waitlist_added_at?: string | null;
  lost_reason?: string | null;
  tour_at?: string | null;
  tour_outcome?: string | null;
  assigned_to?: string | null;
  created_at: string;
  children: LeadChild[];
}

export interface LeadDetail extends Lead {
  events: LeadEvent[];
  offers: Offer[];
  status_link: string;
}

export interface PublicInquiry {
  parent_first_name: string;
  parent_last_name: string;
  email: string;
  phone?: string;
  preferred_contact?: 'email' | 'phone' | 'text';
  heard_about?: string;
  message?: string;
  has_enrolled_sibling: boolean;
  children: LeadChildInput[];
  website?: string; // honeypot, always empty for people
}

export interface StaffLeadInput {
  parent_first_name: string;
  parent_last_name: string;
  email?: string;
  phone?: string;
  source: 'website' | 'phone' | 'walk_in' | 'referral' | 'other';
  notes?: string;
  children: LeadChildInput[];
  send_email: boolean;
}

const LEADS = '/api/v1/leads';
const PUBLIC = '/api/v1/public';

export const leadService = {
  async list(params: { stage?: Stage; q?: string; age_group_id?: string; include_closed?: boolean } = {}): Promise<Lead[]> {
    return (await api.get(`${LEADS}/`, { params })).data;
  },
  async get(id: string): Promise<LeadDetail> {
    return (await api.get(`${LEADS}/${id}`)).data;
  },
  async create(data: StaffLeadInput): Promise<LeadDetail> {
    return (await api.post(`${LEADS}/`, data)).data;
  },
  async update(id: string, data: Record<string, unknown>): Promise<LeadDetail> {
    return (await api.patch(`${LEADS}/${id}`, data)).data;
  },
  async changeStage(id: string, stage: ManualStage, lost_reason?: string): Promise<LeadDetail> {
    return (await api.post(`${LEADS}/${id}/stage`, { stage, lost_reason })).data;
  },
  async addNote(id: string, text: string): Promise<LeadDetail> {
    return (await api.post(`${LEADS}/${id}/notes`, { text })).data;
  },
  async scheduleTour(id: string, tourAtIso: string): Promise<LeadDetail> {
    return (await api.post(`${LEADS}/${id}/tour`, { tour_at: tourAtIso })).data;
  },
  async tourOutcome(id: string, outcome: 'attended' | 'no_show' | 'cancelled', note?: string): Promise<LeadDetail> {
    return (await api.post(`${LEADS}/${id}/tour/outcome`, { outcome, note })).data;
  },
};

export const publicInquiryService = {
  async center(): Promise<{ center_name: string; center_phone: string; age_groups: string[] }> {
    return (await api.get(`${PUBLIC}/center`)).data;
  },
  async submit(data: PublicInquiry): Promise<{ message: string }> {
    return (await api.post(`${PUBLIC}/inquiries`, data)).data;
  },
};

// ── Waitlist and spot offers (PR 3) ─────────────────────────

export type OfferStatus = 'open' | 'accepted' | 'declined' | 'expired' | 'withdrawn' | 'enrolled';

export interface Offer {
  id: string;
  lead_id: string;
  lead_child_id: string;
  child_first_name: string;
  parent_name: string;
  age_group_id: string;
  age_group_name: string;
  start_date: string;
  expires_at: string;
  status: OfferStatus;
  responded_at?: string | null;
  response_note?: string | null;
  note?: string | null;
  made_by_name?: string | null;
  created_at: string;
}

export interface WaitlistEntry {
  position: number;
  lead_id: string;
  lead_child_id: string;
  child_first_name: string;
  child_last_name?: string | null;
  birth_date?: string | null;
  due_date?: string | null;
  desired_start_date?: string | null;
  days_needed: DayCode[];
  parent_name: string;
  email?: string | null;
  phone?: string | null;
  priority_tier: Tier;
  waitlist_added_at?: string | null;
  last_checkin_sent_at?: string | null;
  interest_confirmed_at?: string | null;
}

export interface WaitlistGroup {
  age_group_id?: string | null;
  age_group_name: string;
  licensed_capacity?: number | null;
  enrolled_count?: number | null;
  held_spots?: number | null;
  open_spots?: number | null;
  entries: WaitlistEntry[];
}

export interface OfferInput {
  lead_id: string;
  lead_child_id: string;
  start_date: string;
  respond_days: number;
  note?: string;
  skip_reason?: string;
}

export interface DailyJobResult {
  offers_expired: number;
  expiring_reminders: number;
  waitlist_checkins: number;
  tour_reminders: number;
}

const WAITLIST = '/api/v1/waitlist';

export const waitlistService = {
  async list(): Promise<WaitlistGroup[]> {
    return (await api.get(`${WAITLIST}/`)).data;
  },
  async offers(status?: OfferStatus): Promise<Offer[]> {
    return (await api.get(`${WAITLIST}/offers`, { params: status ? { status } : {} })).data;
  },
  async makeOffer(data: OfferInput): Promise<Offer> {
    return (await api.post(`${WAITLIST}/offers`, data)).data;
  },
  async respond(id: string, action: 'accept' | 'decline', keep_on_waitlist = true, note?: string): Promise<Offer> {
    return (await api.post(`${WAITLIST}/offers/${id}/respond`, { action, keep_on_waitlist, note })).data;
  },
  async withdraw(id: string, reason: string): Promise<Offer> {
    return (await api.post(`${WAITLIST}/offers/${id}/withdraw`, { reason })).data;
  },
  async runDaily(): Promise<DailyJobResult> {
    return (await api.post(`${WAITLIST}/run-daily`)).data;
  },
};

// Parent status page (public, reached by the secret link in emails)

export interface WaitlistStatus {
  center_name: string;
  center_phone: string;
  parent_first_name: string;
  stage: Stage;
  stage_label: string;
  children: { first_name: string; age_group_name?: string | null; position?: number | null; waitlist_size?: number | null }[];
  offer?: {
    child_first_name: string;
    age_group_name: string;
    start_date: string;
    expires_at: string;
    expires_label: string;
    status: OfferStatus;
  } | null;
  interest_confirmed_at?: string | null;
  can_confirm: boolean;
  can_withdraw: boolean;
}

export const waitlistStatusService = {
  async get(token: string): Promise<WaitlistStatus> {
    return (await api.get(`${PUBLIC}/waitlist-status/${encodeURIComponent(token)}`)).data;
  },
  async answer(token: string, action: 'accept' | 'decline', keep_on_waitlist = true): Promise<WaitlistStatus> {
    return (await api.post(`${PUBLIC}/waitlist-status/${encodeURIComponent(token)}/offer`, { action, keep_on_waitlist })).data;
  },
  async confirm(token: string): Promise<WaitlistStatus> {
    return (await api.post(`${PUBLIC}/waitlist-status/${encodeURIComponent(token)}/confirm`)).data;
  },
  async withdraw(token: string, reason?: string): Promise<WaitlistStatus> {
    return (await api.post(`${PUBLIC}/waitlist-status/${encodeURIComponent(token)}/withdraw`, { reason })).data;
  },
};
