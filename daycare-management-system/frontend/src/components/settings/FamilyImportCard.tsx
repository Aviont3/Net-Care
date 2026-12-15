import React, { useState } from 'react';
import { familyImportService, type ImportPreview, type ImportResult, type ImportRow } from '@/services/familyImportService';

const STATUS: Record<ImportRow['status'], { label: string; cls: string }> = {
  create: { label: 'Will import', cls: 'bg-green-100 text-green-700' },
  duplicate: { label: 'Already here', cls: 'bg-gray-100 text-gray-700' },
  error: { label: 'Needs fixing', cls: 'bg-red-100 text-red-700' },
};

const errorText = (e: any, fallback: string) => e?.response?.data?.detail ?? fallback;

/**
 * Import children, guardians and emergency contacts from another app's CSV
 * export (brightwheel, Procare, a spreadsheet). Preview first; nothing is
 * saved until "Import" is pressed.
 */
export const FamilyImportCard: React.FC = () => {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [result, setResult] = useState<ImportResult | null>(null);
  const [showColumns, setShowColumns] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const runPreview = async (f: File, m?: Record<string, string>) => {
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const p = await familyImportService.preview(f, m);
      setPreview(p);
      setMapping(p.mapping);
      if (p.required_missing.length) setShowColumns(true);
    } catch (e) {
      setPreview(null);
      setError(errorText(e, 'Could not read that file.'));
    } finally {
      setBusy(false);
    }
  };

  const onFile = (f: File | null) => {
    setFile(f);
    setPreview(null);
    setResult(null);
    setMapping({});
    if (f) runPreview(f);
  };

  const onMap = (field: string, header: string) => {
    const next = { ...mapping };
    if (header) next[field] = header; else delete next[field];
    setMapping(next);
    if (file) runPreview(file, next);
  };

  const onImport = async () => {
    if (!file || !preview) return;
    setBusy(true);
    setError('');
    try {
      const r = await familyImportService.commit(file, mapping);
      setResult(r);
      setPreview(null);
    } catch (e) {
      setError(errorText(e, 'Import failed. Nothing was saved.'));
    } finally {
      setBusy(false);
    }
  };

  const problems = preview?.results.filter(r => r.status !== 'create') ?? [];

  return (
    <section className="max-w-4xl bg-white rounded-xl border border-gray-100 shadow-sm p-6">
      <h2 className="text-lg font-semibold text-gray-900">Import families</h2>
      <p className="mt-1 text-sm text-gray-600">
        Moving from brightwheel, Procare or a spreadsheet? Upload a CSV export of your children and guardians.
        You'll see exactly what will be imported before anything is saved. Children already in Net Care
        (same name and date of birth) are skipped, and siblings share guardian records.
      </p>

      <label className="mt-4 block">
        <span className="sr-only">CSV file</span>
        <input type="file" accept=".csv,text/csv" disabled={busy}
          onChange={e => onFile(e.target.files?.[0] ?? null)}
          className="block w-full text-sm text-gray-700 file:mr-4 file:rounded-lg file:border-0 file:bg-primary-50 file:px-4 file:py-2 file:text-sm file:font-medium file:text-primary-700 hover:file:bg-primary-100" />
      </label>

      {busy && <p className="mt-3 text-sm text-gray-500">Working…</p>}
      {error && <p className="mt-3 text-sm text-red-700">{error}</p>}

      {result && (
        <div className="mt-4 rounded-lg bg-green-50 border border-green-200 p-4 text-sm text-green-800">
          Imported {result.children_created} child{result.children_created === 1 ? '' : 'ren'} and{' '}
          {result.guardians_created} new guardian{result.guardians_created === 1 ? '' : 's'}
          {result.guardians_linked_existing > 0 && ` (${result.guardians_linked_existing} linked to existing guardians)`}.
          {(result.skipped_duplicates + result.skipped_errors) > 0 &&
            ` Skipped ${result.skipped_duplicates} already in Net Care and ${result.skipped_errors} with errors.`}
        </div>
      )}

      {preview && (
        <div className="mt-5">
          <div className="flex flex-wrap gap-2 text-sm">
            <span className="rounded-full bg-green-100 px-3 py-1 text-green-700">{preview.summary.create} to import</span>
            <span className="rounded-full bg-gray-100 px-3 py-1 text-gray-700">{preview.summary.duplicate} already here</span>
            <span className="rounded-full bg-red-100 px-3 py-1 text-red-700">{preview.summary.error} need fixing</span>
          </div>

          {preview.required_missing.length > 0 && (
            <p className="mt-3 text-sm text-red-700">
              Couldn't find these columns: {preview.required_missing.join(', ')}. Match them below.
            </p>
          )}

          <button type="button" onClick={() => setShowColumns(s => !s)} className="mt-3 text-sm font-medium text-primary-600 hover:underline">
            {showColumns ? 'Hide column matching' : 'Check column matching'}
          </button>
          {showColumns && (
            <div className="mt-3 grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
              {Object.entries(preview.fields).map(([field, label]) => (
                <label key={field} className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-gray-700">{label}</span>
                  <select value={mapping[field] ?? ''} onChange={e => onMap(field, e.target.value)} disabled={busy}
                    className="w-48 rounded-lg border-gray-300 text-sm">
                    <option value="">(not in file)</option>
                    {preview.headers.map(h => <option key={h} value={h}>{h}</option>)}
                  </select>
                </label>
              ))}
            </div>
          )}

          <div className="mt-4 max-h-80 overflow-auto rounded-lg border border-gray-100">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-gray-50">
                <tr className="text-left text-gray-500">
                  <th className="px-3 py-2 font-medium">Row</th>
                  <th className="px-3 py-2 font-medium">Child</th>
                  <th className="px-3 py-2 font-medium">Born</th>
                  <th className="px-3 py-2 font-medium">Guardians</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {[...problems, ...preview.results.filter(r => r.status === 'create')].map(r => (
                  <tr key={r.row_number} className="border-t border-gray-100 align-top">
                    <td className="px-3 py-2 tabular-nums text-gray-500">{r.row_number}</td>
                    <td className="px-3 py-2">{r.child_name || <span className="text-gray-400">(no name)</span>}</td>
                    <td className="px-3 py-2 tabular-nums">{r.date_of_birth ?? ''}</td>
                    <td className="px-3 py-2">{r.guardians.join(', ')}</td>
                    <td className="px-3 py-2">
                      <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS[r.status].cls}`}>{STATUS[r.status].label}</span>
                      {r.messages.map((m, i) => <p key={i} className="mt-1 text-xs text-gray-600">{m}</p>)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <button type="button" onClick={onImport}
            disabled={busy || preview.summary.create === 0 || preview.required_missing.length > 0}
            className="mt-4 px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
            Import {preview.summary.create} child{preview.summary.create === 1 ? '' : 'ren'}
          </button>
          {preview.summary.error > 0 && (
            <p className="mt-2 text-xs text-gray-500">Rows that need fixing are skipped. Fix them in the file and upload it again; imported children won't be duplicated.</p>
          )}
        </div>
      )}
    </section>
  );
};
