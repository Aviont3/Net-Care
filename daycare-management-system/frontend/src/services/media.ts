/**
 * Photos are served only through signed, expiring API links (#28), e.g.
 * "/api/v1/media/<token>". Images load from the API host, not the web host.
 */
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export const mediaSrc = (url?: string | null) =>
  url && url.startsWith('/api/') ? `${API_BASE_URL}${url}` : url ?? undefined;
