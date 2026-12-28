import React from 'react';
import { useSearchParams } from 'react-router-dom';
import { TodayAttendance } from '@/components/attendance/TodayAttendance';
import { WeekAttendance } from '@/components/attendance/WeekAttendance';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { fmtDay, localToday } from '@/utils/dates';

export const AttendanceCalendar: React.FC = () => {
  const [params, setParams] = useSearchParams();
  const week = params.get('view') === 'week';

  const tab = (label: string, selected: boolean, view?: string) => (
    <button type="button" aria-pressed={selected} onClick={() => setParams(view ? { view } : {}, { replace: true })}
      className={`rounded-md px-4 py-2 text-sm font-medium ${selected ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-600 hover:text-gray-900'}`}>
      {label}
    </button>
  );

  return (
    <AdminLayout>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 sm:text-3xl">Attendance</h1>
          {!week && <p className="mt-1 text-gray-600">{fmtDay(localToday(), { weekday: 'long', month: 'long', day: 'numeric' })}</p>}
        </div>
        <div role="group" aria-label="View" className="flex rounded-lg bg-gray-200 p-1">
          {tab('Today', !week)}
          {tab('Week', week, 'week')}
        </div>
      </div>
      {week ? <WeekAttendance /> : <TodayAttendance />}
    </AdminLayout>
  );
};
