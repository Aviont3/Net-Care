import api from './api';

const BASE = '/api/v1/report-center';

export interface ReportListItem {
  key: string;
  title: string;
  admin_only: boolean;
}

export interface ReportColumn {
  key: string;
  label: string;
}

export interface ReportTable {
  key: string;
  title: string;
  columns: ReportColumn[];
  rows: Record<string, string | number>[];
}

export interface Report {
  key: string;
  title: string;
  start: string;
  end: string;
  summary: { label: string; value: string | number }[];
  tables: ReportTable[];
}

export const reportCenterService = {
  async list() {
    const r = await api.get<ReportListItem[]>(`${BASE}/`);
    return r.data;
  },
  async get(key: string, start: string, end: string) {
    const r = await api.get<Report>(`${BASE}/${key}`, { params: { start, end } });
    return r.data;
  },
  /** Downloads one table of a report as CSV through the authenticated client. */
  async downloadCsv(key: string, table: string, start: string, end: string) {
    const r = await api.get<Blob>(`${BASE}/${key}`, {
      params: { start, end, format: 'csv', table },
      responseType: 'blob',
    });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${key}_${table}_${start}_${end}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
