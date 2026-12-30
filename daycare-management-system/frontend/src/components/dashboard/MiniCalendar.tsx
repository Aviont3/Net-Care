import React, { useState, useEffect } from 'react';
import { dashboardService, type CalendarDay } from '@/services/dashboardService';

const DAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];
const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];

function monthRange(year: number, month: number) {
  const pad = (n: number) => String(n).padStart(2, '0');
  const last = new Date(year, month + 1, 0).getDate();
  return {
    start: `${year}-${pad(month + 1)}-01`,
    end:   `${year}-${pad(month + 1)}-${pad(last)}`,
  };
}

export const MiniCalendar: React.FC = () => {
  const today = new Date();
  const [year, setYear]   = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth());
  const [data, setData]   = useState<Record<string, CalendarDay>>({});
  const [selected, setSelected] = useState<CalendarDay | null>(null);
  const [loading, setLoading]   = useState(true);

  useEffect(() => {
    setLoading(true);
    const { start, end } = monthRange(year, month);
    dashboardService.getCalendarSummary(start, end)
      .then(days => {
        const map: Record<string, CalendarDay> = {};
        days.forEach(d => { map[d.date] = d; });
        setData(map);
        setSelected(null);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [year, month]);

  const prevMonth = () => { if (month === 0) { setYear(y => y - 1); setMonth(11); } else setMonth(m => m - 1); };
  const nextMonth = () => { if (month === 11) { setYear(y => y + 1); setMonth(0); } else setMonth(m => m + 1); };

  const firstDow = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const pad = (n: number) => String(n).padStart(2, '0');
  const todayStr = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;

  const cells: (number | null)[] = [
    ...Array(firstDow).fill(null),
    ...Array.from({ length: daysInMonth }, (_, i) => i + 1),
  ];
  while (cells.length % 7 !== 0) cells.push(null);

  const dotColor = (d: CalendarDay) => {
    if (d.incident_count > 0) return 'bg-danger';
    if (d.attendance_count > 0) return 'bg-success';
    return 'bg-line';
  };

  return (
    <div className="ui-card p-4 lg:p-6">
      <div className="flex items-center justify-between gap-2 mb-3">
        <h2 className="text-[17px] lg:text-xl font-extrabold text-ink">Calendar</h2>
        <div className="flex items-center gap-1">
          <button onClick={prevMonth} aria-label="Previous month" className="p-2 min-h-[44px] min-w-[44px] rounded-control hover:bg-canvas text-muted">
            <svg className="w-4 h-4 mx-auto" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          <span className="text-sm font-bold text-muted w-32 text-center">{MONTHS[month]} {year}</span>
          <button onClick={nextMonth} aria-label="Next month" className="p-2 min-h-[44px] min-w-[44px] rounded-control hover:bg-canvas text-muted">
            <svg className="w-4 h-4 mx-auto" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
            </svg>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-7 mb-1">
        {DAYS.map((d, i) => (
          <div key={`${d}-${i}`} className="text-center text-xs font-bold text-faint py-1">{d}</div>
        ))}
      </div>

      {loading ? (
        <div className="h-40 flex items-center justify-center text-muted text-sm">Loading…</div>
      ) : (
        <div className="grid grid-cols-7 gap-y-1">
          {cells.map((day, i) => {
            if (!day) return <div key={i} />;
            const dateStr = `${year}-${pad(month + 1)}-${pad(day)}`;
            const dayData = data[dateStr];
            const isToday = dateStr === todayStr;
            const isSelected = selected?.date === dateStr;

            return (
              <button
                key={dateStr}
                onClick={() => setSelected(isSelected ? null : (dayData ?? { date: dateStr, attendance_count: 0, activity_count: 0, meal_count: 0, incident_count: 0 }))}
                className={`flex flex-col items-center py-1 rounded-xl transition-colors min-h-[44px] ${isSelected ? 'bg-peach-wash' : 'hover:bg-canvas'}`}
              >
                <span className={`text-xs font-bold w-7 h-7 flex items-center justify-center rounded-xl ${isToday ? 'bg-peach text-peach-ink' : 'text-ink'}`}>
                  {day}
                </span>
                {dayData && (
                  <span className={`mt-0.5 w-1.5 h-1.5 rounded-full ${dotColor(dayData)}`} />
                )}
              </button>
            );
          })}
        </div>
      )}

      {selected && (
        <div className="mt-4 pt-4 border-t-2 border-line-soft">
          <p className="text-xs font-bold text-muted mb-3 uppercase tracking-wide">
            {new Date(selected.date + 'T12:00:00').toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}
          </p>
          <div className="grid grid-cols-2 gap-2">
            {[
              { label: 'Attendance',  value: selected.attendance_count, color: 'text-success' },
              { label: 'Activities',  value: selected.activity_count,   color: 'text-action'  },
              { label: 'Meals',       value: selected.meal_count,       color: 'text-peach-deep'},
              { label: 'Incidents',   value: selected.incident_count,   color: selected.incident_count > 0 ? 'text-danger' : 'text-faint' },
            ].map(item => (
              <div key={item.label} className="flex items-center justify-between px-3 py-2 bg-canvas rounded-control">
                <span className="text-xs text-muted">{item.label}</span>
                <span className={`text-sm font-extrabold ${item.color}`}>{item.value}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="mt-3 pt-3 border-t-2 border-line-soft flex flex-wrap gap-4 justify-end">
        {[['bg-success','Active day'],['bg-danger','Incident'],['bg-line','No data']].map(([cls, label]) => (
          <div key={label} className="flex items-center gap-1">
            <span className={`w-2 h-2 rounded-full ${cls}`} />
            <span className="text-xs text-muted">{label}</span>
          </div>
        ))}
      </div>
    </div>
  );
};
