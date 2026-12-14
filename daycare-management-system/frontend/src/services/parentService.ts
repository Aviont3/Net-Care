import api from './api';

export interface ParentChild {
  id: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
  photo_url?: string;
  today_mood?: string;
  today_checked_in: boolean;
  today_checked_out: boolean;
}

export interface ChildReport {
  id: string;
  report_date: string;
  ai_generated_summary?: string;
  overall_mood?: string;
  custom_notes?: string;
  activities_summary?: Record<string, unknown>;
}

export interface ChildAttendanceRecord {
  id: string;
  attendance_date: string;
  check_in_time?: string;
  check_out_time?: string;
}

export interface ParentInvoiceLine {
  item_type: string;
  description: string;
  service_date?: string | null;
  amount: string;
}

export interface ParentPayment {
  id: string;
  receipt_number: string;
  amount: string;
  method: string;
  paid_on: string;
  reference?: string | null;
}

export interface ParentInvoice {
  id: string;
  invoice_number: string;
  period_start: string;
  period_end: string;
  issue_date: string;
  due_date: string;
  status: 'open' | 'paid' | 'void';
  total: string;
  amount_paid: string;
  balance_due: string;
  line_items: ParentInvoiceLine[];
  payments: ParentPayment[];
}

export interface ParentBillingOverview {
  balance_due: string;
  open_invoice_count: number;
  next_due_date?: string | null;
  overdue: boolean;
  invoices: ParentInvoice[];
}

export interface ParentReceipt {
  receipt_number: string;
  family_name: string;
  invoice_number: string;
  period_start: string;
  period_end: string;
  amount: string;
  method: string;
  reference?: string | null;
  paid_on: string;
  invoice_total: string;
  total_paid_to_date: string;
  balance_remaining: string;
}

export const parentService = {
  async getMyChildren() {
    const r = await api.get<ParentChild[]>('/api/v1/parent/children');
    return r.data;
  },
  async getChildReports(childId: string) {
    const r = await api.get<ChildReport[]>(`/api/v1/parent/children/${childId}/reports`);
    return r.data;
  },
  async getChildAttendance(childId: string) {
    const r = await api.get<ChildAttendanceRecord[]>(`/api/v1/parent/children/${childId}/attendance`);
    return r.data;
  },
  async getMyBilling() {
    const r = await api.get<ParentBillingOverview>('/api/v1/parent/billing');
    return r.data;
  },
  async getMyReceipt(paymentId: string) {
    const r = await api.get<ParentReceipt>(`/api/v1/parent/billing/payments/${paymentId}/receipt`);
    return r.data;
  },
};
