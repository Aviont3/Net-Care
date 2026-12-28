/** A readable message from an API error. FastAPI sends a string, or a list of field errors. */
export function errorText(err: unknown, fallback: string): string {
  const e = err as { response?: { status?: number; data?: { detail?: unknown } }; request?: unknown };
  const detail = e?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail[0]?.msg) {
    const loc: unknown[] = Array.isArray(detail[0].loc) ? detail[0].loc : [];
    const field = [...loc].reverse().find((p): p is string => typeof p === 'string' && p !== 'body');
    const msg = String(detail[0].msg).replace(/^Value error, /, '');
    return field ? `${field.replace(/_/g, ' ')}: ${msg}` : msg;
  }
  if (!e?.response && e?.request) return 'No connection. Check your internet and try again.';
  return fallback;
}
