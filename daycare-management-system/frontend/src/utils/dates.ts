/**
 * Calendar-day helpers.
 *
 * The API sends dates like birthdays and attendance days as "YYYY-MM-DD".
 * `new Date("2026-12-22")` reads that as midnight UTC, which is the evening of
 * the 21st in Chicago, and `toISOString()` has the same problem in reverse.
 * Use these helpers for any date without a time.
 */

const pad = (n: number) => String(n).padStart(2, '0');

/** A Date as "YYYY-MM-DD" in the viewer's own time zone. */
export const toDay = (d: Date): string => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** Today as "YYYY-MM-DD" in the viewer's own time zone. */
export const localToday = (): string => toDay(new Date());

/** The time now as "HH:MM". */
export const localTime = (): string => {
  const d = new Date();
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

/** "YYYY-MM-DD" as local midnight. A trailing time, if any, is ignored. */
export const parseDay = (day: string): Date => {
  const [y, m, d] = day.slice(0, 10).split('-').map(Number);
  return new Date(y, m - 1, d);
};

export const fmtDay = (
  day?: string | null,
  options: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric', year: 'numeric' },
): string => (day ? parseDay(day).toLocaleDateString('en-US', options) : '');

/** Whole days from today: 0 is today, negative is past. */
export const daysUntil = (day: string): number =>
  Math.round((parseDay(day).getTime() - parseDay(localToday()).getTime()) / 86400000);

/** "07:52:00" as "7:52 AM". */
export const fmtTime = (time?: string | null): string => {
  if (!time) return '—';
  const [h, m] = time.split(':').map(Number);
  return `${h % 12 || 12}:${pad(m)} ${h < 12 ? 'AM' : 'PM'}`;
};

/** Age in months under two years old, then in years. */
export const ageLabel = (dateOfBirth: string): string => {
  const born = parseDay(dateOfBirth);
  const now = new Date();
  let months = (now.getFullYear() - born.getFullYear()) * 12 + now.getMonth() - born.getMonth();
  if (now.getDate() < born.getDate()) months -= 1;
  months = Math.max(months, 0);
  if (months < 24) return `${months} month${months === 1 ? '' : 's'}`;
  return `${Math.floor(months / 12)} years`;
};
