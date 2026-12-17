import React, { useEffect, useState } from 'react';
import {
  deviceSupport,
  isIOS,
  notificationService,
  type Audience,
  type DeviceSupport,
  type NotificationStatus,
} from '@/services/notificationService';

/**
 * Turn push notifications on for this device and pick which kinds (#38).
 * Hidden entirely when the server has no push keys yet.
 */
export const NotificationSettings: React.FC<{ audience: Audience; className?: string }> = ({ audience, className = '' }) => {
  const [status, setStatus] = useState<NotificationStatus | null>(null);
  const [support, setSupport] = useState<DeviceSupport | null>(null);
  const [onHere, setOnHere] = useState(false);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    notificationService.status(audience).then(setStatus).catch(() => setStatus(null));
    deviceSupport().then(setSupport).catch(() => setSupport('unsupported'));
    notificationService.isSubscribedHere().then(setOnHere).catch(() => setOnHere(false));
  }, [audience]);

  // Keep the server in step with this device (new keys, or a device that was
  // last used by someone else and wasn't signed out properly).
  useEffect(() => {
    if (status?.enabled && status.public_key && onHere && typeof Notification !== 'undefined' && Notification.permission === 'granted') {
      notificationService.resync(audience).then(s => s && setStatus(s)).catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status?.enabled, onHere, audience]);

  if (!status?.enabled || support === null) return null;

  const blocked = typeof Notification !== 'undefined' && Notification.permission === 'denied';

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setMessage(null);
    try { await fn(); } finally { setBusy(false); }
  };

  const turnOn = () => run(async () => {
    try {
      const s = await notificationService.turnOn(audience, status.public_key!);
      setStatus(s);
      setOnHere(true);
      setOpen(true);
      setMessage({ ok: true, text: 'Notifications are on for this device.' });
    } catch (e) {
      setMessage({
        ok: false,
        text: e instanceof Error && e.message === 'permission_denied'
          ? 'Notifications were not allowed. You can turn them on later in your browser or phone settings.'
          : 'Could not turn on notifications. Please try again.',
      });
    }
  });

  const turnOff = () => run(async () => {
    const s = await notificationService.turnOff(audience).catch(() => null);
    if (s) setStatus(s);
    setOnHere(false);
    setMessage({ ok: true, text: 'Notifications are off for this device.' });
  });

  const toggle = (key: string, value: boolean) => run(async () => {
    setStatus(s => s && { ...s, preferences: { ...s.preferences, [key]: value } });
    try {
      setStatus(await notificationService.savePreferences(audience, { [key]: value }));
    } catch {
      setMessage({ ok: false, text: 'Could not save. Please try again.' });
    }
  });

  const sendTest = () => run(async () => {
    try {
      await notificationService.test(audience);
      setMessage({ ok: true, text: 'Test sent. It should appear in a few seconds.' });
    } catch {
      setMessage({ ok: false, text: 'The test did not reach this device. Turn notifications off and on again.' });
    }
  });

  const card = audience === 'parent'
    ? 'bg-white rounded-2xl shadow-sm border border-gray-100 p-4 mb-4'
    : 'bg-white rounded-xl shadow-sm border border-gray-100 p-4';

  let body: React.ReactNode;
  if (support === 'ios_needs_home_screen') {
    body = (
      <div className="text-sm text-gray-600 space-y-1">
        <p>On iPhone and iPad, notifications work once the app is on your Home Screen:</p>
        <ol className="list-decimal ml-5 space-y-0.5">
          <li>Tap the Share button <span aria-hidden>(the square with an arrow)</span> in Safari.</li>
          <li>Choose <strong>Add to Home Screen</strong>.</li>
          <li>Open the app from your Home Screen and turn notifications on here.</li>
        </ol>
        <p className="text-xs text-gray-400">Needs iOS 16.4 or newer.</p>
      </div>
    );
  } else if (support === 'unsupported' || support === 'no_service_worker') {
    body = (
      <p className="text-sm text-gray-500">
        {support === 'unsupported'
          ? 'This browser can’t show notifications. Try Chrome, Edge, Firefox or Safari, or install the app to your home screen.'
          : 'Notifications are available in the installed app. Reload the page if you just installed it.'}
      </p>
    );
  } else if (blocked && !onHere) {
    body = (
      <p className="text-sm text-gray-600">
        Notifications are blocked for this site. Allow them in your {isIOS() ? 'iPhone Settings, under Notifications' : 'browser’s site settings'}, then come back here.
      </p>
    );
  } else if (!onHere) {
    body = (
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-gray-600">
          {audience === 'parent'
            ? 'Get a notification at drop-off and pickup, for messages, alerts and updates about your child.'
            : 'Get a notification when a parent sends a message or reports an absence.'}
        </p>
        <button type="button" onClick={turnOn} disabled={busy} data-testid="push-turn-on"
          className="shrink-0 px-3 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
          Turn on
        </button>
      </div>
    );
  } else {
    body = (
      <div>
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm text-gray-600">Notifications are on for this device.</p>
          <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open}
            className="shrink-0 text-sm text-primary-700 hover:underline">
            {open ? 'Done' : 'Choose what'}
          </button>
        </div>
        {open && (
          <div className="mt-3 space-y-2">
            {status.categories.map(c => (
              <label key={c.key} className="flex items-center justify-between gap-3 text-sm text-gray-700">
                <span>{c.label}</span>
                <input type="checkbox" className="h-4 w-4 accent-primary-600" checked={!!status.preferences[c.key]}
                  disabled={busy} onChange={e => toggle(c.key, e.target.checked)} />
              </label>
            ))}
            <p className="text-xs text-gray-400 pt-1">
              To keep lock screens private, messages and incident reports only say that something is waiting. Open the app to read them.
            </p>
            <div className="flex gap-3 pt-1">
              <button type="button" onClick={sendTest} disabled={busy} className="text-sm text-primary-700 hover:underline disabled:opacity-50">Send a test</button>
              <button type="button" onClick={turnOff} disabled={busy} className="text-sm text-gray-500 hover:underline disabled:opacity-50">Turn off on this device</button>
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <section className={`${card} ${className}`} aria-labelledby={`push-${audience}-title`} data-testid="notification-settings">
      <h2 id={`push-${audience}-title`} className="text-sm font-semibold text-gray-900 mb-2">🔔 Notifications</h2>
      {body}
      {message && <p className={`mt-2 text-xs ${message.ok ? 'text-green-700' : 'text-red-700'}`} role="status">{message.text}</p>}
    </section>
  );
};
