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
    return (await api.get('/age-groups/capacity')).data;
  },
  async createAgeGroup(data: AgeGroupInput): Promise<AgeGroup> {
    return (await api.post('/age-groups/', data)).data;
  },
  async updateAgeGroup(id: string, data: Partial<AgeGroupInput> & { is_active?: boolean }): Promise<AgeGroup> {
    return (await api.put(`/age-groups/${id}`, data)).data;
  },
  async deactivateAgeGroup(id: string): Promise<void> {
    await api.delete(`/age-groups/${id}`);
  },
  async getTemplates(): Promise<EmailTemplate[]> {
    return (await api.get('/email-templates/')).data;
  },
  async updateTemplate(key: string, data: Partial<Pick<EmailTemplate, 'subject' | 'body' | 'is_active'>>): Promise<EmailTemplate> {
    return (await api.put(`/email-templates/${key}`, data)).data;
  },
  async resetTemplate(key: string): Promise<EmailTemplate> {
    return (await api.post(`/email-templates/${key}/reset`)).data;
  },
  async previewTemplate(key: string): Promise<{ subject: string; body: string }> {
    return (await api.get(`/email-templates/${key}/preview`)).data;
  },
  async sendTest(key: string, to_email: string): Promise<{ status: string; error?: string }> {
    return (await api.post(`/email-templates/${key}/test`, { to_email })).data;
  },
};

export function errorDetail(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
  return fallback;
}
