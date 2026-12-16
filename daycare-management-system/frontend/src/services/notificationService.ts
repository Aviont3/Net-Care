import { apiRequest } from './api';

/**
 * Push notifications (#38). Web Push through the app's service worker
 * (public/sw.js): no app store app needed. On iPhone and iPad, Apple only
 * allows web push for apps added to the Home Screen (iOS 16.4+).
 */

export type Audience = 'parent' | 'staff';

export interface NotificationStatus {
  enabled: boolean;          // server has VAPID keys
  public_key: string | null;
  devices: number;
  preferences: Record<string, boolean>;
  categories: { key: string; label: string }[];
}

const base = (who: Audience) => (who === 'parent' ? '/api/v1/parent/notifications' : '/api/v1/notifications');

export type DeviceSupport =
  | 'supported'
  | 'ios_needs_home_screen' // iPhone/iPad in Safari: add to Home Screen first
  | 'no_service_worker'     // dev build or the worker hasn't registered
  | 'unsupported';          // browser has no Push API

export function isIOS(): boolean {
  const ua = navigator.userAgent;
  return /iPad|iPhone|iPod/.test(ua) || (ua.includes('Macintosh') && navigator.maxTouchPoints > 1);
}

export function isStandalone(): boolean {
  return window.matchMedia?.('(display-mode: standalone)').matches || (navigator as unknown as { standalone?: boolean }).standalone === true;
}

export async function deviceSupport(): Promise<DeviceSupport> {
  if (isIOS() && !isStandalone()) return 'ios_needs_home_screen';
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return 'unsupported';
  const reg = await navigator.serviceWorker.getRegistration();
  return reg ? 'supported' : 'no_service_worker';
}

function keyToBytes(base64url: string): ArrayBuffer {
  const padded = (base64url + '='.repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(padded);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out.buffer;
}

async function currentSubscription(): Promise<PushSubscription | null> {
  if (!('serviceWorker' in navigator)) return null;
  const reg = await navigator.serviceWorker.getRegistration();
  return reg ? reg.pushManager.getSubscription() : null;
}

export const notificationService = {
  status: (who: Audience) => apiRequest<NotificationStatus>({ method: 'GET', url: base(who) }),

  savePreferences: (who: Audience, prefs: Record<string, boolean>) =>
    apiRequest<NotificationStatus>({ method: 'PUT', url: `${base(who)}/preferences`, data: prefs }),

  test: (who: Audience) => apiRequest<{ devices: number }>({ method: 'POST', url: `${base(who)}/test` }),

  /** Is this browser subscribed right now? */
  async isSubscribedHere(): Promise<boolean> {
    return !!(await currentSubscription());
  },

  /** Ask permission, subscribe this device, and register it with the server. */
  async turnOn(who: Audience, publicKey: string): Promise<NotificationStatus> {
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') throw new Error('permission_denied');
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) {
      sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyToBytes(publicKey) });
    }
    const json = sub.toJSON();
    return apiRequest<NotificationStatus>({
      method: 'POST',
      url: `${base(who)}/subscriptions`,
      data: { endpoint: json.endpoint, keys: json.keys },
    });
  },

  /** Re-register this device's existing subscription for the signed-in person. */
  async resync(who: Audience): Promise<NotificationStatus | null> {
    const sub = await currentSubscription();
    if (!sub) return null;
    const json = sub.toJSON();
    return apiRequest<NotificationStatus>({
      method: 'POST',
      url: `${base(who)}/subscriptions`,
      data: { endpoint: json.endpoint, keys: json.keys },
    });
  },

  /** Stop pushes to this device. */
  async turnOff(who: Audience): Promise<NotificationStatus | null> {
    const sub = await currentSubscription();
    if (!sub) return null;
    const endpoint = sub.endpoint;
    await sub.unsubscribe().catch(() => false);
    return apiRequest<NotificationStatus>({ method: 'POST', url: `${base(who)}/subscriptions/remove`, data: { endpoint } });
  },

  /**
   * On sign-out: forget this device so the next person to use it doesn't get
   * this family's notifications. Never blocks sign-out for long.
   */
  async forgetDevice(role: string | undefined): Promise<void> {
    try {
      const sub = await currentSubscription();
      if (!sub) return;
      const who: Audience = role === 'parent' ? 'parent' : 'staff';
      const endpoint = sub.endpoint;
      await Promise.race([
        apiRequest({ method: 'POST', url: `${base(who)}/subscriptions/remove`, data: { endpoint } }).catch(() => {}),
        new Promise(r => setTimeout(r, 1500)),
      ]);
      await sub.unsubscribe().catch(() => false);
    } catch {
      /* sign-out must always work */
    }
  },
};
