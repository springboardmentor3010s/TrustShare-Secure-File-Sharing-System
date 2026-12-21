import React, {createContext, useCallback, useContext, useEffect, useState} from 'react';
import {
  apiClient,
  registerRefreshHandler,
  setAccessToken,
} from '../services/apiClient';
import type {TokenResponse, User} from '../types/api';

interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (fullName: string, email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({children}: {children: React.ReactNode}) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const attemptRefresh = useCallback(async (): Promise<string | null> => {
    try {
      const res = await apiClient.post<TokenResponse>('/auth/refresh', {});
      setAccessToken(res.data.access_token);
      setUser(res.data.user);
      return res.data.access_token;
    } catch {
      setAccessToken(null);
      setUser(null);
      return null;
    }
  }, []);

  useEffect(() => {
    registerRefreshHandler(attemptRefresh);
    let active = true;
    (async () => {
      await attemptRefresh();
      if (active) {
        setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [attemptRefresh]);

  const login = useCallback(async (email: string, password: string): Promise<User> => {
    const res = await apiClient.post<TokenResponse>('/auth/login', {email, password});
    setAccessToken(res.data.access_token);
    setUser(res.data.user);
    return res.data.user;
  }, []);

  const register = useCallback(
    async (fullName: string, email: string, password: string): Promise<User> => {
      const res = await apiClient.post<TokenResponse>('/auth/register', {
        full_name: fullName,
        email,
        password,
      });
      setAccessToken(res.data.access_token);
      setUser(res.data.user);
      return res.data.user;
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      await apiClient.post('/auth/logout', {});
    } catch {
      // Ignore network errors during logout cleanup
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const res = await apiClient.get<User>('/users/me');
    setUser(res.data);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: Boolean(user),
        isLoading,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}
