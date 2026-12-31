'use client';

import { useState, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { auth as authApi, adminApi } from '@/lib/api';
import { setToken, removeToken, isAuthenticated } from '@/lib/auth';
import type { User, LoginRequest, RegisterRequest, AuthToken } from '@/types';

const USER_KEY = 'wf_user';

let inflightMePromise: Promise<User> | null = null;
let cachedMe: { user: User; ts: number } | null = null;

function fetchMeDeduplicated(): Promise<User> {
  if (cachedMe && Date.now() - cachedMe.ts < 10_000) {
    return Promise.resolve(cachedMe.user);
  }
  if (!inflightMePromise) {
    inflightMePromise = authApi
      .me()
      .then((res) => {
        cachedMe = { user: res.data, ts: Date.now() };
        return res.data;
      })
      .finally(() => {
        inflightMePromise = null;
      });
  }
  return inflightMePromise;
}

export function useAuth() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isAuthenticated()) {
      const stored = localStorage.getItem(USER_KEY);
      if (stored) {
        try {
          setUser(JSON.parse(stored));
        } catch {
          localStorage.removeItem(USER_KEY);
        }
      }
      fetchMeDeduplicated()
        .then((meUser) => {
          setUser(meUser);
          localStorage.setItem(USER_KEY, JSON.stringify(meUser));
        })
        .catch(() => {
          // Keep stored user if /auth/me fails transiently
        });
    }
    setIsLoading(false);
  }, []);

  const login = useCallback(
    async (data: LoginRequest) => {
      setIsLoading(true);
      setError(null);
      try {
        cachedMe = null;
        inflightMePromise = null;
        const tokenRes = await authApi.login(data);
        setToken(tokenRes.data.access_token);

        let userObj: User = {
          id: '',
          email: data.email,
          full_name: data.email.split('@')[0],
          is_active: true,
          role: 'USER',
          created_at: new Date().toISOString(),
        };

        try {
          const meRes = await authApi.me();
          userObj = meRes.data;
        } catch {
          const existing = localStorage.getItem(USER_KEY);
          if (existing) {
            try {
              const parsed = JSON.parse(existing) as User;
              if (parsed.email === data.email) userObj = parsed;
            } catch {
              // ignore
            }
          }
        }

        setUser(userObj);
        localStorage.setItem(USER_KEY, JSON.stringify(userObj));
        router.push('/dashboard');
      } catch (err: unknown) {
        const msg =
          (err as { response?: { data?: { detail?: string } } })?.response?.data
            ?.detail || 'Login failed. Please check your credentials.';
        setError(msg);
        throw err;
      } finally {
        setIsLoading(false);
      }
    },
    [router]
  );

  const adminLogin = useCallback(
    async (data: LoginRequest) => {
      setIsLoading(true);
      setError(null);
      try {
        cachedMe = null;
        inflightMePromise = null;
        const tokenRes = await adminApi.login(data);
        setToken(tokenRes.data.access_token);

        const meRes = await authApi.me();
        if (meRes.data.role !== 'ADMIN') {
          removeToken();
          localStorage.removeItem(USER_KEY);
          setUser(null);
          throw new Error('Administrator privileges required.');
        }

        setUser(meRes.data);
        localStorage.setItem(USER_KEY, JSON.stringify(meRes.data));
        router.push('/admin');
      } catch (err: unknown) {
        const msg =
          (err as { response?: { data?: { detail?: string } } })?.response?.data
            ?.detail ||
          (err instanceof Error ? err.message : 'Admin login failed.');
        setError(msg);
        throw err;
      } finally {
        setIsLoading(false);
      }
    },
    [router]
  );

  const register = useCallback(
    async (data: RegisterRequest) => {
      setIsLoading(true);
      setError(null);
      try {
        cachedMe = null;
        inflightMePromise = null;
        const regRes = await authApi.register(data);
        const maybeToken = regRes.data as AuthToken;

        let accessToken = maybeToken?.access_token;
        let userObj: User = {
          id: (regRes.data as User)?.id || '',
          email: data.email,
          full_name: data.full_name,
          is_active: true,
          role: (regRes.data as User)?.role || 'USER',
          created_at: (regRes.data as User)?.created_at || new Date().toISOString(),
        };

        if (!accessToken) {
          const loginRes = await authApi.login({
            email: data.email,
            password: data.password,
          });
          accessToken = loginRes.data.access_token;
        }

        setToken(accessToken);
        try {
          const meRes = await authApi.me();
          userObj = meRes.data;
        } catch {
          // keep constructed userObj
        }
        setUser(userObj);
        localStorage.setItem(USER_KEY, JSON.stringify(userObj));
        router.push('/dashboard');
      } catch (err: unknown) {
        const msg =
          (err as { response?: { data?: { detail?: string } } })?.response?.data
            ?.detail || 'Registration failed. Please try again.';
        setError(msg);
        throw err;
      } finally {
        setIsLoading(false);
      }
    },
    [router]
  );

  const updateLocalUser = useCallback((updates: Partial<User>) => {
    setUser((prev) => {
      if (!prev) return prev;
      const updated = { ...prev, ...updates };
      localStorage.setItem(USER_KEY, JSON.stringify(updated));
      return updated;
    });
  }, []);

  const updateProfile = useCallback(
    async (data: { full_name?: string; email?: string }) => {
      const res = await authApi.updateProfile(data);
      setUser(res.data);
      localStorage.setItem(USER_KEY, JSON.stringify(res.data));
      return res.data;
    },
    []
  );

  const changePassword = useCallback(
    async (data: { current_password: string; new_password: string }) => {
      const res = await authApi.changePassword(data);
      return res.data;
    },
    []
  );

  const deleteAccount = useCallback(async () => {
    await authApi.deleteAccount();
    cachedMe = null;
    inflightMePromise = null;
    removeToken();
    localStorage.removeItem(USER_KEY);
    setUser(null);
    router.push('/login');
  }, [router]);

  const logout = useCallback(() => {
    if (user?.role === 'ADMIN') {
      adminApi.logout();
    } else {
      authApi.logout();
    }
    cachedMe = null;
    inflightMePromise = null;
    removeToken();
    localStorage.removeItem(USER_KEY);
    setUser(null);
    router.push('/login');
  }, [router, user?.role]);

  return {
    user,
    isLoading,
    error,
    isAuthenticated: !!user,
    isAdmin: user?.role === 'ADMIN',
    login,
    adminLogin,
    logout,
    register,
    updateLocalUser,
    updateProfile,
    changePassword,
    deleteAccount,
  };
}
