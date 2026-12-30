import React, { useState, useEffect } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { useAuth } from '@/context/AuthContext';
import { Link, useNavigate } from 'react-router-dom';
import { AddEditChildModal } from '@/components/children/AddEditChildModal';
import { dashboardService, type DashboardSummary } from '@/services/dashboardService';
import { activityService, type Activity } from '@/services/activityService';
import { MiniCalendar } from '@/components/dashboard/MiniCalendar';
import { CacfpEstimateCard } from '@/components/dashboard/CacfpEstimateCard';
import { WelcomeScene } from '@/components/illustrations';

const STAT_ICONS = {
  enrolled: (
    <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6" /><circle cx="17" cy="9" r="2.5" /><path d="M16 14.2c2.8.2 5 2.6 5 5.8" />
    </svg>
  ),
  here: (
    <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4" /><path d="M9 12h11M16.5 8.5L20 12l-3.5 3.5" />
    </svg>
  ),
  attention: (
    <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 4l9 16H3z" /><path d="M12 10v4M12 17h.01" />
    </svg>
  ),
  staff: (
    <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="8" r="3.5" /><path d="M5 20.5c0-3.9 3.1-7 7-7s7 3.1 7 7" />
    </svg>
  ),
};

export const AdminDashboard: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [showAddChildModal, setShowAddChildModal] = useState(false);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [recentActivities, setRecentActivities] = useState<Activity[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchSummary = async () => {
    try {
      const data = await dashboardService.getSummary();
      setSummary(data);
    } catch (error) {
      console.error('Error fetching dashboard summary:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSummary();
    activityService.getTodayActivities()
      .then(data => setRecentActivities(data.slice(0, 5)))
      .catch(() => {});
  }, []);

  const fmt = (n: number | undefined) => loading ? '...' : (n ?? 0).toString();

  const isAdmin = user?.role === 'admin';
  const toNotify = summary?.incidents_to_notify ?? 0;
  const alerts = summary?.compliance_alerts ?? 0;
  const stats = [
    { name: 'Children enrolled', value: fmt(summary?.total_children), note: '', link: '/children', icon: STAT_ICONS.enrolled, well: 'bg-[#DCEBFA] text-[#24578A]' },
    {
      name: 'Here now',
      value: fmt(summary?.present_today),
      note: summary?.absent_today ? `${summary.absent_today} reported out today` : '',
      link: '/attendance',
      icon: STAT_ICONS.here,
      well: 'bg-success-wash text-success',
    },
    {
      name: 'Needs attention',
      value: fmt(toNotify + alerts),
      note: [
        toNotify && `${toNotify} incident${toNotify === 1 ? '' : 's'}: tell the parents`,
        alerts && `${alerts} compliance alert${alerts === 1 ? '' : 's'}`,
      ].filter(Boolean).join(', '),
      link: alerts && !toNotify ? '/compliance' : '/incidents',
      urgent: toNotify + alerts > 0,
      icon: STAT_ICONS.attention,
      well: 'bg-[#FBE7BE] text-[#7A4E05]',
    },
    { name: 'Staff accounts', value: fmt(summary?.staff_accounts), note: '', link: isAdmin ? '/settings' : undefined, icon: STAT_ICONS.staff, well: 'bg-[#EBE3FA] text-[#553A8C]' },
  ];

  const quickActions = [
    { title: 'Enroll New Family', description: 'Register a new family', link: '/enroll', well: 'bg-[#D5F0E2] text-[#17603F]',
      icon: (<svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="9" cy="8" r="3" /><path d="M3.5 19.5c0-3 2.5-5.5 5.5-5.5s5.5 2.5 5.5 5.5" /><path d="M18 8v6M15 11h6" /></svg>),
    },
    { title: 'Check In Child', description: 'Record arrival', link: '/attendance', well: 'bg-[#E1F2CF] text-[#356314]',
      icon: <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4" /><path d="M9 12h11M16.5 8.5L20 12l-3.5 3.5" /></svg> },
    { title: 'Add Activity', description: 'Log daily activity', link: '/activities', well: 'bg-[#DCEBFA] text-[#24578A]',
      icon: <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg> },
    { title: 'Record Incident', description: 'Report incident', link: '/incidents', well: 'bg-danger-wash text-danger', serious: true,
      icon: <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 4l9 16H3z" /><path d="M12 10v4M12 17h.01" /></svg> },
    { title: 'Add Child', description: 'Enroll new child', link: '#', well: 'bg-[#EBE3FA] text-[#553A8C]', onClick: () => setShowAddChildModal(true),
      icon: <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6" /><circle cx="17" cy="9" r="2.5" /><path d="M16 14.2c2.8.2 5 2.6 5 5.8" /></svg> },
  ];

  const TYPE_COLORS: Record<string, string> = {
    meal: 'bg-[#E08A2E]', nap: 'bg-[#5B55C8]', diaper: 'bg-[#D0558A]',
    play: 'bg-[#3D9A5F]', learning: 'bg-[#3D6FC4]', outdoor: 'bg-[#1F8A80]',
  };

  const formatTime = (iso: string) => {
    try { return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }
    catch { return iso; }
  };

  return (
    <AdminLayout>
      <div className="flex flex-col gap-4 lg:gap-[22px]">
        <div className="relative overflow-hidden rounded-banner bg-sun px-4 py-4 lg:px-8 lg:py-6 min-h-[104px] lg:min-h-[150px]">
          <div className="relative z-10 max-w-[70%] lg:max-w-xl">
            <h1 className="text-[25px] lg:text-[34px] font-extrabold tracking-[-0.015em] text-ink">Welcome back, {user?.first_name}!</h1>
            <p className="mt-1 text-[13.5px] lg:text-base text-sun-ink">Here's what's happening at Netta's Bounce Around today.</p>
          </div>
          <div className="pointer-events-none absolute right-0 bottom-0 top-auto h-[70px] w-[104px] lg:top-0 lg:h-auto lg:w-[300px]" aria-hidden="true">
            <WelcomeScene />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4 lg:gap-[18px]">
          {stats.map(stat => {
            const className = `block ui-card p-3.5 lg:p-5 ${stat.urgent ? 'bg-warn-wash border-warn' : ''} ${stat.link ? 'hover:border-peach' : ''}`;
            const content = (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] lg:text-[15px] font-bold text-ink">{stat.name}</span>
                  <span className={`inline-flex h-[30px] w-[30px] lg:h-[38px] lg:w-[38px] items-center justify-center rounded-xl ${stat.well}`}>{stat.icon}</span>
                </div>
                <span className="mt-2 lg:mt-3.5 block text-[28px] lg:text-[42px] font-extrabold leading-none tracking-[-0.02em] text-ink">{stat.value}</span>
                {stat.note && <span className={`mt-1.5 block text-xs lg:text-[13.5px] leading-snug ${stat.urgent ? 'font-bold text-warn-ink' : 'text-muted'}`}>{stat.note}</span>}
              </>
            );
            return stat.link
              ? <Link key={stat.name} to={stat.link} className={className}>{content}</Link>
              : <div key={stat.name} className={className}>{content}</div>;
          })}
        </div>

        <CacfpEstimateCard />

        <section>
          <h2 className="text-[17px] lg:text-xl font-extrabold tracking-[-0.01em] text-ink mb-3">Quick Actions</h2>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5 lg:gap-4">
            {quickActions.map(action => {
              const className = `ui-card flex flex-col items-center text-center gap-2 p-2.5 lg:items-start lg:text-left lg:gap-3.5 lg:p-[18px] min-h-[44px] ${action.serious ? 'border-[#EBC9C2]' : ''} hover:border-peach`;
              const content = (
                <>
                  <span className={`inline-flex h-[38px] w-[38px] lg:h-[46px] lg:w-[46px] items-center justify-center rounded-control ${action.well}`}>{action.icon}</span>
                  <span>
                    <span className="block text-xs lg:text-[15.5px] font-bold leading-tight text-ink">{action.title}</span>
                    <span className="mt-0.5 hidden lg:block text-[13.5px] text-muted">{action.description}</span>
                  </span>
                </>
              );
              return action.onClick ? (
                <button key={action.title} type="button" onClick={action.onClick} className={className}>{content}</button>
              ) : (
                <Link key={action.title} to={action.link ?? '#'} className={className}>{content}</Link>
              );
            })}
          </div>
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 lg:gap-5">
          <MiniCalendar />

          <div className="ui-card p-4 lg:p-6">
            <div className="flex items-baseline justify-between gap-3 mb-3">
              <h2 className="text-[17px] lg:text-xl font-extrabold text-ink">Today's Activity</h2>
              <span className="text-sm font-semibold text-muted">{recentActivities.length} logged</span>
            </div>
            {recentActivities.length === 0 ? (
              <p className="text-sm text-muted">No activities logged today yet.</p>
            ) : (
              <ul>
                {recentActivities.map(a => (
                  <li key={a.id} className="flex items-center gap-3 py-2.5 border-t-2 border-line-soft first:border-t-0 first:pt-0">
                    <span className={`shrink-0 w-3 h-3 rounded-full ${TYPE_COLORS[a.activity_type] ?? 'bg-faint'}`} />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm lg:text-[15px] font-bold text-ink capitalize truncate">
                        {a.activity_name || a.activity_type}
                      </p>
                      <p className="text-xs lg:text-[13px] text-muted capitalize">{a.activity_type}</p>
                    </div>
                    <span className="text-xs lg:text-[13.5px] font-semibold text-muted whitespace-nowrap">{formatTime(a.activity_time)}</span>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-3">
              <Link to="/activities" className="ui-link text-sm">
                View all activity →
              </Link>
            </div>
          </div>
        </div>

        {user?.role === 'admin' && (
          <section className="rounded-card bg-info-wash px-4 py-4 lg:px-6 lg:py-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
            <div>
              <h2 className="text-[17px] lg:text-xl font-extrabold text-ink">Compliance Overview</h2>
              <p className="mt-1 text-sm lg:text-[14.5px] text-muted">View immunization records, staff credentials, and enrollment form status.</p>
            </div>
            <div className="flex flex-col sm:flex-row gap-3 shrink-0">
              <Link to="/compliance" className="ui-btn-primary">
                Open Compliance Dashboard →
              </Link>
              <Link to="/licensing-report" className="ui-btn-ghost">
                Licensing visit report →
              </Link>
            </div>
          </section>
        )}
      </div>

      <AddEditChildModal
        child={null}
        isOpen={showAddChildModal}
        onClose={() => setShowAddChildModal(false)}
        onSuccess={async () => {
          setShowAddChildModal(false);
          await fetchSummary();
          navigate('/children');
        }}
      />
    </AdminLayout>
  );
};
