import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import type { User, LoginRequest } from '@/types';
import { notificationService } from '@/services/notificationService';
import { authService } from '@/services/authService';

interface AuthContextType {
  user: User | null;
  loading: boolean;
  login: (credentials: LoginRequest) => Promise<void>;
  /** keepDevice: leave push on (idle sign-out); a real sign-out forgets the device. */
  logout: (opts?: { keepDevice?: boolean }) => void;
  isAuthenticated: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

interface AuthProviderProps {
  children: ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check if user is already logged in
    const initAuth = async () => {
      if (authService.isAuthenticated()) {
        try {
          const currentUser = await authService.getCurrentUser();
          setUser(currentUser);
        } catch (error) {
          // An ended session already went to /login from the API layer. Anything
          // else is a server or connection problem, not a reason to sign out.
          console.error('Failed to fetch user:', error);
          if (authService.isAuthenticated()) setUser(authService.getStoredUser());
        }
      }
      setLoading(false);
    };

    initAuth();
  }, []);

  const login = async (credentials: LoginRequest) => {
    setLoading(true);
    try {
      await authService.login(credentials);
      const currentUser = await authService.getCurrentUser();
      setUser(currentUser);
    } catch (error) {
      setLoading(false);
      throw error;
    }
    setLoading(false);
  };

  const logout = (opts?: { keepDevice?: boolean }) => {
    // Unregister this device for push first, so a shared phone or tablet stops
    // getting this account's notifications (#38). Capped at ~1.5 s. The idle
    // sign-out keeps it: it's the same person's device, just locked.
    const forget = opts?.keepDevice ? Promise.resolve() : notificationService.forgetDevice(user?.role);
    forget.finally(() => {
      authService.logout();
      setUser(null);
    });
  };

  const value = {
    user,
    loading,
    login,
    logout,
    isAuthenticated: !!user,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
