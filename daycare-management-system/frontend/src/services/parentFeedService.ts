import api from './api';

/** Staff shown to parents: first name and role only (#30). */
export interface Caregiver {
  first_name: string;
  role_title: string;
}

export interface ParentActivity {
  id: string;
  activity_date: string;
  activity_time: string | null;
  activity_type: string;
  meal_type: string | null;
  activity_name: string;
  description: string | null;
  notes: string | null;
  mood: string | null;
  duration_minutes: number | null;
  /** Watermarked, 15-minute signed link (#28). */
  photo_url: string | null;
  logged_by: Caregiver | null;
}

export interface ParentIncident {
  id: string;
  incident_date: string;
  incident_time: string | null;
  incident_type: string;
  description: string;
  circumstances: string;
  injury_description: string | null;
  body_part_affected: string | null;
  action_taken: string;
  parent_notified_at: string | null;
  reported_by: Caregiver | null;
  other_children_mentioned: boolean;
}

export const parentFeedService = {
  async activities(childId: string) {
    const r = await api.get<ParentActivity[]>(`/api/v1/parent/children/${childId}/activities`);
    return r.data;
  },
  async incidents(childId: string) {
    const r = await api.get<ParentIncident[]>(`/api/v1/parent/children/${childId}/incidents`);
    return r.data;
  },
  async caregivers() {
    const r = await api.get<{ statement: string; caregivers: Caregiver[] }>('/api/v1/parent/caregivers');
    return r.data;
  },
};
