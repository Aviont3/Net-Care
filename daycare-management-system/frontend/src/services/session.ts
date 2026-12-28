/** Where the signed-in session is kept in the browser. */
const ACCESS = 'access_token';
const REFRESH = 'refresh_token';

export const getAccessToken = () => localStorage.getItem(ACCESS);
export const getRefreshToken = () => localStorage.getItem(REFRESH);

export function saveTokens(tokens: { access_token: string; refresh_token?: string }): void {
  localStorage.setItem(ACCESS, tokens.access_token);
  if (tokens.refresh_token) localStorage.setItem(REFRESH, tokens.refresh_token);
}

export function clearSession(): void {
  localStorage.removeItem(ACCESS);
  localStorage.removeItem(REFRESH);
  localStorage.removeItem('user');
}
