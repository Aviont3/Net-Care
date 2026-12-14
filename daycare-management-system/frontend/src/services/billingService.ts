import api from './api';

// Billing (#40): tuition plans and family invoices.
// The app's own records only; no payment provider is involved.

export type Frequency = 'weekly' | 'biweekly' | 'monthly';
export type InvoiceStatus = 'open' | 'paid' | 'void';

export interface TuitionPlan {
  id: string;
  child_id: string;
  child_name?: string | null;
  name: string;
  amount: string;
  frequency: Frequency;
  start_date: string;
  end_date?: string | null;
  is_active: boolean;
  notes?: string | null;
  created_at: string;
}

export interface TuitionPlanCreate {
  child_id: string;
  name?: string;
  amount: string;
  frequency: Frequency;
  start_date: string;
  end_date?: string | null;
  notes?: string | null;
}

export type TuitionPlanUpdate = Partial<Omit<TuitionPlanCreate, 'child_id'>> & { is_active?: boolean };

export interface InvoiceLineItem {
  id: string;
  child_id?: string | null;
  item_type: string;
  description: string;
  service_date?: string | null;
  quantity: number;
  unit_amount: string;
  amount: string;
}

export interface Invoice {
  id: string;
  parent_id: string;
  family_name?: string | null;
  invoice_number: string;
  period_start: string;
  period_end: string;
  issue_date: string;
  due_date: string;
  status: InvoiceStatus;
  subtotal: string;
  total: string;
  amount_paid: string;
  balance_due: string;
  notes?: string | null;
  created_at: string;
  line_items: InvoiceLineItem[];
}

export interface GenerateSummary {
  period_start: string;
  period_end: string;
  dry_run: boolean;
  created: { family: string; parent_id: string; line_count: number; total: string; invoice_id?: string | null; invoice_number?: string | null }[];
  skipped_existing: { family: string; invoice_number: string }[];
  children_without_parent: string[];
  total_billed: string;
}

const BASE = '/api/v1/billing';

export const billingService = {
  async listPlans(activeOnly = true): Promise<TuitionPlan[]> {
    const { data } = await api.get<TuitionPlan[]>(`${BASE}/plans`, { params: { active_only: activeOnly } });
    return data;
  },

  async createPlan(plan: TuitionPlanCreate): Promise<TuitionPlan> {
    const { data } = await api.post<TuitionPlan>(`${BASE}/plans`, plan);
    return data;
  },

  async updatePlan(id: string, changes: TuitionPlanUpdate): Promise<TuitionPlan> {
    const { data } = await api.put<TuitionPlan>(`${BASE}/plans/${id}`, changes);
    return data;
  },

  async endPlan(id: string): Promise<TuitionPlan> {
    const { data } = await api.delete<TuitionPlan>(`${BASE}/plans/${id}`);
    return data;
  },

  async generate(year: number, month: number, options: { dryRun?: boolean; dueDate?: string } = {}): Promise<GenerateSummary> {
    const { data } = await api.post<GenerateSummary>(`${BASE}/invoices/generate`, {
      year,
      month,
      dry_run: options.dryRun ?? false,
      due_date: options.dueDate || undefined,
    });
    return data;
  },

  async listInvoices(params: { status?: InvoiceStatus; period_start?: string } = {}): Promise<Invoice[]> {
    const { data } = await api.get<Invoice[]>(`${BASE}/invoices`, { params });
    return data;
  },

  async voidInvoice(id: string, reason?: string): Promise<Invoice> {
    const { data } = await api.post<Invoice>(`${BASE}/invoices/${id}/void`, { reason: reason || undefined });
    return data;
  },
};
