import api from './api';

export type AccessLevel = 'full' | 'joint' | 'restricted' | 'revoked';

export interface GuardianAccess {
  child_parent_id: string;
  parent_id: string;
  guardian_name: string;
  relationship_type: string;
  access_level: AccessLevel;
  has_custody: boolean;
  can_pickup: boolean;
  portal_access: boolean;
  pickup_allowed: boolean;
  alert: string | null;
  custody_notes?: string | null;
  court_order_reference?: string | null;
}

export interface CustodyChange {
  id: string;
  changed_at: string;
  changed_by: string;
  child_parent_id: string;
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  reason: string;
}

export const custodyService = {
  async forChild(childId: string) {
    const r = await api.get<{ child_id: string; guardians: GuardianAccess[] }>(`/api/v1/custody/children/${childId}`);
    return r.data.guardians;
  },
  async update(linkId: string, changes: Partial<GuardianAccess> & { reason: string }) {
    const r = await api.patch<{ changed: boolean; guardian: GuardianAccess }>(`/api/v1/custody/links/${linkId}`, changes);
    return r.data;
  },
  async history(childId: string) {
    const r = await api.get<CustodyChange[]>(`/api/v1/custody/children/${childId}/history`);
    return r.data;
  },
};
