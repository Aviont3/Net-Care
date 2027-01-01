import { apiRequest } from './api';

/** Pen strokes as [x, y] points, each 0 to 1 across the signature box. */
export type Strokes = [number, number][][];
export type SignatureInput = { strokes: Strokes } | { typed_name: string };
export type PassStatus = 'requested' | 'approved' | 'declined' | 'cancelled' | 'expired';
export type IdCheck = 'photo_id' | 'known';
export type LeftBy = 'car' | 'foot' | 'taxi' | 'other';

/** What a parent sees: one entry per signature, which may cover siblings. */
export interface ParentPass {
  id: string;
  status: PassStatus;
  children: { id: string; first_name: string }[];
  person_name: string;
  person_relationship: string | null;
  person_phone: string | null;
  note: string | null;
  start_date: string;
  end_date: string;
  signed_by: string | null;
  signed_by_me: boolean;
  pickup_code: string | null;
}

/** What the front desk sees: one entry per child. */
export interface DeskPass {
  id: string;
  status: PassStatus;
  child_id: string;
  child_name: string;
  attendance_id: string | null;
  checked_out: boolean;
  person_name: string;
  person_relationship: string | null;
  note: string | null;
  start_date: string;
  end_date: string;
  signed_by: string | null;
  signed_at: string | null;
  signature_strokes: Strokes | null;
}

export interface PickupRelease {
  date: string;
  time: string | null;
  person_name: string;
  id_check: IdCheck | null;
  left_by: LeftBy | null;
  pass_id: string | null;
  paper_note: string | null;
}

export interface PassInput {
  child_ids: string[];
  person_name: string;
  person_relationship?: string;
  person_phone?: string;
  note?: string;
  pickup_frequency?: 'regular' | 'occasional';
  start_date: string;
  end_date: string;
  signature: SignatureInput;
}

const MINE = '/api/v1/parent/pickup-passes';
const DESK = '/api/v1/pickup-passes';

export const pickupService = {
  // Parent portal
  mine: () => apiRequest<{ can_sign_for: string[]; passes: ParentPass[] }>({ method: 'GET', url: MINE }),
  create: (data: PassInput) => apiRequest<ParentPass>({ method: 'POST', url: MINE, data }),
  sign: (id: string, signature: SignatureInput) =>
    apiRequest<ParentPass>({ method: 'POST', url: `${MINE}/${id}/sign`, data: { signature } }),
  decline: (id: string) => apiRequest<ParentPass>({ method: 'POST', url: `${MINE}/${id}/decline` }),
  cancel: (id: string) => apiRequest<ParentPass>({ method: 'POST', url: `${MINE}/${id}/cancel` }),

  // Front desk
  guardians: (childId: string) => apiRequest<{ id: string; name: string }[]>({ method: 'GET', url: `${DESK}/guardians/${childId}` }),
  lookup: (code: string) => apiRequest<DeskPass[]>({ method: 'POST', url: `${DESK}/lookup`, data: { code } }),
  request: (childId: string, personName: string, relationship?: string) =>
    apiRequest<DeskPass & { parents_asked: string[] }>({ method: 'POST', url: `${DESK}/requests`, data: { child_id: childId, person_name: personName, person_relationship: relationship } }),
  get: (id: string) => apiRequest<DeskPass>({ method: 'GET', url: `${DESK}/${id}` }),
  record: (childId: string) =>
    apiRequest<{ passes: DeskPass[]; releases: PickupRelease[] }>({ method: 'GET', url: `${DESK}/child/${childId}` }),
};

export const ID_CHECKS: Record<IdCheck, string> = { photo_id: 'I checked their photo ID', known: 'I know this person' };
export const LEFT_BY: Record<LeftBy, string> = { car: 'Car', foot: 'On foot', taxi: 'Taxi or ride app', other: 'Other' };

/** The server's own words when it sent some, otherwise the fallback. */
export function apiMessage(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') return detail[0].msg.replace(/^Value error, /, '');
  return fallback;
}
