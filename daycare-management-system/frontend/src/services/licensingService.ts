import api from './api';

export interface LicensingCheck {
  key: string;
  label: string;
  status: 'pass' | 'warn' | 'fail';
  detail: string;
  count: number;
  items: Record<string, string>[];
}

export interface LicensingSection {
  key: string;
  title: string;
  summary: string;
  status: 'pass' | 'warn' | 'fail';
  checks: LicensingCheck[];
}

export interface LicensingReport {
  generated_on: string;
  ready: boolean;
  failing: number;
  warnings: number;
  sections: LicensingSection[];
}

export const licensingService = {
  async visitReport() {
    const r = await api.get<LicensingReport>('/api/v1/licensing/visit-report');
    return r.data;
  },
};
