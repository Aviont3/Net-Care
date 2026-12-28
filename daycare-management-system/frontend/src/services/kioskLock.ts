import api from './api';

/**
 * While a tablet is in kiosk mode, the staff pages stay closed until the
 * signed-in person types their password. This keeps families at the front desk
 * out of the staff app; it is not a substitute for the tablet's own app lock.
 */
const KEY = 'netcare:kiosk';

export const kioskLock = {
  on: () => localStorage.setItem(KEY, '1'),
  off: () => localStorage.removeItem(KEY),
  isOn: () => localStorage.getItem(KEY) === '1',
  /** Resolves when the password is right; rejects with the API error if not. */
  async unlock(password: string): Promise<void> {
    await api.post('/api/v1/auth/verify-password', { password });
    kioskLock.off();
  },
};
