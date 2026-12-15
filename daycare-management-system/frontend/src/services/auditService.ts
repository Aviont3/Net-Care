import api from './api';

export interface AccessLogEntry {
  id: string;
  created_at: string;
  user_id: string | null;
  user_name: string | null;
  role: string | null;
  method: string;
  path: string;
  status_code: number;
  child_id: string | null;
  is_sensitive: boolean;
  ip_address: string | null;
}

export interface AccountSummary {
  user_id: string;
  user_name: string;
  requests: number;
  children: number;
  last_seen: string;
}

export interface AccessLogResponse {
  entries: AccessLogEntry[];
  accounts: AccountSummary[];
}

export interface ScanResult {
  alerts_created: number;
  alerts: string[];
  logs_purged: number;
}

export const auditService = {
  async accessLog(params: { days?: number; sensitive_only?: boolean; user_id?: string; limit?: number } = {}) {
    const r = await api.get<AccessLogResponse>('/api/v1/audit/access-log', { params });
    return r.data;
  },
  async scan() {
    const r = await api.post<ScanResult>('/api/v1/audit/access-log/scan');
    return r.data;
  },
  async signOutEverywhere(userId: string) {
    await api.post(`/api/v1/audit/users/${userId}/sign-out-everywhere`);
  },
};
