'use client';

import { useEffect } from 'react';

import { useUiStore, type ThemeMode } from '@/stores/ui-store';

const STORAGE_KEY = 'devsocial-theme';

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const theme = useUiStore((state) => state.theme);
  const setTheme = useUiStore((state) => state.setTheme);

  // Hydrate theme preference on mount from localStorage or system preference.
  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY) as ThemeMode | null;
      if (stored === 'light' || stored === 'dark') {
        setTheme(stored);
        return;
      }
      const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
      setTheme(prefersDark ? 'dark' : 'light');
    } catch {
      // Ignore storage access errors in restricted contexts.
    }
  }, [setTheme]);

  // Apply Tailwind `dark` class on <html> and persist selection.
  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // Ignore storage access errors.
    }
  }, [theme]);

  return <>{children}</>;
}
