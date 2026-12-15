import api from './api';

export interface ImportRow {
  row_number: number;
  status: 'create' | 'duplicate' | 'error';
  child_name: string;
  date_of_birth: string | null;
  guardians: string[];
  messages: string[];
}

export interface ImportPreview {
  headers: string[];
  mapping: Record<string, string>;
  unmapped_headers: string[];
  required_missing: string[];
  fields: Record<string, string>;
  summary: { total_rows: number; create: number; duplicate: number; error: number };
  results: ImportRow[];
}

export interface ImportResult {
  children_created: number;
  guardians_created: number;
  guardians_linked_existing: number;
  skipped_duplicates: number;
  skipped_errors: number;
  results: ImportRow[];
}

const BASE = '/api/v1/imports/families';

const form = (file: File, mapping?: Record<string, string>) => {
  const fd = new FormData();
  fd.append('file', file);
  if (mapping && Object.keys(mapping).length) fd.append('mapping', JSON.stringify(mapping));
  return fd;
};

// The shared client defaults to JSON; multipart must be set explicitly so
// axios sends FormData as-is (the browser adds the boundary).
const multipart = { headers: { 'Content-Type': 'multipart/form-data' } };

export const familyImportService = {
  async preview(file: File, mapping?: Record<string, string>) {
    const r = await api.post<ImportPreview>(`${BASE}/preview`, form(file, mapping), multipart);
    return r.data;
  },
  async commit(file: File, mapping?: Record<string, string>) {
    const r = await api.post<ImportResult>(`${BASE}/commit`, form(file, mapping), { ...multipart, timeout: 120000 });
    return r.data;
  },
};
