import api from './api';

export interface StaffAccount {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  role: 'admin' | 'staff';
  is_active: boolean;
}

/** A link that lets one person choose a password. `path` is relative to this app. */
export interface AccountLink {
  path: string;
  expires_at: string;
  emailed: boolean;
  kind: 'setup' | 'reset' | 'invite';
  account?: StaffAccount;
}

export const accountService = {
  // Anyone
  async forgotPassword(email: string): Promise<{ email_enabled: boolean }> {
    return (await api.post('/api/v1/auth/forgot-password', { email })).data;
  },
  async resetPassword(token: string, password: string): Promise<void> {
    await api.post('/api/v1/auth/reset-password', { token, password });
  },
  /** Opens a parent portal account. Returns the email to sign in with. */
  async activateParent(inviteCode: string, password: string): Promise<{ email: string }> {
    return (await api.post('/api/v1/auth/parent/activate', { invite_code: inviteCode, password })).data;
  },

  // Admins
  async listStaff(): Promise<StaffAccount[]> {
    return (await api.get('/api/v1/accounts/staff')).data;
  },
  async addStaff(data: Pick<StaffAccount, 'email' | 'first_name' | 'last_name' | 'role'>): Promise<AccountLink> {
    return (await api.post('/api/v1/accounts/staff', data)).data;
  },
  async setStaffActive(id: string, isActive: boolean): Promise<StaffAccount> {
    return (await api.patch(`/api/v1/accounts/staff/${id}`, { is_active: isActive })).data;
  },
  async staffResetLink(id: string): Promise<AccountLink> {
    return (await api.post(`/api/v1/accounts/staff/${id}/reset-link`)).data;
  },
  /** An invite for a parent with no account, or a password reset for one who has. */
  async parentLink(parentId: string): Promise<AccountLink> {
    return (await api.post(`/api/v1/accounts/parents/${parentId}/link`)).data;
  },
};
