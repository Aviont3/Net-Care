import api from './api';

export interface MealBreakdownItem {
  meal_type: string;
  total_served: number;
  free_meals: number;
  reduced_meals: number;
  paid_meals: number;
  meal_amount: number;
  ciu_amount: number;
  subtotal: number;
}

export interface ClaimFields {
  claim_month: number;
  claim_year: number;
  operating_days: number;
  total_attendance: number;
  breakfast_count: number;
  lunch_count: number;
  supper_count: number;
  snack_count: number;
  free_enrolled: number;
  reduced_enrolled: number;
  paid_enrolled: number;
  total_reimbursement: number;
}

export interface ClaimCalculation extends ClaimFields {
  breakdown: MealBreakdownItem[];
}

export interface Claim extends Omit<ClaimFields, 'total_reimbursement'> {
  id: string;
  total_reimbursement: number | string | null;
  status: 'draft' | 'submitted' | 'approved';
  submitted_at?: string | null;
  notes?: string | null;
  created_at: string;
}

export interface ReconciliationResult {
  days_checked: number;
  all_valid: boolean;
  results: { date: string; meal_count: number; attendance_count: number; valid: boolean }[];
}

export interface ReadinessCheck {
  key: string;
  label: string;
  status: 'pass' | 'warn' | 'fail';
  detail: string;
  count: number;
  items: Record<string, string | number>[];
}

export interface ClaimReadiness {
  claim_year: number;
  claim_month: number;
  month_in_progress: boolean;
  ready: boolean;
  failing: number;
  warnings: number;
  claim_status: string | null;
  estimated_reimbursement: number;
  claimable_meals: number;
  checks: ReadinessCheck[];
}

const BASE = '/api/v1/cacfp/claims';

export const cacfpService = {
  async calculate(year: number, month: number) {
    const r = await api.get<ClaimCalculation>(`${BASE}/calculate`, { params: { year, month } });
    return r.data;
  },
  async saveDraft(data: ClaimFields & { notes?: string }) {
    const r = await api.post<Claim>(`${BASE}/`, data);
    return r.data;
  },
  async listClaims(year?: number) {
    const r = await api.get<Claim[]>(`${BASE}/`, { params: year ? { year } : undefined });
    return r.data;
  },
  async submit(claimId: string) {
    const r = await api.patch<Claim>(`${BASE}/${claimId}/submit`);
    return r.data;
  },
  async reconcile(year: number, month: number) {
    const r = await api.get<ReconciliationResult>(`${BASE}/reconciliation`, { params: { year, month } });
    return r.data;
  },
  async readiness(year: number, month: number) {
    const r = await api.get<ClaimReadiness>(`${BASE}/readiness`, { params: { year, month } });
    return r.data;
  },
  /** Downloads the WINS CSV through the authenticated client and saves it. */
  async downloadCsv(year: number, month: number) {
    const r = await api.get<Blob>(`${BASE}/export/csv`, { params: { year, month }, responseType: 'blob' });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = `CACFP_Claim_${year}_${String(month).padStart(2, '0')}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
