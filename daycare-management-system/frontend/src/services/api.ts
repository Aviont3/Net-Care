import axios, { AxiosError, AxiosInstance, AxiosRequestConfig, AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import type { ApiError } from '@/types';
import { clearSession, getAccessToken, getRefreshToken, saveTokens } from './session';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

// Create axios instance
const api: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

// Request interceptor - add auth token to requests
api.interceptors.request.use(
  (config) => {
    const token = getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

/**
 * Access tokens are short-lived. When one expires, trade the refresh token for
 * a new pair and carry on. A refresh token works only once, so parallel
 * requests share one renewal and other tabs wait for it (Web Locks).
 *
 * Resolves to false when the session is over, and rejects on a connection
 * problem, which must not sign anyone out.
 */
let renewing: Promise<boolean> | null = null;

async function renew(staleToken: string | null): Promise<boolean> {
  // Another tab may have renewed while this one waited.
  const current = getAccessToken();
  if (current && current !== staleToken) return true;
  const refreshToken = getRefreshToken();
  if (!refreshToken) return false;
  try {
    const { data } = await axios.post(
      `${API_BASE_URL}/api/v1/auth/refresh`,
      { refresh_token: refreshToken },
      { timeout: 15000 },
    );
    // Signed out while the request was in flight: stay signed out.
    if (getRefreshToken() !== refreshToken) return !!getAccessToken();
    saveTokens(data);
    return true;
  } catch (error) {
    if ((error as AxiosError).response?.status === 401) return false;
    throw error;
  }
}

function renewSession(staleToken: string | null): Promise<boolean> {
  if (!renewing) {
    const run = () => renew(staleToken);
    renewing = Promise.resolve(navigator.locks ? navigator.locks.request('netcare:session', run) : run())
      .finally(() => { renewing = null; });
  }
  return renewing;
}

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean };

// Response interceptor - renew expired sessions, log other errors
api.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error: AxiosError<ApiError>) => {
    const config = error.config as RetriableConfig | undefined;
    const status = error.response?.status;

    // A wrong password also answers 401; the login page shows that itself.
    if (status === 401 && config && !config.url?.includes('/auth/login')) {
      if (!config._retried) {
        const sent = String(config.headers?.Authorization ?? '').replace(/^Bearer /, '') || null;
        if (await renewSession(sent)) {
          config._retried = true;
          return api.request(config);
        }
      }
      const hadSession = !!getAccessToken();
      clearSession();
      if (hadSession && window.location.pathname !== '/login') {
        window.location.href = '/login?reason=expired';
      }
    } else if (error.response) {
      console.error(`API error ${status}:`, error.response.data);
    } else {
      console.error('Network error:', error.message);
    }

    return Promise.reject(error);
  }
);

// Generic API request function
export async function apiRequest<T>(config: AxiosRequestConfig): Promise<T> {
  const response = await api.request<T>(config);
  return response.data;
}

export default api;
