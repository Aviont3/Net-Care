import React, { useState } from 'react';
import { AdminLayout } from '@/components/layout/AdminLayout';
import { dataExportService } from '@/services/dataExportService';
import { FamilyImportCard } from '@/components/settings/FamilyImportCard';
import { AccessLogCard } from '@/components/settings/AccessLogCard';
import { StaffAccountsCard } from '@/components/settings/StaffAccountsCard';
import { PlanCard } from '@/components/settings/PlanCard';

export const SettingsPage: React.FC = () => {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const handleExport = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await dataExportService.downloadFullExport();
      setMessage({ ok: true, text: 'Export downloaded.' });
    } catch {
      setMessage({ ok: false, text: 'Could not create the export. Please try again.' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <AdminLayout>
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-gray-900">Settings</h1>
        <p className="mt-1 text-gray-600">Manage your center's data and your Net Care plan.</p>
      </div>

      <PlanCard />

      <div className="mt-6">
        <StaffAccountsCard />
      </div>

      <section className="mt-6 max-w-2xl bg-white rounded-xl border border-gray-100 shadow-sm p-6">
        <h2 className="text-lg font-semibold text-gray-900">Your data</h2>
        <p className="mt-1 text-sm text-gray-600">
          Your records belong to you. Download everything at any time as a ZIP of spreadsheet (CSV) files:
          children, families, attendance, activities and meals, incidents, medications, compliance records and CACFP claims.
        </p>
        <p className="mt-2 text-xs text-gray-500">Passwords, login tokens and check-in codes are never included.</p>
        {message && (
          <p className={`mt-4 text-sm ${message.ok ? 'text-green-700' : 'text-red-700'}`}>{message.text}</p>
        )}
        <button type="button" onClick={handleExport} disabled={busy}
          className="mt-4 px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
          {busy ? 'Preparing export…' : 'Export all data'}
        </button>
      </section>

      <div className="mt-6">
        <FamilyImportCard />
      </div>

      <div className="mt-6">
        <AccessLogCard />
      </div>
    </AdminLayout>
  );
};
