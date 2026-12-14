import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';
import { checkinCodeService } from '@/services/checkinCodeService';

/** Parent portal card: the family's QR code to show at the kiosk (#34). */
export const MyCheckinQR: React.FC = () => {
  const [open, setOpen] = useState(false);
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open || src) return;
    checkinCodeService.getMine()
      .then(c => QRCode.toDataURL(c.qr_payload, { width: 512, margin: 2, errorCorrectionLevel: 'M' }))
      .then(setSrc)
      .catch(() => setError('Could not load your check-in code.'));
  }, [open, src]);

  return (
    <div className="mb-4 bg-white rounded-2xl shadow-sm border border-gray-100">
      <button type="button" onClick={() => setOpen(o => !o)}
        className="w-full px-4 py-4 flex items-center justify-between text-left">
        <span>
          <span className="block font-semibold text-gray-900">Check-in QR code</span>
          <span className="block text-sm text-gray-500">Show this at the front desk kiosk</span>
        </span>
        <span className="text-primary-600 text-sm font-medium">{open ? 'Hide' : 'Show'}</span>
      </button>
      {open && (
        <div className="px-4 pb-5 flex flex-col items-center">
          {error && <p className="text-sm text-red-700">{error}</p>}
          {!error && !src && <div className="h-64 w-64 animate-pulse rounded-xl bg-gray-100" />}
          {src && <img src={src} alt="Your family check-in QR code" className="h-64 w-64" />}
          <p className="mt-3 text-xs text-gray-500 text-center">
            Turn your screen brightness up. Lost your phone? Ask the front desk for a new code.
          </p>
        </div>
      )}
    </div>
  );
};
