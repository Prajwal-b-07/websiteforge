'use client';

import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { auth as authApi, themesApi } from '@/lib/api';
import { isAuthenticated } from '@/lib/auth';
import type { PublicConfig, PlatformTheme } from '@/types';

export type AppThemeMode = 'light' | 'dark';
export type SurfaceMode = 'deep-space' | 'midnight';

export interface ThemePreset {
  id: string;
  name: string;
  description: string;
  surfaceMode: SurfaceMode;
  bgMain: string;
  bgSecondary: string;
  bgCard: string;
  primary: string;
  secondary: string;
  accent: string;
  glowIntensity: number;
}

export const THEME_PRESETS: ThemePreset[] = [
  {
    id: 'pearl-violet',
    name: 'Pearl Violet',
    description: 'Signature pearl-white & electric-violet futuristic studio theme',
    surfaceMode: 'deep-space',
    bgMain: '#FAFAFC',
    bgSecondary: '#F1F2F7',
    bgCard: '#FFFFFF',
    primary: '#7657F6',
    secondary: '#A78BFA',
    accent: '#B9DDFE',
    glowIntensity: 0.25,
  },
  {
    id: 'midnight-violet',
    name: 'Charcoal Violet',
    description: 'Deep charcoal & midnight graphite surfaces with electric violet highlights',
    surfaceMode: 'midnight',
    bgMain: '#101014',
    bgSecondary: '#17171F',
    bgCard: '#1E1E28',
    primary: '#9675FF',
    secondary: '#B7A1FF',
    accent: '#83C8FF',
    glowIntensity: 0.35,
  },
  {
    id: 'neon-cyber',
    name: 'Electric Azure',
    description: 'Clean slate surfaces with azure blue & soft sky highlights',
    surfaceMode: 'deep-space',
    bgMain: '#101014',
    bgSecondary: '#17171F',
    bgCard: '#1E1E28',
    primary: '#2563EB',
    secondary: '#83C8FF',
    accent: '#9675FF',
    glowIntensity: 0.35,
  },
  {
    id: 'matrix-emerald',
    name: 'Emerald Studio',
    description: 'Crisp studio surfaces paired with emerald & violet accents',
    surfaceMode: 'deep-space',
    bgMain: '#101014',
    bgSecondary: '#17171F',
    bgCard: '#1E1E28',
    primary: '#10B981',
    secondary: '#7657F6',
    accent: '#83C8FF',
    glowIntensity: 0.3,
  },
];

export interface ThemePreferences {
  presetId: string;
  surfaceMode: SurfaceMode;
  primary: string;
  secondary: string;
  accent: string;
  glowIntensity: number;
}

const MODE_STORAGE_KEY = 'wf_theme_mode';
const STORAGE_KEY = 'wf_theme_prefs';

const DEFAULT_PREFS: ThemePreferences = {
  presetId: 'pearl-violet',
  surfaceMode: 'deep-space',
  primary: '#7657F6',
  secondary: '#A78BFA',
  accent: '#B9DDFE',
  glowIntensity: 0.25,
};

interface ThemeContextValue {
  themeMode: AppThemeMode;
  setThemeMode: (mode: AppThemeMode) => void;
  toggleThemeMode: () => void;
  prefs: ThemePreferences;
  publicConfig: PublicConfig | null;
  defaultTheme: PlatformTheme | null;
  isCustomizerOpen: boolean;
  setCustomizerOpen: (open: boolean) => void;
  applyPreset: (presetId: string) => void;
  updatePrefs: (partial: Partial<ThemePreferences>) => void;
  savePreferences: (override?: ThemePreferences) => Promise<void>;
  resetToDefault: () => Promise<void>;
  isSaving: boolean;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

function applyModeToDom(mode: AppThemeMode) {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  root.setAttribute('data-theme', mode);
  if (mode === 'dark') {
    root.classList.add('dark');
  } else {
    root.classList.remove('dark');
  }
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [themeMode, setThemeModeState] = useState<AppThemeMode>('light');
  const [prefs, setPrefs] = useState<ThemePreferences>(DEFAULT_PREFS);
  const [publicConfig, setPublicConfig] = useState<PublicConfig | null>(null);
  const [defaultTheme, setDefaultTheme] = useState<PlatformTheme | null>(null);
  const [isCustomizerOpen, setCustomizerOpen] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  // Hydrate Light/Dark mode safely matching pre-hydration script
  useEffect(() => {
    try {
      const savedMode = localStorage.getItem(MODE_STORAGE_KEY) as AppThemeMode | null;
      if (savedMode === 'light' || savedMode === 'dark') {
        setThemeModeState(savedMode);
        applyModeToDom(savedMode);
      } else {
        // Default to Light Mode for new users unless OS prefers dark
        const osPrefersDark =
          typeof window !== 'undefined' &&
          window.matchMedia &&
          window.matchMedia('(prefers-color-scheme: dark)').matches;
        const initial: AppThemeMode = osPrefersDark ? 'dark' : 'light';
        setThemeModeState(initial);
        applyModeToDom(initial);
      }

      const savedPrefs = localStorage.getItem(STORAGE_KEY);
      if (savedPrefs) {
        setPrefs({ ...DEFAULT_PREFS, ...JSON.parse(savedPrefs) });
      }
    } catch {
      applyModeToDom('light');
    }

    themesApi
      .getActive()
      .then((res) => {
        if (res.data?.public_config) setPublicConfig(res.data.public_config);
        if (res.data?.default_theme) setDefaultTheme(res.data.default_theme);
      })
      .catch(() => {});

    if (isAuthenticated()) {
      authApi
        .me()
        .then((res) => {
          const userPrefs = res.data?.preferences as (Partial<ThemePreferences> & { themeMode?: AppThemeMode }) | undefined;
          if (userPrefs?.themeMode === 'light' || userPrefs?.themeMode === 'dark') {
            setThemeModeState(userPrefs.themeMode);
            applyModeToDom(userPrefs.themeMode);
            try {
              localStorage.setItem(MODE_STORAGE_KEY, userPrefs.themeMode);
            } catch {
              // ignore
            }
          }
        })
        .catch(() => {});
    }
  }, []);

  const setThemeMode = useCallback((mode: AppThemeMode) => {
    setThemeModeState(mode);
    applyModeToDom(mode);
    try {
      localStorage.setItem(MODE_STORAGE_KEY, mode);
    } catch {
      // ignore
    }
    if (isAuthenticated()) {
      authApi.updatePreferences({ themeMode: mode }).catch(() => {});
    }
  }, []);

  const toggleThemeMode = useCallback(() => {
    setThemeMode(themeMode === 'dark' ? 'light' : 'dark');
  }, [themeMode, setThemeMode]);

  const applyPreset = useCallback((presetId: string) => {
    const found = THEME_PRESETS.find((p) => p.id === presetId);
    if (!found) return;
    const next: ThemePreferences = {
      presetId: found.id,
      surfaceMode: found.surfaceMode,
      primary: found.primary,
      secondary: found.secondary,
      accent: found.accent,
      glowIntensity: found.glowIntensity,
    };
    setPrefs(next);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // ignore
    }
  }, []);

  const updatePrefs = useCallback((partial: Partial<ThemePreferences>) => {
    setPrefs((prev) => {
      const next = { ...prev, ...partial };
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  const savePreferences = useCallback(
    async (override?: ThemePreferences) => {
      const target = override ?? prefs;
      setIsSaving(true);
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(target));
        if (isAuthenticated()) {
          await authApi.updatePreferences({
            ...(target as unknown as Record<string, unknown>),
            themeMode,
          });
        }
      } finally {
        setIsSaving(false);
      }
    },
    [prefs, themeMode]
  );

  const resetToDefault = useCallback(async () => {
    setPrefs(DEFAULT_PREFS);
    setThemeMode('light');
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      // ignore
    }
    if (isAuthenticated()) {
      try {
        await authApi.updatePreferences({
          ...(DEFAULT_PREFS as unknown as Record<string, unknown>),
          themeMode: 'light',
        });
      } catch {
        // ignore
      }
    }
  }, [setThemeMode]);

  return (
    <ThemeContext.Provider
      value={{
        themeMode,
        setThemeMode,
        toggleThemeMode,
        prefs,
        publicConfig,
        defaultTheme,
        isCustomizerOpen,
        setCustomizerOpen,
        applyPreset,
        updatePrefs,
        savePreferences,
        resetToDefault,
        isSaving,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme must be used within ThemeProvider');
  }
  return ctx;
}
