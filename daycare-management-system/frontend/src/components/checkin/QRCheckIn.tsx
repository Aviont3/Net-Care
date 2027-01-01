import React, { useEffect, useRef, useState } from 'react';
import { errorText } from '@/utils/errors';
import jsQR from 'jsqr';
import { attendanceService } from '@/services/attendanceService';
import { InitialsPad, type InitialsValue } from '@/components/pickup/InitialsPad';
import { CheckInInitials, initialsPayload, useCheckinInitialsRequired } from '@/components/checkin/CheckInInitials';
import { checkinCodeService, type FamilyChild, type ScannedFamily } from '@/services/checkinCodeService';

interface Props {
  onClose: () => void;
  /** Called after any check-in or check-out so the kiosk grid refreshes. */
  onChanged: () => void;
}

const nowTime = () => new Date().toTimeString().split(' ')[0];

/**
 * Kiosk QR flow (#34): scan a family's code with the camera, then check each
 * child in or out under the guardian's name. Falls back to manual entry.
 */
export const QRCheckIn: React.FC<Props> = ({ onClose, onChanged }) => {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [family, setFamily] = useState<ScannedFamily | null>(null);
  const [cameraError, setCameraError] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [facing, setFacing] = useState<'user' | 'environment'>('user');
  const [leaving, setLeaving] = useState<FamilyChild | null>(null);
  const [initials, setInitials] = useState<InitialsValue | null>(null);
  const needCheckinInitials = useCheckinInitialsRequired();
  const [arriving, setArriving] = useState<FamilyChild | null>(null);
  const scannedCode = useRef<string>(''); // kept to refresh the family after each action

  // Camera + decode loop, only while no family is shown.
  useEffect(() => {
    if (family) return;
    let stream: MediaStream | null = null;
    let timer: number | undefined;
    let stopped = false;

    const tick = async () => {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (stopped || !video || !canvas || video.readyState < 2) {
        timer = window.setTimeout(tick, 250);
        return;
      }
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) return;
      ctx.drawImage(video, 0, 0);
      const found = jsQR(ctx.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height);
      if (found?.data) {
        try {
          setError('');
          const result = await checkinCodeService.scan(found.data);
          scannedCode.current = found.data;
          setFamily(result);
          return;
        } catch (e: any) {
          setError(errorText(e, 'QR code not recognized. Use manual check-in.'));
        }
        timer = window.setTimeout(tick, 1500); // pause before trying again
        return;
      }
      timer = window.setTimeout(tick, 250);
    };

    navigator.mediaDevices?.getUserMedia({ video: { facingMode: facing } })
      .then(s => {
        stream = s;
        if (videoRef.current) {
          videoRef.current.srcObject = s;
          videoRef.current.play().catch(() => undefined);
        }
        tick();
      })
      .catch(() => setCameraError('Camera unavailable. Allow camera access, or use manual check-in.'));

    return () => {
      stopped = true;
      window.clearTimeout(timer);
      stream?.getTracks().forEach(t => t.stop());
    };
  }, [family, facing]);

  const act = async (child: FamilyChild) => {
    if (!family) return;
    setBusy(child.id);
    setError('');
    try {
      if (child.status === 'checked_in' && child.attendance_id) {
        setLeaving(child);
        setInitials(null);
        return;
      } else if (child.status === 'not_checked_in') {
        if (needCheckinInitials) { setArriving(child); return; }
        await attendanceService.checkIn({ child_id: child.id, check_in_time: nowTime(), check_in_by_name: family.parent_name });
      }
      // Re-read the family so statuses and attendance ids are current.
      setFamily(await checkinCodeService.scan(scannedCode.current));
      onChanged();
    } catch (e: any) {
      setError(errorText(e, 'Could not update attendance. Try again.'));
    } finally {
      setBusy(null);
    }
  };

  // Custody-first (#26): no check-out for a guardian who may not pick up,
  // and nothing at all for a revoked guardian.
  const blocked = (c: FamilyChild) =>
    c.access_level === 'revoked' || (c.status === 'checked_in' && c.pickup_allowed === false);

  const label = (c: FamilyChild) =>
    c.status === 'checked_in' ? 'Check out' : c.status === 'not_checked_in' ? 'Check in' : 'Picked up';

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Scan QR code">
      <div className="modal-panel max-w-lg p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-2xl font-bold text-ink">{family ? `Hi, ${family.parent_name}` : 'Scan your QR code'}</h2>
          <button type="button" onClick={onClose} className="text-muted hover:text-ink text-sm">Close</button>
        </div>

        {!family && (
          <>
            {cameraError ? (
              <p className="p-4 rounded-lg bg-yellow-50 text-yellow-800 text-sm">{cameraError}</p>
            ) : (
              <div className="relative aspect-square w-full overflow-hidden rounded-xl bg-gray-900">
                <video ref={videoRef} muted playsInline className="h-full w-full object-cover" />
                <div className="pointer-events-none absolute inset-10 rounded-2xl border-4 border-white/80" />
              </div>
            )}
            <canvas ref={canvasRef} className="hidden" />
            <p className="mt-3 text-sm text-muted text-center">
              Open the parent portal, tap <strong>Check-in QR code</strong>, and hold your phone up to the camera.
            </p>
            {!cameraError && (
              <button type="button" onClick={() => setFacing(f => (f === 'user' ? 'environment' : 'user'))}
                className="mt-2 w-full text-sm text-action hover:underline">Switch camera</button>
            )}
          </>
        )}

        {family && (
          <ul className="space-y-3">
            {family.children.length === 0 && <li className="text-muted">No children are linked to this account.</li>}
            {family.children.map(c => (
              <li key={c.id} className="flex items-center justify-between rounded-xl border border-line p-4">
                <div>
                  <p className="text-lg font-semibold text-ink">{c.first_name} {c.last_name}</p>
                  <p className="text-sm text-muted">
                    {c.status === 'checked_in' ? 'Here now' : c.status === 'checked_out' ? 'Picked up today' : 'Not here yet'}
                  </p>
                  {c.alert && <p role="alert" className="mt-1 text-sm font-semibold text-red-700">{c.alert}</p>}
                </div>
                <button type="button" onClick={() => act(c)}
                  disabled={busy !== null || c.status === 'checked_out' || blocked(c)}
                  className={`min-w-[120px] px-5 py-3 rounded-xl text-white text-lg font-semibold disabled:opacity-50 ${
                    c.status === 'checked_in' ? 'bg-orange-500 hover:bg-orange-600' : 'bg-green-600 hover:bg-green-700'
                  }`}>
                  {busy === c.id ? '…' : label(c)}
                </button>
              </li>
            ))}
          </ul>
        )}

        {arriving && family && (
          <CheckInInitials childName={arriving.first_name} onCancel={() => setArriving(null)} onConfirm={async initials => {
            await attendanceService.checkIn({
              child_id: arriving.id, check_in_time: nowTime(), check_in_by_name: family.parent_name, ...initialsPayload(initials),
            });
            setArriving(null);
            setFamily(await checkinCodeService.scan(scannedCode.current));
            onChanged();
          }} />
        )}

        {leaving && family && (
          <div className="mt-4 space-y-3 rounded-xl border-2 border-line p-4">
            <p className="text-ink">{family.parent_name}, are you picking up {leaving.first_name}?</p>
            <p className="text-ink">Write your initials to confirm you're taking {leaving.first_name} home.</p>
            <InitialsPad onChange={setInitials} />
            <button type="button" disabled={!initials || busy !== null} className="w-full rounded-control bg-action px-4 py-3 font-bold text-white"
              onClick={async () => {
                if (!leaving.attendance_id || !initials) return;
                setBusy(leaving.id);
                try {
                  await attendanceService.checkOut(leaving.attendance_id, {
                    check_out_time: nowTime(), check_out_by_name: family.parent_name, source: 'kiosk_qr',
                    ...(initials.method === 'typed'
                      ? { initials_method: 'typed' as const, initials_text: initials.text }
                      : { initials_method: 'drawn' as const, initials_strokes: initials.strokes }),
                  });
                  setLeaving(null);
                  setFamily(await checkinCodeService.scan(scannedCode.current));
                  onChanged();
                } catch (e: unknown) {
                  setError(errorText(e, `Could not check out ${leaving.first_name}. Please try again.`));
                } finally {
                  setBusy(null);
                }
              }}>
              Check out {leaving.first_name}
            </button>
          </div>
        )}

        {error && <p className="mt-4 p-3 rounded-lg bg-red-50 text-red-700 text-sm">{error}</p>}

        {family && (
          <button type="button" onClick={onClose}
            className="mt-6 w-full py-3 rounded-xl bg-canvas text-ink font-semibold hover:bg-peach-wash">Done</button>
        )}
      </div>
    </div>
  );
};
