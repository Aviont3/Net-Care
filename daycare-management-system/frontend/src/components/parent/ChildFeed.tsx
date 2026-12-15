import React, { useEffect, useState } from 'react';
import { mediaSrc } from '@/services/media';
import { parentFeedService, type Caregiver, type ParentActivity, type ParentIncident } from '@/services/parentFeedService';

const TYPE_DOT: Record<string, string> = {
  meal: 'bg-orange-500', nap: 'bg-indigo-500', diaper: 'bg-pink-500',
  play: 'bg-green-500', learning: 'bg-blue-500', outdoor: 'bg-teal-500',
};

const by = (c: Caregiver | null) => (c ? `${c.first_name}, ${c.role_title}` : '');
const fmtDay = (d: string) => new Date(`${d}T00:00`).toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
const fmtTime = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '';

/**
 * Recent activity and incident reports for one child, as parents see them:
 * entries appear a few minutes after staff log them, other children are
 * shown as "[another child]", and caregivers by first name and role.
 */
export const ChildFeed: React.FC<{ childId: string }> = ({ childId }) => {
  const [activities, setActivities] = useState<ParentActivity[]>([]);
  const [incidents, setIncidents] = useState<ParentIncident[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    Promise.all([parentFeedService.activities(childId), parentFeedService.incidents(childId)])
      .then(([a, i]) => { setActivities(a); setIncidents(i); })
      .catch(() => {})
      .finally(() => setLoaded(true));
  }, [childId]);

  if (!loaded) return null;

  return (
    <>
      <div className="px-4 pb-4">
        <h3 className="text-sm font-semibold text-gray-700 mb-2">Activity (last 7 days)</h3>
        {activities.length === 0 ? (
          <p className="text-sm text-gray-400 italic">No activities yet. New entries appear a few minutes after they're logged.</p>
        ) : (
          <ul className="bg-white rounded-xl border border-gray-100 shadow-sm divide-y divide-gray-50">
            {activities.slice(0, 20).map(a => (
              <li key={a.id} className="px-3 py-2.5 flex gap-3">
                <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${TYPE_DOT[a.activity_type] ?? 'bg-gray-400'}`} />
                <div className="min-w-0 flex-1">
                  <p className="text-sm text-gray-900">
                    <span className="font-medium capitalize">{a.meal_type ?? a.activity_type}</span>: {a.activity_name}
                  </p>
                  {a.description && <p className="text-sm text-gray-600">{a.description}</p>}
                  {a.photo_url && (
                    <img src={mediaSrc(a.photo_url)} alt="" loading="lazy" draggable={false}
                      onContextMenu={e => e.preventDefault()}
                      className="mt-2 max-h-48 rounded-lg border border-gray-100 object-cover" />
                  )}
                  <p className="text-xs text-gray-400">
                    {fmtDay(a.activity_date)} {fmtTime(a.activity_time)}{a.logged_by && ` · ${by(a.logged_by)}`}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {incidents.length > 0 && (
        <div className="px-4 pb-4">
          <h3 className="text-sm font-semibold text-gray-700 mb-2">Incident reports</h3>
          <ul className="space-y-2">
            {incidents.map(i => (
              <li key={i.id} className="bg-white rounded-xl border border-gray-100 shadow-sm p-3 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-medium capitalize text-gray-900">{i.incident_type}</span>
                  <span className="text-xs text-gray-500">{fmtDay(i.incident_date)} {i.incident_time ?? ''}</span>
                </div>
                <p className="mt-1 text-gray-700">{i.description}</p>
                {i.injury_description && <p className="mt-1 text-gray-600"><span className="font-medium">Injury:</span> {i.injury_description}</p>}
                <p className="mt-1 text-gray-600"><span className="font-medium">What we did:</span> {i.action_taken}</p>
                {i.reported_by && <p className="mt-1 text-xs text-gray-400">Reported by {by(i.reported_by)}</p>}
                {i.other_children_mentioned && (
                  <p className="mt-1 text-xs text-gray-400">Other children's names are hidden for their privacy.</p>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
};

/** "Your caregivers": first names and roles only, plus the licensing statement. */
export const CaregiversCard: React.FC = () => {
  const [data, setData] = useState<{ statement: string; caregivers: Caregiver[] } | null>(null);
  useEffect(() => { parentFeedService.caregivers().then(setData).catch(() => {}); }, []);
  if (!data || data.caregivers.length === 0) return null;
  return (
    <div className="mt-6 bg-white rounded-2xl shadow-sm border border-gray-100 p-4">
      <h2 className="text-sm font-semibold text-gray-700">Your caregivers</h2>
      <ul className="mt-2 flex flex-wrap gap-2">
        {data.caregivers.map((c, i) => (
          <li key={i} className="rounded-full bg-gray-100 px-3 py-1 text-sm text-gray-700">
            {c.first_name} <span className="text-gray-500">· {c.role_title}</span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-gray-500">{data.statement}</p>
    </div>
  );
};
