import api from './api';

export interface IncidentReport {
  id: string;
  child_id: string;
  incident_date: string;
  incident_time: string;
  incident_type: string;
  description: string;
  circumstances: string;
  injury_description?: string;
  body_part_affected?: string;
  action_taken: string;
  witnesses?: string;
  parent_notified: boolean;
  parent_notified_at?: string;
  parent_notification_method?: string;
  dcfs_notification_required: boolean;
  dcfs_notified_at?: string;
  reported_by: string;
  created_at: string;
}

export interface IncidentReportCreate {
  child_id: string;
  incident_date: string;
  incident_time: string;
  incident_type: string;
  description: string;
  circumstances: string;
  injury_description?: string;
  body_part_affected?: string;
  action_taken: string;
  witnesses?: string;
  parent_notified?: boolean;
  dcfs_notification_required?: boolean;
}

export interface IncidentTrends {
  by_month: Record<string, number>;
  by_weekday: Record<string, number>;
  by_time_of_day: Record<string, number>;
  by_body_part: Record<string, number>;
}

export interface IncidentStatistics {
  total_incidents: number;
  by_type: Record<string, number>;
  injuries: number;
  trends: IncidentTrends;
}

export interface IncidentExportParams {
  start_date?: string;
  end_date?: string;
  incident_type?: string;
}

export const incidentService = {
  async getIncidents(params?: { child_id?: string; incident_type?: string; start_date?: string; end_date?: string }) {
    const response = await api.get<IncidentReport[]>('/api/v1/incidents/', { params });
    return response.data;
  },
  async createIncident(data: IncidentReportCreate) {
    const response = await api.post<IncidentReport>('/api/v1/incidents/', data);
    return response.data;
  },
  async getStatistics(params?: { start_date?: string; end_date?: string }) {
    const response = await api.get<IncidentStatistics>('/api/v1/incidents/statistics/summary', { params });
    return response.data;
  },
  /** Downloads the inspection CSV through the authenticated API client. */
  async downloadInspectionCsv(params: IncidentExportParams) {
    const response = await api.get<Blob>('/api/v1/incidents/export/csv', { params, responseType: 'blob' });
    const disposition = String(response.headers['content-disposition'] ?? '');
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : 'Incident_Reports.csv';
    const url = URL.createObjectURL(response.data);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
  async markParentNotified(id: string, notification_method: string) {
    const response = await api.patch<IncidentReport>(`/api/v1/incidents/${id}/notify-parent`, null, {
      params: { notification_method },
    });
    return response.data;
  },
};
