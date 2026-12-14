import api from './api';

export const dataExportService = {
  /** Downloads every record as a ZIP of CSVs (admin only) and saves it. */
  async downloadFullExport() {
    const r = await api.get<Blob>('/api/v1/data-export/full', { responseType: 'blob', timeout: 120000 });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = `netcare-export-${new Date().toISOString().slice(0, 10)}.zip`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
