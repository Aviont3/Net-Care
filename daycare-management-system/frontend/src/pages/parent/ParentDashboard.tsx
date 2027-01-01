import React, { useState, useEffect } from 'react';
import { useAuth } from '@/context/AuthContext';
import api from '@/services/api';
import {
  parentService,
  type ParentChild,
  type ChildReport,
  type ChildAttendanceRecord,
} from '@/services/parentService';
import { MyCheckinQR } from '@/components/checkin/MyCheckinQR';
import { ParentBilling } from '@/components/parent/ParentBilling';
import { ChildFeed, CaregiversCard } from '@/components/parent/ChildFeed';
import { ParentAlerts } from '@/components/parent/ParentAlerts';
import { ParentCalendar } from '@/components/parent/ParentCalendar';
import { ParentMessages } from '@/components/parent/ParentMessages';
import { UpcomingAbsences } from '@/components/parent/UpcomingAbsences';
import { SchoolSection } from '@/components/parent/SchoolSection';
import { PickupPasses } from '@/components/parent/PickupPasses';
import { NotificationSettings } from '@/components/notifications/NotificationSettings';
import { AbsenceForm } from '@/components/calendar/AbsenceForm';
import { parentCommsService } from '@/services/parentCommsService';
import { fmtDay, fmtTime, localToday } from '@/utils/dates';
import { ABSENCE_REASONS } from '@/services/familyCommsService';

type Tab = 'home' | 'calendar' | 'messages';

const MOOD_EMOJI: Record<string, string> = {
  happy: '😊', energetic: '⚡', neutral: '😐', tired: '😴', sad: '😢', cranky: '😤',
};

function AttendanceBadge({ child }: { child: ParentChild }) {
  if (child.today_absent && !child.today_checked_in) {
    return <span className="text-xs px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">Out today · {ABSENCE_REASONS[child.today_absent.reason] ?? child.today_absent.reason}</span>;
  }
  if (child.today_checked_out) return <span className="text-xs px-2 py-0.5 rounded-full bg-canvas text-muted">Checked out</span>;
  if (child.today_checked_in) return <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700">✓ Here today</span>;
  return <span className="text-xs px-2 py-0.5 rounded-full bg-yellow-100 text-yellow-700">Not checked in</span>;
}

function ChildDetail({ child }: { child: ParentChild }) {
  const [reports, setReports] = useState<ChildReport[]>([]);
  const [attendance, setAttendance] = useState<ChildAttendanceRecord[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      parentService.getChildReports(child.id),
      parentService.getChildAttendance(child.id),
    ]).then(([r, a]) => { setReports(r); setAttendance(a); }).finally(() => setLoading(false));
  }, [child.id]);

  const latestReport = reports[0];

  const fmtDate = (d: string) => fmtDay(d, { weekday: 'short', month: 'short', day: 'numeric' });

  if (loading) return <div className="px-4 py-6 text-center text-faint text-sm">Loading…</div>;

  return (
    <div className="border-t border-line bg-canvas">
      {/* Latest Daily Report */}
      <div className="px-4 py-4">
        <h3 className="text-sm font-semibold text-ink mb-2">Latest Daily Report</h3>
        {latestReport ? (
          <div className="bg-white rounded-xl p-4 border border-line">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-muted">{fmtDate(latestReport.report_date)}</span>
              {latestReport.overall_mood && (
                <span className="text-base" title={latestReport.overall_mood}>
                  {MOOD_EMOJI[latestReport.overall_mood] ?? latestReport.overall_mood}
                </span>
              )}
            </div>
            {latestReport.ai_generated_summary ? (
              <p className="text-sm text-ink leading-relaxed">{latestReport.ai_generated_summary}</p>
            ) : (
              <p className="text-sm text-faint italic">No summary available yet.</p>
            )}
            {latestReport.custom_notes && (
              <p className="mt-2 text-sm text-muted border-t border-line pt-2">
                <span className="font-medium">Staff note:</span> {latestReport.custom_notes}
              </p>
            )}
          </div>
        ) : (
          <p className="text-sm text-faint italic">No reports in the last 14 days.</p>
        )}
      </div>

      <ChildFeed childId={child.id} />

      <SchoolSection childId={child.id} school={child.school} />

      {/* Attendance — last 7 days */}
      <div className="px-4 pb-4">
        <h3 className="text-sm font-semibold text-ink mb-2">Attendance (last 7 days)</h3>
        {attendance.length === 0 ? (
          <p className="text-sm text-faint italic">No attendance records.</p>
        ) : (
          <div className="bg-white rounded-xl overflow-hidden border border-line">
            <table className="w-full text-sm">
              <thead className="bg-canvas border-b border-line">
                <tr>
                  <th className="px-3 py-2 text-left text-xs font-medium text-muted">Date</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-muted">Arrived</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-muted">Departed</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-muted">Picked up by</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {attendance.map(a => (
                  <tr key={a.id}>
                    <td className="px-3 py-2 text-ink">{fmtDate(a.attendance_date)}</td>
                    <td className="px-3 py-2 text-ink">{fmtTime(a.check_in_time)}</td>
                    <td className="px-3 py-2 text-muted">{fmtTime(a.check_out_time)}</td>
                    <td className="px-3 py-2 text-ink">
                      {a.picked_up_by || '—'}
                      {a.check_out_time && (
                        <button type="button" className="ml-2 text-sm font-bold text-action underline"
                          onClick={() => api.post(`/api/v1/parent/children/${child.id}/attendance/${a.id}/dispute`).then(() => alert('Call the daycare immediately.'))}>
                          I don't recognize this pickup
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export const ParentDashboard: React.FC = () => {
  const { user, logout } = useAuth();
  const [children, setChildren] = useState<ParentChild[]>([]);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  // A tapped notification can open a tab directly (/parent?tab=messages).
  const [tab, setTab] = useState<Tab>(() => {
    const t = new URLSearchParams(window.location.search).get('tab');
    return t === 'messages' || t === 'calendar' ? t : 'home';
  });
  const [unread, setUnread] = useState({ announcements: 0, messages: 0 });
  const [absenceDate, setAbsenceDate] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [notice, setNotice] = useState('');

  const loadChildren = () =>
    parentService.getMyChildren()
      .then(setChildren)
      .catch(() => setError('Could not load children. Please try again.'))
      .finally(() => setLoading(false));
  const refreshUnread = () => parentCommsService.unread().then(setUnread).catch(() => {});

  useEffect(() => {
    loadChildren();
    refreshUnread();
  }, []);

  const changed = (msg?: string) => {
    setReloadKey(k => k + 1);
    loadChildren();
    if (msg) setNotice(msg);
  };

  const toggle = (id: string) => setExpanded(prev => prev === id ? null : id);

  const tabs: { key: Tab; label: string; badge?: number }[] = [
    { key: 'home', label: 'Home', badge: unread.announcements },
    { key: 'calendar', label: 'Calendar' },
    { key: 'messages', label: 'Messages', badge: unread.messages },
  ];

  return (
    <div className="min-h-screen bg-canvas">
      {/* Header */}
      <header className="bg-white border-b border-line sticky top-0 z-10">
        <div className="px-4 py-4 flex items-center justify-between">
          <div>
            <p className="text-xs text-muted uppercase tracking-wide">Netta's Bounce Around</p>
            <h1 className="text-lg font-extrabold text-ink">
              Welcome, {user?.first_name}!
            </h1>
          </div>
          <button onClick={() => logout()}
            className="text-sm text-muted hover:text-ink px-3 py-1.5 rounded-lg border border-line hover:bg-canvas transition-colors">
            Sign out
          </button>
        </div>
        <nav className="max-w-lg mx-auto px-4 flex gap-1" role="tablist" aria-label="Parent portal">
          {tabs.map(t => (
            <button
              key={t.key}
              role="tab"
              aria-selected={tab === t.key}
              onClick={() => { setTab(t.key); if (t.key !== 'messages') refreshUnread(); }}
              className={`flex-1 py-2.5 text-sm font-medium border-b-2 transition-colors ${tab === t.key ? 'border-action text-action' : 'border-transparent text-muted hover:text-ink'}`}
            >
              {t.label}
              {!!t.badge && <span className="ml-1.5 inline-flex min-w-[1.1rem] justify-center px-1 rounded-full bg-action text-white text-[10px] leading-4">{t.badge}</span>}
            </button>
          ))}
        </nav>
      </header>

      <main className="max-w-lg mx-auto px-4 py-6">
        {error && (
          <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{error}</div>
        )}
        {notice && (
          <div className="mb-4 p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm flex justify-between" role="status">
            <span>{notice}</span>
            <button onClick={() => setNotice('')} aria-label="Dismiss">✕</button>
          </div>
        )}

        {tab === 'calendar' && (
          <ParentCalendar reloadKey={reloadKey} onReportAbsence={d => setAbsenceDate(d)} />
        )}

        {tab === 'messages' && (
          <ParentMessages kids={children} onRead={refreshUnread} />
        )}

        {tab === 'home' && (
          <>
            <ParentAlerts onChange={refreshUnread} />

            {user && <PickupPasses kids={children} myName={`${user.first_name} ${user.last_name}`} today={localToday()} />}

            <NotificationSettings audience="parent" />

            <MyCheckinQR />

            <ParentBilling />

            {children.length > 0 && (
              <UpcomingAbsences reloadKey={reloadKey} onReport={() => setAbsenceDate(localToday())} onChanged={() => changed('Absence removed. See you there!')} />
            )}

            {loading ? (
              <div className="flex items-center justify-center py-20">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-action" />
              </div>
            ) : children.length === 0 ? (
              <div className="text-center py-20 text-muted">
                <p className="text-lg font-medium">No children linked to your account.</p>
                <p className="text-sm mt-1">Please contact the daycare to update your profile.</p>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-sm text-muted mb-4">
                  {new Date().toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}
                </p>
                {children.map(child => (
                  <div key={child.id} className="ui-card overflow-hidden">
                    {/* Child card header — tap to expand */}
                    <button
                      onClick={() => toggle(child.id)}
                      className="w-full px-4 py-4 flex items-center gap-3 text-left hover:bg-canvas transition-colors"
                    >
                      {/* Avatar */}
                      <div className="w-12 h-12 rounded-full bg-primary-100 flex items-center justify-center shrink-0 text-action font-bold text-lg">
                        {child.photo_url
                          ? <img src={child.photo_url} alt="" className="w-12 h-12 rounded-full object-cover" />
                          : `${child.first_name[0]}${child.last_name[0]}`}
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-ink">{child.first_name} {child.last_name}</span>
                          {child.today_mood && (
                            <span className="text-base" title={child.today_mood}>{MOOD_EMOJI[child.today_mood] ?? child.today_mood}</span>
                          )}
                        </div>
                        <div className="mt-1">
                          <AttendanceBadge child={child} />
                        </div>
                      </div>
                      <svg
                        className={`w-5 h-5 text-faint shrink-0 transition-transform ${expanded === child.id ? 'rotate-180' : ''}`}
                        fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                      </svg>
                    </button>

                    {/* Expanded detail */}
                    {expanded === child.id && <ChildDetail child={child} />}
                  </div>
                ))}
              </div>
            )}

            <CaregiversCard />
          </>
        )}
      </main>

      {absenceDate && children.length > 0 && (
        <AbsenceForm
          children={children.map(c => ({ id: c.id, name: `${c.first_name} ${c.last_name}` }))}
          initialDate={absenceDate}
          minDate={localToday()}
          title="Report an absence"
          submitLabel="Let the center know"
          onClose={() => setAbsenceDate(null)}
          onSubmit={async data => {
            await parentCommsService.reportAbsence(data);
            setAbsenceDate(null);
            changed('Thanks! The center knows your child will be out.');
          }}
        />
      )}
    </div>
  );
};
