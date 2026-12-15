import api from './api';

export interface CheckinCode {
  parent_id: string;
  parent_name: string;
  code: string;
  qr_payload: string;
}

export interface FamilyChild {
  id: string;
  first_name: string;
  last_name: string;
  status: 'not_checked_in' | 'checked_in' | 'checked_out';
  attendance_id?: string | null;
  /** Custody-first checks (#26). */
  pickup_allowed?: boolean;
  access_level?: 'full' | 'joint' | 'restricted' | 'revoked';
  alert?: string | null;
}

export interface ScannedFamily {
  parent_id: string;
  parent_name: string;
  children: FamilyChild[];
}

export const checkinCodeService = {
  async getMine() {
    const r = await api.get<CheckinCode>('/api/v1/checkin-codes/me');
    return r.data;
  },
  async scan(code: string) {
    const r = await api.post<ScannedFamily>('/api/v1/checkin-codes/scan', { code });
    return r.data;
  },
  async rotate(parentId: string) {
    const r = await api.post<CheckinCode>(`/api/v1/checkin-codes/parents/${parentId}/rotate`);
    return r.data;
  },
};
