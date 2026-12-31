'use client';

import { Sun, Moon } from 'lucide-react';
import { useTheme } from '@/context/ThemeContext';
import { cn } from '@/lib/utils';

interface ThemeToggleProps {
  className?: string;
  showLabel?: boolean;
}

export function ThemeToggle({ className, showLabel = false }: ThemeToggleProps) {
  const { themeMode, toggleThemeMode } = useTheme();
  const isDark = themeMode === 'dark';

  return (
    <button
      type="button"
      onClick={toggleThemeMode}
      role="switch"
      aria-checked={isDark}
      aria-label={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
      title={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
      className={cn(
        'group relative inline-flex items-center gap-2 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-1 transition-all duration-300 hover:border-[var(--accent-primary)]/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-primary)]',
        showLabel ? 'pr-3' : '',
        className
      )}
    >
      <span className="relative flex h-7 w-12 items-center rounded-full bg-[var(--bg-card)] px-1 shadow-inner transition-colors duration-300">
        <span
          className={cn(
            'flex h-5 w-5 items-center justify-center rounded-full text-white shadow-sm transition-all duration-300',
            isDark
              ? 'translate-x-5 bg-gradient-to-br from-[#9675FF] to-[#83C8FF]'
              : 'translate-x-0 bg-gradient-to-br from-[#7657F6] to-[#A78BFA]'
          )}
        >
          {isDark ? (
            <Moon className="h-3 w-3 transition-transform duration-300 group-hover:rotate-12" />
          ) : (
            <Sun className="h-3 w-3 transition-transform duration-300 group-hover:rotate-45" />
          )}
        </span>
      </span>
      {showLabel && (
        <span className="text-xs font-medium text-[var(--text-main)] select-none">
          {isDark ? 'Dark' : 'Light'}
        </span>
      )}
    </button>
  );
}
