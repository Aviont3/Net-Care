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

export type PaymentMethod = 'cash' | 'check' | 'money_order' | 'other';

export interface Payment {
  id: string;
  invoice_id: string;
  parent_id: string;
  receipt_number: string;
  amount: string;
  method: PaymentMethod;
  paid_on: string;
  reference?: string | null;
  notes?: string | null;
  is_void: boolean;
  void_reason?: string | null;
  created_at: string;
}

export interface Receipt {
  receipt_number: string;
  family_name: string;
  invoice_number: string;
  period_start: string;
  period_end: string;
  amount: string;
  method: PaymentMethod;
  reference?: string | null;
  paid_on: string;
  is_void: boolean;
  invoice_total: string;
  total_paid_to_date: string;
  balance_remaining: string;
  recorded_by?: string | null;
}

export interface FamilyBalance {
  parent_id: string;
  family: string;
  balance_due: string;
  open_invoices: number;
  oldest_due_date: string;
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
  payments: Payment[];
}

export interface GenerateSummary {
  period_start: string;
  period_end: string;
  dry_run: boolean;
  created: { family: string; parent_id: string; line_count: number; discount?: string; subsidy?: string; total: string; invoice_id?: string | null; invoice_number?: string | null }[];
  skipped_existing: { family: string; invoice_number: string }[];
  children_without_parent: string[];
  total_billed: string;
}

export interface BillingSettings {
  late_fee_enabled: boolean;
  late_fee_amount: string;
  late_fee_grace_days: number;
  sibling_discount_enabled: boolean;
  sibling_discount_percent: string;
  auto_invoice_enabled: boolean;
  invoice_day: number;
  invoice_due_days: number;
  last_run_at?: string | null;
  last_run_note?: string | null;
}

export interface BillingRunSummary {
  run_date: string;
  dry_run: boolean;
  invoices_ran: boolean;
  invoice_note: string;
  period_start?: string | null;
  period_end?: string | null;
  due_date?: string | null;
  invoices_created: number;
  families_skipped: number;
  total_billed: string;
  late_fees_ran: boolean;
  late_fees_added: number;
  late_fee_total: string;
}

export interface LateFeeSummary {
  as_of: string;
  dry_run: boolean;
  enabled: boolean;
  fee_amount: string;
  charged: { invoice_id: string; invoice_number: string; family: string; balance_before: string }[];
  total_fees: string;
}

export interface Subsidy {
  id: string;
  child_id: string;
  child_name?: string | null;
  program_name: string;
  payer?: string | null;
  authorization_number?: string | null;
  amount: string;
  frequency: Frequency;
  start_date: string;
  end_date?: string | null;
  is_active: boolean;
  notes?: string | null;
  created_at: string;
}

export interface SubsidyCreate {
  child_id: string;
  program_name: string;
  payer?: string | null;
  authorization_number?: string | null;
  amount: string;
  frequency: Frequency;
  start_date: string;
  end_date?: string | null;
}

export interface SubsidySummary {
  period_start: string;
  period_end: string;
  programs: { program_name: string; payer?: string | null; child_count: number; expected_amount: string }[];
  total_expected: string;
  ending_soon: { subsidy_id: string; child_name: string; program_name: string; end_date: string; days_left: number }[];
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

  async recordPayment(invoiceId: string, payment: { amount: string; method: PaymentMethod; paid_on?: string; reference?: string; notes?: string }): Promise<Payment> {
    const { data } = await api.post<Payment>(`${BASE}/invoices/${invoiceId}/payments`, {
      ...payment,
      paid_on: payment.paid_on || undefined,
      reference: payment.reference || undefined,
      notes: payment.notes || undefined,
    });
    return data;
  },

  async voidPayment(id: string, reason?: string): Promise<Payment> {
    const { data } = await api.post<Payment>(`${BASE}/payments/${id}/void`, { reason: reason || undefined });
    return data;
  },

  async getReceipt(paymentId: string): Promise<Receipt> {
    const { data } = await api.get<Receipt>(`${BASE}/payments/${paymentId}/receipt`);
    return data;
  },

  async listBalances(): Promise<FamilyBalance[]> {
    const { data } = await api.get<FamilyBalance[]>(`${BASE}/balances`);
    return data;
  },

  async listSubsidies(): Promise<Subsidy[]> {
    const { data } = await api.get<Subsidy[]>(`${BASE}/subsidies`);
    return data;
  },

  async createSubsidy(subsidy: SubsidyCreate): Promise<Subsidy> {
    const { data } = await api.post<Subsidy>(`${BASE}/subsidies`, subsidy);
    return data;
  },

  async updateSubsidy(id: string, changes: Partial<Omit<SubsidyCreate, 'child_id'>>): Promise<Subsidy> {
    const { data } = await api.put<Subsidy>(`${BASE}/subsidies/${id}`, changes);
    return data;
  },

  async endSubsidy(id: string): Promise<Subsidy> {
    const { data } = await api.delete<Subsidy>(`${BASE}/subsidies/${id}`);
    return data;
  },

  async subsidySummary(year: number, month: number): Promise<SubsidySummary> {
    const { data } = await api.get<SubsidySummary>(`${BASE}/subsidies/summary`, { params: { year, month } });
    return data;
  },

  async getSettings(): Promise<BillingSettings> {
    const { data } = await api.get<BillingSettings>(`${BASE}/settings`);
    return data;
  },

  async updateSettings(changes: Partial<BillingSettings>): Promise<BillingSettings> {
    const { data } = await api.put<BillingSettings>(`${BASE}/settings`, changes);
    return data;
  },

  async runBilling(dryRun: boolean): Promise<BillingRunSummary> {
    const { data } = await api.post<BillingRunSummary>(`${BASE}/run`, { dry_run: dryRun });
    return data;
  },

  async applyLateFees(dryRun: boolean): Promise<LateFeeSummary> {
    const { data } = await api.post<LateFeeSummary>(`${BASE}/invoices/late-fees`, { dry_run: dryRun });
    return data;
  },

  async waiveLateFee(invoiceId: string): Promise<Invoice> {
    const { data } = await api.delete<Invoice>(`${BASE}/invoices/${invoiceId}/late-fee`);
    return data;
  },

  async voidInvoice(id: string, reason?: string): Promise<Invoice> {
    const { data } = await api.post<Invoice>(`${BASE}/invoices/${id}/void`, { reason: reason || undefined });
    return data;
  },
};
