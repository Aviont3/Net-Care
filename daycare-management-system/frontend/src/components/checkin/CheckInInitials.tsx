import React, { useEffect, useState } from 'react';
import { InitialsPad, type InitialsValue } from '@/components/pickup/InitialsPad';
import api from '@/services/api';

export function useCheckinInitialsRequired() {
  const [required, setRequired] = useState(false);
  useEffect(() => {
    api.get('/api/v1/attendance/initials-settings')
      .then(r => setRequired(Boolean(r.data.require_checkin_initials)))
      .catch(() => setRequired(false));
  }, []);
  return required;
}

export const CheckInInitials: React.FC<{
  childName: string;
  onCancel: () => void;
  onConfirm: (initials: InitialsValue) => void;
}> = ({ childName, onCancel, onConfirm }) => {
  const [initials, setInitials] = useState<InitialsValue | null>(null);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" aria-label="Check-in initials">
      <div className="w-full max-w-lg space-y-4 rounded-card border-2 border-line bg-white p-6">
        <h2 className="text-2xl font-extrabold text-ink">Check in {childName}</h2>
        <p className="text-ink">Write your initials to confirm you are dropping off {childName}.</p>
        <InitialsPad onChange={setInitials} />
        <button type="button" className="ui-btn-primary w-full" disabled={!initials} onClick={() => initials && onConfirm(initials)}>
          Check in {childName}
        </button>
        <button type="button" className="ui-btn-ghost w-full" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
};

export function initialsPayload(initials: InitialsValue) {
  return initials.method === 'typed'
    ? { initials_method: 'typed' as const, initials_text: initials.text }
    : { initials_method: 'drawn' as const, initials_strokes: initials.strokes };
}
