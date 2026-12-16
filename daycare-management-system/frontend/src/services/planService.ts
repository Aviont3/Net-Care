import api from './api';

/** The provider's own Net Care plan (#99). Admin only. */
const P = '/api/v1/plan';

export type PlanId = 'home' | 'center' | 'founding';
export type PlanInterval = 'month' | 'year';

export interface PlanOption {
  plan: PlanId;
  interval: PlanInterval;
  name: string;
  price: number;
  included_children: number;
  extra_child_price: number | null;
  estimated_total: number;
  warning: string | null;
  current: boolean;
}

export interface PlanBanner {
  tone: 'info' | 'warning';
  text: string;
}

export interface PlanStatus {
  enabled: boolean;
  status?: 'trialing' | 'trial_ended' | 'active' | 'past_due' | 'unpaid' | 'canceled' | 'incomplete';
  has_plan?: boolean;
  plan?: PlanId | null;
  plan_name?: string | null;
  interval?: PlanInterval | null;
  trial_ends_at?: string;
  trial_days_left?: number | null;
  current_period_end?: string | null;
  cancel_at_period_end?: boolean;
  children_enrolled?: number;
  warning?: string | null;
  banner?: PlanBanner | null;
  founding?: { enabled: boolean; spots: number; spots_left: number | null; monthly: number };
  options?: PlanOption[];
  trial_days?: number;
}

export interface PlanInvoice {
  id: string;
  number: string | null;
  date: string | null;
  amount: number;
  amount_paid: number;
  status: string | null;
  url: string | null;
  pdf: string | null;
}

export const planService = {
  async status(): Promise<PlanStatus> {
    return (await api.get<PlanStatus>(P)).data;
  },
  async checkout(plan: PlanId, interval: PlanInterval): Promise<{ url: string }> {
    return (await api.post<{ url: string }>(`${P}/checkout`, { plan, interval })).data;
  },
  async change(plan: PlanId, interval: PlanInterval): Promise<PlanStatus> {
    return (await api.post<PlanStatus>(`${P}/change`, { plan, interval })).data;
  },
  async cancel(): Promise<PlanStatus> {
    return (await api.post<PlanStatus>(`${P}/cancel`)).data;
  },
  async resume(): Promise<PlanStatus> {
    return (await api.post<PlanStatus>(`${P}/resume`)).data;
  },
  async portal(): Promise<{ url: string }> {
    return (await api.post<{ url: string }>(`${P}/portal`)).data;
  },
  async invoices(): Promise<PlanInvoice[]> {
    return (await api.get<{ invoices: PlanInvoice[] }>(`${P}/invoices`)).data.invoices;
  },
};
