import React, { useState } from 'react';
import {
  centerEventService, EVENT_TYPE_LABELS, type CenterEvent, type EventType,
} from '@/services/familyCommsService';

interface Props {
  initialDate: string;
  onClose: () => void;
  onSaved: (msg: string) => void;
}

const field = 'block w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-primary-500 focus:border-primary-500';

/** Admin: add a holiday, closure, field trip or event to the center calendar. */
export const EventModal: React.FC<Props> = ({ initialDate, onClose, onSaved }) => {
  const [title, setTitle] = useState('');
  const [eventType, setEventType] = useState<EventType>('event');
  const [startDate, setStartDate] = useState(initialDate);
  const [endDate, setEndDate] = useState(initialDate);
  const [startTime, setStartTime] = useState('');
  const [endTime, setEndTime] = useState('');
  const [location, setLocation] = useState('');
  const [description, setDescription] = useState('');
  const [notify, setNotify] = useState(true);
  const [sendEmail, setSendEmail] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const allDay = eventType === 'holiday' || eventType === 'closure';

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!title.trim()) { setError('Give the event a title.'); return; }
    if (eventType === 'early_closure' && !endTime) { setError('Set the time the center closes.'); return; }
    setSaving(true);
    try {
      const res = await centerEventService.create({
        title: title.trim(),
        event_type: eventType,
        start_date: startDate,
        end_date: endDate < startDate ? startDate : endDate,
        start_time: allDay || eventType === 'early_closure' ? null : (startTime || null),
        end_time: allDay ? null : (endTime || null),
        location: location.trim() || undefined,
        description: description.trim() || undefined,
        notify_parents: notify,
        send_email: notify && sendEmail,
      });
      const parts = [`Added "${res.title}" to the calendar.`];
      if (res.announcement_id) parts.push('Parents got an alert in the app.');
      if (typeof res.emailed === 'number') parts.push(`${res.emailed} email(s) sent.`);
      onSaved(parts.join(' '));
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not save the event. Check the dates and try again.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-label="Add calendar event">
      <form onSubmit={submit} className="bg-white rounded-xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        <div className="px-5 py-4 border-b flex items-center justify-between">
          <h3 className="text-lg font-semibold text-gray-900">Add to the center calendar</h3>
          <button type="button" onClick={onClose} className="text-gray-400 hover:text-gray-600" aria-label="Close">✕</button>
        </div>
        <div className="p-5 space-y-4">
          {error && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{error}</div>}
          <div>
            <label htmlFor="ev-title" className="block text-sm font-medium text-gray-700 mb-1">Title</label>
            <input id="ev-title" className={field} value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Thanksgiving, Zoo field trip" />
          </div>
          <div>
            <label htmlFor="ev-type" className="block text-sm font-medium text-gray-700 mb-1">Type</label>
            <select id="ev-type" className={field} value={eventType} onChange={e => setEventType(e.target.value as EventType)}>
              {Object.entries(EVENT_TYPE_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
            {allDay && <p className="text-xs text-gray-500 mt-1">The center is marked closed on these days.</p>}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="ev-start" className="block text-sm font-medium text-gray-700 mb-1">From</label>
              <input id="ev-start" type="date" className={field} value={startDate} onChange={e => { setStartDate(e.target.value); if (endDate < e.target.value) setEndDate(e.target.value); }} />
            </div>
            <div>
              <label htmlFor="ev-end" className="block text-sm font-medium text-gray-700 mb-1">To</label>
              <input id="ev-end" type="date" className={field} min={startDate} value={endDate} onChange={e => setEndDate(e.target.value)} />
            </div>
          </div>
          {!allDay && (
            <div className="grid grid-cols-2 gap-3">
              {eventType !== 'early_closure' && (
                <div>
                  <label htmlFor="ev-st" className="block text-sm font-medium text-gray-700 mb-1">Starts (optional)</label>
                  <input id="ev-st" type="time" className={field} value={startTime} onChange={e => setStartTime(e.target.value)} />
                </div>
              )}
              <div>
                <label htmlFor="ev-et" className="block text-sm font-medium text-gray-700 mb-1">{eventType === 'early_closure' ? 'Center closes at' : 'Ends (optional)'}</label>
                <input id="ev-et" type="time" className={field} value={endTime} onChange={e => setEndTime(e.target.value)} />
              </div>
            </div>
          )}
          {(eventType === 'field_trip' || eventType === 'event') && (
            <div>
              <label htmlFor="ev-loc" className="block text-sm font-medium text-gray-700 mb-1">Location (optional)</label>
              <input id="ev-loc" className={field} value={location} onChange={e => setLocation(e.target.value)} />
            </div>
          )}
          <div>
            <label htmlFor="ev-desc" className="block text-sm font-medium text-gray-700 mb-1">Details for parents (optional)</label>
            <textarea id="ev-desc" rows={3} className={field} value={description} onChange={e => setDescription(e.target.value)} placeholder="What to pack, permission slips, pickup changes..." />
          </div>
          <div className="space-y-2 bg-gray-50 rounded-lg p-3">
            <label className="flex items-center gap-2 text-sm text-gray-800">
              <input type="checkbox" checked={notify} onChange={e => setNotify(e.target.checked)} />
              Also post an alert to parents
            </label>
            <label className={`flex items-center gap-2 text-sm ${notify ? 'text-gray-800' : 'text-gray-400'}`}>
              <input type="checkbox" disabled={!notify} checked={notify && sendEmail} onChange={e => setSendEmail(e.target.checked)} />
              Email the alert to every family too
            </label>
          </div>
        </div>
        <div className="px-5 py-4 border-t flex justify-end gap-2">
          <button type="button" onClick={onClose} className="px-4 py-2 text-sm rounded-md border border-gray-300 text-gray-700 hover:bg-gray-50">Cancel</button>
          <button type="submit" disabled={saving} className="px-4 py-2 text-sm rounded-md bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-50">
            {saving ? 'Saving…' : 'Add to calendar'}
          </button>
        </div>
      </form>
    </div>
  );
};

export type { CenterEvent };
