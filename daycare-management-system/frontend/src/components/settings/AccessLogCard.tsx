import React, { useCallback, useEffect, useState } from 'react';
import { auditService, type AccessLogResponse } from '@/services/auditService';

const fmt = (iso: string) =>
  new Date(iso.endsWith('Z') ? iso : `${iso}Z`).toLocaleString('en-US', {
    month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  });

/** Director view of who opened which records (#31). */
export const AccessLogCard: React.FC = () => {
  const [data, setData] = useState<AccessLogResponse | null>(null);
  const [sensitiveOnly, setSensitiveOnly] = useState(true);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    auditService
      .accessLog({ days: 7, sensitive_only: sensitiveOnly, limit: 50 })
      .then(setData)
      .catch(() => setNote('Could not load the access log.'));
  }, [sensitiveOnly]);

  useEffect(load, [load]);

  const scan = async () => {
    setBusy(true);
    try {
      const r = await auditService.scan();
      setNote(r.alerts_created ? `${r.alerts_created} new alert(s): ${r.alerts.join(' ')}` : 'No unusual access found.');
    } catch {
      setNote('Could not run the check.');
    } finally {
      setBusy(false);
    }
  };

  const signOut = async (userId: string, name: string) => {
    if (!window.confirm(`Sign ${name} out on every device?`)) return;
    try {
      await auditService.signOutEverywhere(userId);
      setNote(`${name} was signed out everywhere.`);
    } catch {
      setNote('Could not sign that account out.');
    }
  };

  return (
    <section className="max-w-4xl bg-white rounded-xl border border-gray-100 shadow-sm p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Who opened what</h2>
          <p className="mt-1 text-sm text-gray-600">
            Every record a signed-in person opens is logged, for the last 3 years. Unusual access (many children
            in an hour, or medical records late at night) is flagged on your compliance alerts each morning.
          </p>
        </div>
        <button type="button" onClick={scan} disabled={busy}
          className="shrink-0 px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          {busy ? 'Checking…' : 'Check for unusual access now'}
        </button>
      </div>

      {note && <p className="mt-3 text-sm text-gray-700">{note}</p>}

      {data && data.accounts.length > 0 && (
        <div className="mt-5">
          <h3 className="text-sm font-semibold text-gray-900">Accounts, last 7 days</h3>
          <ul className="mt-2 divide-y divide-gray-100">
            {data.accounts.map((a) => (
              <li key={a.user_id} className="py-2 flex items-center justify-between gap-3 text-sm">
                <span className="text-gray-900">{a.user_name}</span>
                <span className="text-gray-500 tabular-nums">
                  {a.requests} requests · {a.children} children · last {fmt(a.last_seen)}
                </span>
                <button type="button" onClick={() => signOut(a.user_id, a.user_name)}
                  className="text-xs font-medium text-red-700 hover:underline">
                  Sign out everywhere
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-5 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-900">Recent activity</h3>
        <label className="flex items-center gap-2 text-sm text-gray-600">
          <input type="checkbox" checked={sensitiveOnly} onChange={(e) => setSensitiveOnly(e.target.checked)} />
          Sensitive records only
        </label>
      </div>
      {data && data.entries.length === 0 && <p className="mt-2 text-sm text-gray-500">Nothing in the last 7 days.</p>}
      {data && data.entries.length > 0 && (
        <div className="mt-2 overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase text-gray-500">
                <th className="py-2 pr-4">When</th>
                <th className="py-2 pr-4">Who</th>
                <th className="py-2 pr-4">What</th>
                <th className="py-2">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {data.entries.map((e) => (
                <tr key={e.id}>
                  <td className="py-2 pr-4 whitespace-nowrap text-gray-600">{fmt(e.created_at)}</td>
                  <td className="py-2 pr-4 text-gray-900">{e.user_name ?? 'Unknown'}</td>
                  <td className="py-2 pr-4 font-mono text-xs text-gray-700">{e.method} {e.path.replace('/api/v1', '')}</td>
                  <td className={`py-2 tabular-nums ${e.status_code >= 400 ? 'text-red-700' : 'text-gray-600'}`}>
                    {e.status_code >= 400 ? `Denied (${e.status_code})` : 'OK'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
