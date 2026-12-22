import React, { useState, useEffect } from 'react';
import { fmtDay } from '@/utils/dates';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { calendarService } from '@/services/calendarService';
import type { CalendarMonthDay, CalendarDayDetail } from '@/services/calendarService';
import { useAuth } from '@/context/AuthContext';
import { childrenService } from '@/services/childrenService';
import {
  absenceService, centerEventService, ABSENCE_REASONS, EVENT_COLORS, EVENT_TYPE_LABELS, fmtClock, fmtDateRange,
  type EventType,
} from '@/services/familyCommsService';
import { EventModal } from '@/components/calendar/EventModal';
import { AbsenceForm } from '@/components/calendar/AbsenceForm';

// ─── Helpers ──────────────────────────────────────────────────────
function getDaysInMonth(year: number, month: number): number {
  return new Date(year, month, 0).getDate();
}

function getFirstDayOfMonth(year: number, month: number): number {
  // 0=Sun, 1=Mon ... 6=Sat — adjust so Mon=0
  const day = new Date(year, month - 1, 1).getDay();
  return day === 0 ? 6 : day - 1;
}

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const DAY_HEADERS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const DAY_DOTS: { label: string; color: string; count: (d: CalendarMonthDay) => number }[] = [
  { label: 'Attendance', color: 'bg-blue-500', count: d => d.attendance_count },
  { label: 'Meals', color: 'bg-green-500', count: d => d.meal_count },
  { label: 'Medications', color: 'bg-purple-500', count: d => d.medication_count },
  { label: 'Incidents', color: 'bg-red-500', count: d => d.incident_count },
  { label: 'Reported absent', color: 'bg-amber-500', count: d => d.absence_count ?? 0 },
];

/** "Monday, December 21: 2 events, 14 attendance" for screen readers. */
function dayLabel(cell: CalendarMonthDay): string {
  const events = cell.events?.length ?? 0;
  const parts = [
    cell.closed && 'closed',
    events && `${events} event${events === 1 ? '' : 's'}`,
    ...DAY_DOTS.map(d => d.count(cell) > 0 && `${d.count(cell)} ${d.label.toLowerCase()}`),
  ].filter(Boolean);
  const day = fmtDay(cell.date, { weekday: 'long', month: 'long', day: 'numeric' });
  return parts.length ? `${day}: ${parts.join(', ')}` : day;
}

function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function mondayOf(d: Date): Date {
  const m = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  m.setDate(m.getDate() - ((m.getDay() + 6) % 7));
  return m;
}

function emptyDay(date: string): CalendarMonthDay {
  return { date, attendance_count: 0, meal_count: 0, activity_count: 0, incident_count: 0, medication_count: 0, report_count: 0, status: 'normal' };
}

// ─── Component ────────────────────────────────────────────────────
export const CalendarPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const today = new Date();
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth() + 1);
  const [weekStart, setWeekStart] = useState<Date>(mondayOf(today));
  const [monthData, setMonthData] = useState<CalendarMonthDay[]>([]);
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [dayDetail, setDayDetail] = useState<CalendarDayDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [dayLoading, setDayLoading] = useState(false);
  const [view, setView] = useState<'month' | 'week'>('month');
  const [reloadKey, setReloadKey] = useState(0);
  const [showEventModal, setShowEventModal] = useState(false);
  const [showAbsenceForm, setShowAbsenceForm] = useState(false);
  const [kids, setKids] = useState<{ id: string; name: string }[]>([]);
  const [notice, setNotice] = useState('');

  const reload = (msg?: string) => {
    setReloadKey(k => k + 1);
    if (msg) setNotice(msg);
  };

  const openAbsenceForm = async () => {
    if (kids.length === 0) {
      try {
        const res = await childrenService.getAllActive();
        setKids(res.map(c => ({ id: c.id, name: `${c.first_name} ${c.last_name}` }))
          .sort((a, b) => a.name.localeCompare(b.name)));
      } catch { /* the form shows an empty list */ }
    }
    setShowAbsenceForm(true);
  };

  const removeEvent = async (id: string, title: string) => {
    try {
      await centerEventService.remove(id);
      reload(`Removed "${title}" from the calendar.`);
    } catch {
      setNotice('Could not remove that event.');
    }
  };

  const cancelAbsence = async (id: string) => {
    try {
      await absenceService.cancel(id);
      reload('Absence removed.');
    } catch {
      setNotice('Could not remove that absence.');
    }
  };

  // The months to load: the visible month, or both months a week spans.
  const weekEnd = new Date(weekStart.getFullYear(), weekStart.getMonth(), weekStart.getDate() + 6);
  const monthsKey = view === 'month'
    ? `${year}-${month}`
    : Array.from(new Set([
        `${weekStart.getFullYear()}-${weekStart.getMonth() + 1}`,
        `${weekEnd.getFullYear()}-${weekEnd.getMonth() + 1}`,
      ])).join(',');

  // Fetch month data. The API returns { days: [...] } for each month.
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError('');
    const months = monthsKey.split(',').map(k => k.split('-').map(Number));
    Promise.all(months.map(([y, m]) => calendarService.getMonth(y, m)))
      .then(results => { if (!cancelled) setMonthData(results.flatMap(r => r.days ?? [])); })
      .catch(() => { if (!cancelled) { setMonthData([]); setLoadError('Could not load the calendar. Try again in a moment.'); } })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [monthsKey, reloadKey]);

  // Fetch day detail when selected
  useEffect(() => {
    if (!selectedDate) {
      setDayDetail(null);
      return;
    }
    setDayLoading(true);
    calendarService.getDay(selectedDate)
      .then(data => setDayDetail(data))
      .catch(() => setDayDetail(null))
      .finally(() => setDayLoading(false));
  }, [selectedDate, reloadKey]);

  // Navigation
  const prev = () => {
    if (view === 'week') {
      setWeekStart(w => new Date(w.getFullYear(), w.getMonth(), w.getDate() - 7));
      return;
    }
    if (month === 1) { setMonth(12); setYear(y => y - 1); }
    else setMonth(m => m - 1);
    setSelectedDate(null);
  };
  const next = () => {
    if (view === 'week') {
      setWeekStart(w => new Date(w.getFullYear(), w.getMonth(), w.getDate() + 7));
      return;
    }
    if (month === 12) { setMonth(1); setYear(y => y + 1); }
    else setMonth(m => m + 1);
    setSelectedDate(null);
  };
  const goToday = () => {
    setYear(today.getFullYear());
    setMonth(today.getMonth() + 1);
    setWeekStart(mondayOf(today));
    setSelectedDate(isoDate(today));
  };
  const switchView = (v: 'month' | 'week') => {
    if (v === 'week') {
      // Open the week of the selected day, or of today when it is in view.
      const focus = selectedDate ? new Date(selectedDate + 'T12:00:00')
        : (today.getFullYear() === year && today.getMonth() + 1 === month ? today : new Date(year, month - 1, 1));
      setWeekStart(mondayOf(focus));
    } else {
      setYear(weekStart.getFullYear());
      setMonth(weekStart.getMonth() + 1);
    }
    setView(v);
  };

  // Build calendar grid
  const dayMap = new Map(monthData.map(d => [d.date, d]));
  const calendarCells: (CalendarMonthDay | null)[] = [];
  if (view === 'month') {
    const daysInMonth = getDaysInMonth(year, month);
    const firstDay = getFirstDayOfMonth(year, month);
    for (let i = 0; i < firstDay; i++) calendarCells.push(null);
    for (let d = 1; d <= daysInMonth; d++) {
      const dateStr = `${year}-${String(month).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      calendarCells.push(dayMap.get(dateStr) || emptyDay(dateStr));
    }
  } else {
    for (let i = 0; i < 7; i++) {
      const dateStr = isoDate(new Date(weekStart.getFullYear(), weekStart.getMonth(), weekStart.getDate() + i));
      calendarCells.push(dayMap.get(dateStr) || emptyDay(dateStr));
    }
  }

  const todayStr = isoDate(today);
  const heading = view === 'month'
    ? `${MONTH_NAMES[month - 1]} ${year}`
    : `${weekStart.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} – ${weekEnd.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}`;
  const cellHeight = view === 'week' ? 'h-24 sm:h-40' : 'h-16 sm:h-24';

  return (
    <AdminLayout>
      <div className="flex flex-col lg:flex-row gap-6">
        {/* Calendar Grid */}
        <div className="min-w-0 flex-1">
          {/* Header */}
          <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
            <h1 className="text-2xl font-bold text-gray-900 sm:text-3xl">Calendar</h1>
            <div className="flex flex-wrap items-center gap-2">
              {isAdmin && (
                <button onClick={() => setShowEventModal(true)} className="px-3 py-1.5 rounded-lg text-sm font-medium bg-primary-600 text-white hover:bg-primary-700">
                  + Add event
                </button>
              )}
              <button onClick={() => switchView('month')} className={`px-3 py-1.5 rounded-lg text-sm font-medium ${view === 'month' ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}`}>Month</button>
              <button onClick={() => switchView('week')} className={`px-3 py-1.5 rounded-lg text-sm font-medium ${view === 'week' ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}`}>Week</button>
            </div>
          </div>

          {notice && (
            <div className="mb-4 p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg text-sm flex justify-between" role="status">
              <span>{notice}</span>
              <button onClick={() => setNotice('')} className="text-emerald-600" aria-label="Dismiss">✕</button>
            </div>
          )}

          {/* Month Navigation */}
          <div className="flex items-center justify-between mb-4 bg-white rounded-xl shadow-sm p-4">
            <button onClick={prev} aria-label="Previous" className="p-2 hover:bg-gray-100 rounded-lg transition">
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" /></svg>
            </button>
            <div className="flex items-center gap-3">
              <h2 className="text-lg font-semibold text-gray-800">{heading}</h2>
              <button onClick={goToday} className="text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50">Today</button>
            </div>
            <button onClick={next} aria-label="Next" className="p-2 hover:bg-gray-100 rounded-lg transition">
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" /></svg>
            </button>
          </div>

          {/* Calendar Grid */}
          <div className="bg-white rounded-xl shadow-sm overflow-hidden">
            {/* Day Headers */}
            <div className="grid grid-cols-7 border-b">
              {DAY_HEADERS.map(d => (
                <div key={d} className="py-3 text-center text-xs font-semibold text-gray-500 uppercase">{d}</div>
              ))}
            </div>

            {/* Day Cells */}
            {loading ? (
              <div className="p-12 text-center text-gray-400">Loading calendar...</div>
            ) : loadError ? (
              <div className="p-12 text-center text-red-600">{loadError}</div>
            ) : (
              <div className="grid grid-cols-7">
                {calendarCells.map((cell, idx) => {
                  if (!cell) return <div key={idx} className={`${cellHeight} border-b border-r bg-gray-50`} />;

                  const dayNum = parseInt(cell.date.split('-')[2]);
                  const isToday = cell.date === todayStr;
                  const isSelected = cell.date === selectedDate;
                  const hasData = cell.attendance_count > 0 || cell.activity_count > 0 || cell.incident_count > 0 || cell.medication_count > 0 || (cell.absence_count ?? 0) > 0;
                  const dayEvents = cell.events ?? [];

                  return (
                    <button
                      key={cell.date}
                      onClick={() => setSelectedDate(cell.date === selectedDate ? null : cell.date)}
                      aria-label={dayLabel(cell)}
                      aria-pressed={isSelected}
                      data-testid={`calendar-day-${cell.date}`}
                      className={`${cellHeight} min-w-0 overflow-hidden border-b border-r p-1 sm:p-2 text-left align-top hover:bg-indigo-50 transition relative ${cell.closed ? 'bg-rose-50/60' : ''} ${isSelected ? 'bg-indigo-50 ring-2 ring-indigo-500 ring-inset' : ''}`}
                    >
                      <span className={`text-sm font-medium ${isToday ? 'bg-indigo-600 text-white w-7 h-7 rounded-full inline-flex items-center justify-center' : 'text-gray-700'}`}>
                        {dayNum}
                      </span>

                      {/* Phones: dots only. Tap the day for details. */}
                      <span className="mt-1 flex flex-wrap gap-1 sm:hidden">
                        {dayEvents.length > 0 && <span className="h-2 w-2 rounded-sm bg-indigo-500" />}
                        {DAY_DOTS.filter(d => d.count(cell) > 0).map(d => <span key={d.label} className={`h-2 w-2 rounded-full ${d.color}`} />)}
                      </span>

                      {dayEvents.length > 0 && (
                        <div className="mt-1 hidden space-y-0.5 sm:block">
                          {dayEvents.slice(0, view === 'week' ? 4 : 2).map(ev => (
                            <div key={ev.id} title={ev.title} className={`text-[10px] leading-tight px-1 py-0.5 rounded border truncate ${EVENT_COLORS[ev.event_type] ?? 'bg-gray-100 text-gray-700 border-gray-200'}`}>
                              {ev.title}
                            </div>
                          ))}
                          {dayEvents.length > (view === 'week' ? 4 : 2) && (
                            <div className="text-[10px] text-gray-500">+{dayEvents.length - (view === 'week' ? 4 : 2)} more</div>
                          )}
                        </div>
                      )}

                      {hasData && (
                        <div className="mt-1 hidden space-y-0.5 sm:block">
                          {(cell.absence_count ?? 0) > 0 && (
                            <div className="text-[10px] text-amber-700 flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-amber-500 inline-block" />
                              {cell.absence_count} out
                            </div>
                          )}
                          {cell.attendance_count > 0 && (
                            <div className="text-[10px] text-gray-500 flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-blue-500 inline-block" />
                              {cell.attendance_count} present
                            </div>
                          )}
                          {cell.meal_count > 0 && (
                            <div className="text-[10px] text-gray-500 flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-green-500 inline-block" />
                              {cell.meal_count} meals
                            </div>
                          )}
                          {cell.medication_count > 0 && (
                            <div className="text-[10px] text-gray-500 flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-purple-500 inline-block" />
                              {cell.medication_count} med{cell.medication_count > 1 ? 's' : ''}
                            </div>
                          )}
                          {cell.incident_count > 0 && (
                            <div className="text-[10px] text-red-600 flex items-center gap-1 font-medium">
                              <span className="w-1.5 h-1.5 rounded-full bg-red-500 inline-block" />
                              {cell.incident_count} incident{cell.incident_count > 1 ? 's' : ''}
                            </div>
                          )}
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Legend */}
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-gray-600">
            <span className="flex items-center gap-1.5 sm:hidden"><span className="h-2 w-2 rounded-sm bg-indigo-500" /> Event</span>
            {DAY_DOTS.map(d => <span key={d.label} className="flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${d.color}`} /> {d.label}</span>)}
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded bg-rose-200" /> Closed</span>
          </div>
        </div>

        {/* Day Detail Panel */}
        <div className="w-full lg:w-96 shrink-0">
          {selectedDate && !dayLoading && !dayDetail && (
            <div className="bg-white rounded-xl shadow-sm p-6 text-center text-red-600">Could not load this day. Try again.</div>
          )}

          {selectedDate && dayLoading && (
            <div className="bg-white rounded-xl shadow-sm p-6 text-center text-gray-400">Loading day details...</div>
          )}

          {selectedDate && dayDetail && !dayLoading && (
            <div className="bg-white rounded-xl shadow-sm overflow-hidden">
              <div className="bg-indigo-600 px-5 py-4">
                <h3 className="text-white font-semibold text-lg">
                  {new Date(selectedDate + 'T12:00:00').toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}
                </h3>
                <div className="flex gap-3 mt-2 text-indigo-200 text-sm">
                  {dayDetail.closed && <><span className="text-white font-medium">Center closed</span><span>•</span></>}
                  <span>{dayDetail.summary.total_attendance} checked in</span>
                  <span>•</span>
                  <span>{dayDetail.summary.total_activities} activities</span>
                  {(dayDetail.summary.total_absences ?? 0) > 0 && <><span>•</span><span>{dayDetail.summary.total_absences} out</span></>}
                </div>
              </div>

              <div className="divide-y max-h-[600px] overflow-y-auto">
                {/* Center events */}
                {(dayDetail.events?.length ?? 0) > 0 && (
                  <div className="p-4">
                    <h4 className="text-sm font-semibold text-gray-700 mb-2">On the center calendar</h4>
                    <div className="space-y-2">
                      {dayDetail.events!.map(ev => (
                        <div key={ev.id} className={`rounded-lg border p-2 text-sm ${EVENT_COLORS[ev.event_type] ?? ''}`}>
                          <div className="flex justify-between gap-2">
                            <span className="font-medium">{ev.title}</span>
                            {isAdmin && (
                              <button onClick={() => removeEvent(ev.id, ev.title)} className="text-xs underline opacity-70 hover:opacity-100">Remove</button>
                            )}
                          </div>
                          <div className="text-xs opacity-80">
                            {EVENT_TYPE_LABELS[ev.event_type as EventType] ?? ev.event_type}
                            {ev.event_type === 'early_closure' && ev.end_time ? ` at ${fmtClock(ev.end_time)}` : ''}
                            {ev.event_type !== 'early_closure' && ev.start_time ? ` · ${fmtClock(ev.start_time)}${ev.end_time ? `–${fmtClock(ev.end_time)}` : ''}` : ''}
                            {ev.location ? ` · ${ev.location}` : ''}
                          </div>
                          {ev.description && <p className="text-xs mt-1 whitespace-pre-line">{ev.description}</p>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Reported absences */}
                <div className="p-4">
                  <div className="flex items-center justify-between mb-2">
                    <h4 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-amber-500" /> Reported absent ({dayDetail.absences?.length ?? 0})
                    </h4>
                    <button onClick={openAbsenceForm} className="text-xs text-primary-700 hover:underline">+ Record absence</button>
                  </div>
                  {(dayDetail.absences?.length ?? 0) === 0 ? (
                    <p className="text-xs text-gray-400">No one reported out.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {dayDetail.absences!.map(a => (
                        <div key={a.id} className="flex justify-between gap-2 text-sm">
                          <span className="text-gray-700">
                            {a.child_name} <span className="text-gray-500 text-xs">· {ABSENCE_REASONS[a.reason] ?? a.reason}
                            {a.start_date !== a.end_date ? ` · ${fmtDateRange(a.start_date, a.end_date)}` : ''}
                            {a.reported_by_role === 'parent' ? ' · from parent' : ''}</span>
                            {a.note && <span className="block text-xs text-gray-500">{a.note}</span>}
                          </span>
                          <button onClick={() => cancelAbsence(a.id)} className="text-xs text-gray-400 hover:text-red-600 shrink-0">Remove</button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Attendance */}
                {dayDetail.attendance.length > 0 && (
                  <div className="p-4">
                    <h4 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-blue-500" /> Attendance ({dayDetail.summary.total_attendance})
                    </h4>
                    <div className="space-y-1.5">
                      {dayDetail.attendance.map((a, i) => (
                        <div key={i} className="flex justify-between text-sm">
                          <span className="text-gray-700">{a.child_name}</span>
                          <span className="text-gray-500 text-xs">
                            {a.check_in_time}{a.check_out_time ? ` → ${a.check_out_time}` : ' (still here)'}
                            {a.is_late_pickup && <span className="ml-1 text-red-500">⚠️ Late</span>}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Activities */}
                {dayDetail.activities.length > 0 && (
                  <div className="p-4">
                    <h4 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-emerald-500" /> Activities ({dayDetail.summary.total_activities})
                    </h4>
                    <div className="space-y-1.5">
                      {dayDetail.activities.slice(0, 10).map((a, i) => (
                        <div key={i} className="flex justify-between text-sm">
                          <span className="text-gray-700">{a.child_name} — <span className="text-gray-500">{a.activity_name}</span></span>
                          <span className="text-xs text-gray-400">{a.mood && `${a.mood} `}{a.activity_type}</span>
                        </div>
                      ))}
                      {dayDetail.activities.length > 10 && (
                        <p className="text-xs text-gray-400">+ {dayDetail.activities.length - 10} more</p>
                      )}
                    </div>
                  </div>
                )}

                {/* Meals */}
                {dayDetail.meals.length > 0 && (
                  <div className="p-4">
                    <h4 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-green-500" /> Meals ({dayDetail.summary.total_meals})
                    </h4>
                    <div className="space-y-1.5">
                      {dayDetail.meals.map((m, i) => (
                        <div key={i} className="flex justify-between text-sm">
                          <span className="text-gray-700">{m.child_name} — {m.activity_name}</span>
                          <span className="text-xs text-gray-400">{m.time}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Incidents */}
                {dayDetail.incidents.length > 0 && (
                  <div className="p-4 bg-red-50">
                    <h4 className="text-sm font-semibold text-red-700 mb-2 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-red-500" /> Incidents ({dayDetail.summary.total_incidents})
                    </h4>
                    <div className="space-y-2">
                      {dayDetail.incidents.map((inc, i) => (
                        <div key={i} className="text-sm">
                          <div className="flex justify-between">
                            <span className="font-medium text-red-800">{inc.child_name}</span>
                            <span className="text-xs text-red-600 uppercase">{inc.incident_type}</span>
                          </div>
                          <p className="text-red-700 text-xs mt-0.5 line-clamp-2">{inc.description}</p>
                          <span className="text-xs text-red-500">{inc.parent_notified ? '✓ Parent notified' : '⚠ Parent NOT notified'}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Medications */}
                {dayDetail.medications.length > 0 && (
                  <div className="p-4">
                    <h4 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-purple-500" /> Medications ({dayDetail.summary.total_medications})
                    </h4>
                    <div className="space-y-1.5">
                      {dayDetail.medications.map((med, i) => (
                        <div key={i} className="text-sm">
                          <span className="text-gray-700">{med.child_name}</span>
                          <span className="text-gray-500 text-xs ml-2">{med.medication_name} ({med.dosage_given}) at {med.time}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Empty state */}
                {dayDetail.summary.total_attendance === 0 && dayDetail.summary.total_activities === 0
                  && dayDetail.summary.total_incidents === 0 && dayDetail.summary.total_medications === 0
                  && (dayDetail.events?.length ?? 0) === 0 && (

                  <div className="p-8 text-center text-gray-400">
                    <p className="text-lg">No data for this day</p>
                    <p className="text-sm mt-1">Activities will show up here once staff logs them</p>
                  </div>
                )}
              </div>
            </div>
          )}

          {!selectedDate && (
            <div className="bg-white rounded-xl shadow-sm p-6 text-center text-gray-400">
              <p className="text-lg">Pick a day to see details</p>
              <p className="text-sm mt-2">View attendance, activities, meals, incidents, and medications for any day</p>
            </div>
          )}
        </div>
      </div>
      {showEventModal && (
        <EventModal
          initialDate={selectedDate ?? todayStr}
          onClose={() => setShowEventModal(false)}
          onSaved={msg => { setShowEventModal(false); reload(msg); }}
        />
      )}
      {showAbsenceForm && (
        <AbsenceForm
          children={kids}
          initialDate={selectedDate ?? todayStr}
          title="Record an absence"
          submitLabel="Save absence"
          onClose={() => setShowAbsenceForm(false)}
          onSubmit={async data => {
            await absenceService.create(data);
            setShowAbsenceForm(false);
            reload('Absence recorded.');
          }}
        />
      )}
    </AdminLayout>
  );
};
