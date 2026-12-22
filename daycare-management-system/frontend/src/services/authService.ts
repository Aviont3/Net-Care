import api from './api';
import { clearSession, getAccessToken, getRefreshToken, saveTokens } from './session';
import type { LoginRequest, AuthResponse, User } from '@/types';

export const authService = {
  // Login user
  async login(credentials: LoginRequest): Promise<AuthResponse> {
    const response = await api.post<AuthResponse>('/api/v1/auth/login', {
      email: credentials.username,
      password: credentials.password,
    });

    if (response.data.access_token) {
      saveTokens(response.data);
    }

    return response.data;
  },

  // Get current user
  async getCurrentUser(): Promise<User> {
    const response = await api.get<User>('/api/v1/auth/me');

    // Store user in localStorage
    if (response.data) {
      localStorage.setItem('user', JSON.stringify(response.data));
    }

    return response.data;
  },

  // Logout user
  logout(): void {
    const refreshToken = getRefreshToken();
    if (refreshToken) {
      // End the session on the server too. Best effort: leaving never waits for it.
      fetch(`${api.defaults.baseURL}/api/v1/auth/logout`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
        keepalive: true,
      }).catch(() => {});
    }
    clearSession();
    window.location.href = '/login';
  },

  // Check if user is authenticated
  isAuthenticated(): boolean {
    return !!getAccessToken();
  },

  // Get stored user
  getStoredUser(): User | null {
    const userJson = localStorage.getItem('user');
    if (userJson) {
      try {
        return JSON.parse(userJson);
      } catch {
        return null;
      }
    }
    return null;
  },

  // Get token
  getToken(): string | null {
    return getAccessToken();
  },
};
