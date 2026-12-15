import api from './api';

const B = '/api/v1/billing';
const P = '/api/v1/parent/billing';

export type Money = string | number;

export interface LineItem {
  id: string;
  child_id?: string | null;
  item_type: 'tuition' | 'fee' | 'discount' | 'subsidy' | 'late_fee' | 'credit';
  description: string;
  service_date?: string | null;
  quantity: number;
  unit_amount: Money;
  amount: Money;
}

export interface Payment {
  id: string;
  invoice_id: string;
  invoice_number?: string | null;
  parent_id: string;
  family_name?: string | null;
  amount: Money;
  method: 'cash' | 'check' | 'card' | 'ach' | 'other';
  status: 'pending' | 'succeeded' | 'failed' | 'void';
  source: 'manual' | 'stripe';
  paid_on: string;
  reference?: string | null;
  notes?: string | null;
  created_at: string;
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
  status: 'open' | 'paid' | 'void';
  subtotal: Money;
  total: Money;
  amount_paid: Money;
  balance_due: Money;
  notes?: string | null;
  sent_at?: string | null;
  created_at: string;
  line_items: LineItem[];
  payments: Payment[];
}

export interface TuitionPlan {
  id: string;
  child_id: string;
  child_name?: string | null;
  name: string;
  amount: Money;
  frequency: 'weekly' | 'biweekly' | 'monthly';
  start_date: string;
  end_date?: string | null;
  is_active: boolean;
  notes?: string | null;
}

export interface Subsidy {
  id: string;
  child_id: string;
  child_name?: string | null;
  agency_name: string;
  case_number?: string | null;
  amount_type: 'fixed' | 'percent';
  amount: Money;
  start_date: string;
  end_date?: string | null;
  is_active: boolean;
  notes?: string | null;
}

export interface BillingSettings {
  invoice_due_days: number;
  late_fee_enabled: boolean;
  late_fee_type: 'flat' | 'percent';
  late_fee_amount: Money;
  late_fee_grace_days: number;
  sibling_discount_enabled: boolean;
  sibling_discount_type: 'percent' | 'flat';
  sibling_discount_amount: Money;
  auto_generate_enabled: boolean;
  auto_generate_day: number;
  auto_send_invoices: boolean;
  last_scheduled_run?: string | null;
  online_payments_configured: boolean;
  scheduler_running: boolean;
  email_backend: string;
}

export interface BillingSummary {
  outstanding: Money;
  open_count: number;
  overdue_amount: Money;
  overdue_count: number;
  collected_this_month: Money;
  pending_amount: Money;
  online_payments_configured: boolean;
}

export interface GenerateSummary {
  period_start: string;
  period_end: string;
  dry_run: boolean;
  created: { family: string; parent_id: string; line_count: number; total: Money; invoice_id?: string; invoice_number?: string }[];
  skipped_existing: { family: string; invoice_number: string }[];
  children_without_parent: string[];
  total_billed: Money;
  emails_sent: number;
}

export interface SubsidyReportAgency {
  agency_name: string;
  total: Money;
  lines: { invoice_number: string; description: string; amount: Money }[];
}

export const money = (v: Money | null | undefined) =>
  `$${Number(v ?? 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** "2026-12-05" -> "Dec 5, 2026" without time-zone drift. */
export const fmtDate = (d?: string | null) => {
  if (!d) return '';
  const [y, m, day] = d.slice(0, 10).split('-').map(Number);
  return new Date(y, m - 1, day).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};

export const METHOD_LABEL: Record<string, string> = {
  cash: 'Cash', check: 'Check', card: 'Card', ach: 'Bank (ACH)', other: 'Other',
};

export const billingService = {
  summary: () => api.get<BillingSummary>(`${B}/summary`).then(r => r.data),
  listInvoices: (params: { status?: string; parent_id?: string } = {}) =>
    api.get<Invoice[]>(`${B}/invoices`, { params }).then(r => r.data),
  getInvoice: (id: string) => api.get<Invoice>(`${B}/invoices/${id}`).then(r => r.data),
  generate: (body: { year: number; month: number; dry_run?: boolean; send?: boolean; due_date?: string }) =>
    api.post<GenerateSummary>(`${B}/invoices/generate`, body).then(r => r.data),
  voidInvoice: (id: string, reason?: string) =>
    api.post<Invoice>(`${B}/invoices/${id}/void`, { reason }).then(r => r.data),
  sendInvoice: (id: string) =>
    api.post<{ status: string; error?: string }>(`${B}/invoices/${id}/send`).then(r => r.data),
  waiveLateFee: (id: string) => api.post<Invoice>(`${B}/invoices/${id}/waive-late-fee`).then(r => r.data),
  sendUnsent: () =>
    api.post<{ sent: number; skipped: number; failed: number }>(`${B}/invoices/send-unsent`).then(r => r.data),
  addLineItem: (id: string, body: { item_type: 'fee' | 'discount' | 'credit'; description: string; amount: string }) =>
    api.post<Invoice>(`${B}/invoices/${id}/line-items`, body).then(r => r.data),
  recordPayment: (id: string, body: { amount: string; method: string; paid_on?: string; reference?: string; send_receipt?: boolean }) =>
    api.post<Invoice>(`${B}/invoices/${id}/payments`, body).then(r => r.data),
  listPayments: (params: { parent_id?: string; status?: string } = {}) =>
    api.get<Payment[]>(`${B}/payments`, { params }).then(r => r.data),
  voidPayment: (id: string, reason?: string) =>
    api.post<Payment>(`${B}/payments/${id}/void`, { reason }).then(r => r.data),
  applyLateFees: (dry_run = false) =>
    api.post<{ applied: { invoice_number: string; fee: Money }[]; total_fees: Money; enabled: boolean }>(
      `${B}/late-fees/apply`, { dry_run }).then(r => r.data),

  listPlans: (activeOnly = true) =>
    api.get<TuitionPlan[]>(`${B}/plans`, { params: { active_only: activeOnly } }).then(r => r.data),
  createPlan: (body: { child_id: string; name: string; amount: string; frequency: string; start_date: string; end_date?: string }) =>
    api.post<TuitionPlan>(`${B}/plans`, body).then(r => r.data),
  endPlan: (id: string) => api.delete<TuitionPlan>(`${B}/plans/${id}`).then(r => r.data),

  listSubsidies: () => api.get<Subsidy[]>(`${B}/subsidies`).then(r => r.data),
  createSubsidy: (body: { child_id: string; agency_name: string; case_number?: string; amount_type: string; amount: string; start_date: string; end_date?: string }) =>
    api.post<Subsidy>(`${B}/subsidies`, body).then(r => r.data),
  endSubsidy: (id: string) => api.delete<Subsidy>(`${B}/subsidies/${id}`).then(r => r.data),
  subsidyReport: (year: number, month: number) =>
    api.get<SubsidyReportAgency[]>(`${B}/subsidies/report`, { params: { year, month } }).then(r => r.data),

  getSettings: () => api.get<BillingSettings>(`${B}/settings`).then(r => r.data),
  updateSettings: (body: Partial<BillingSettings>) =>
    api.put<BillingSettings>(`${B}/settings`, body).then(r => r.data),
};

export const parentBillingService = {
  config: () => api.get<{ online_payments: boolean; payment_methods: string[] }>(`${P}/config`).then(r => r.data),
  invoices: () => api.get<Invoice[]>(`${P}/invoices`).then(r => r.data),
  payments: () => api.get<Payment[]>(`${P}/payments`).then(r => r.data),
  checkout: (invoiceId: string) =>
    api.post<{ url: string; amount: Money }>(`${P}/invoices/${invoiceId}/checkout`).then(r => r.data),
};
