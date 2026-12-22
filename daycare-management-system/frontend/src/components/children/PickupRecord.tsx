import React, { useEffect, useState } from 'react';
import { SignatureView } from '@/components/pickup/Signature';
import { fmtDateRange } from '@/services/familyCommsService';
import { LEFT_BY, pickupService, type DeskPass, type PickupRelease } from '@/services/pickupService';

const STATUS: Record<DeskPass['status'], string> = {
  requested: 'Waiting for a parent', approved: 'Signed', declined: 'Parent said no', cancelled: 'Cancelled', expired: 'Never signed',
};

/** A child's file: who parents signed for, and who actually took the child. */
export const PickupRecord: React.FC<{ childId: string }> = ({ childId }) => {
  const [record, setRecord] = useState<{ passes: DeskPass[]; releases: PickupRelease[] } | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    pickupService.record(childId).then(setRecord).catch(() => setError('Could not load the signed pickups.'));
  }, [childId]);

  if (error) return <p role="alert" className="text-sm text-red-700">{error}</p>;
  if (!record || (record.passes.length === 0 && record.releases.length === 0)) return null;

  return (
    <section aria-label="Signed pickups" className="border-t border-gray-200 pt-4">
      <h3 className="font-semibold text-gray-900">Signed pickups</h3>
      <ul className="divide-y divide-gray-100">
        {record.passes.map(p => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
            <div>
              <p className="font-medium text-gray-900">{p.person_name}{p.person_relationship && ` (${p.person_relationship})`}</p>
              <p className="text-gray-600">{fmtDateRange(p.start_date, p.end_date)}. {STATUS[p.status]}{p.signed_by && ` by ${p.signed_by}`}</p>
              {record.releases.filter(r => r.pass_id === p.id).map(r => <Release key={r.date} r={r} />)}
            </div>
            {p.signed_by && <SignatureView strokes={p.signature_strokes} name={p.signed_by} />}
          </li>
        ))}
        {record.releases.filter(r => !r.pass_id).map(r => (
          <li key={r.date} className="py-3 text-sm">
            <p className="font-medium text-gray-900">{r.person_name}</p>
            <p className="text-gray-600">Written permission on paper: {r.paper_note}</p>
            <Release r={r} />
          </li>
        ))}
      </ul>
    </section>
  );
};

const Release: React.FC<{ r: PickupRelease }> = ({ r }) => (
  <p className="text-gray-600">
    Left {fmtDateRange(r.date, r.date)} at {r.time}. {r.id_check === 'photo_id' ? 'Photo ID checked' : 'Known to staff'}
    {r.left_by && `. Left by: ${LEFT_BY[r.left_by].toLowerCase()}`}.
  </p>
);
