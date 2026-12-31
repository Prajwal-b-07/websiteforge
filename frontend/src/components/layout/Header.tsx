'use client';

import { useState } from 'react';
import Link from 'next/link';
import { usePathname, useParams } from 'next/navigation';
import {
  Menu,
  Bell,
  ChevronRight,
  LogOut,
  User,
  Settings,
  Palette,
  Shield,
  Sparkles,
} from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { useTheme } from '@/context/ThemeContext';
import { ThemeToggle } from '@/components/ui/ThemeToggle';

interface HeaderProps {
  onMenuClick: () => void;
}

const routeLabels: Record<string, string> = {
  dashboard: 'Dashboard',
  projects: 'Projects',
  brief: 'Brief Analyzer',
  plan: 'Content Plan',
  editor: 'Website Editor',
  seo: 'SEO Analyzer',
  geo: 'GEO Optimizer',
  reports: 'Quality Reports',
  settings: 'Settings',
  support: 'Support',
  new: 'New Project',
};

export function Header({ onMenuClick }: HeaderProps) {
  const pathname = usePathname();
  const params = useParams();
  const { user, isAdmin, logout } = useAuth();
  const { setCustomizerOpen, publicConfig } = useTheme();
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const segments = pathname.split('/').filter(Boolean);
  const breadcrumbs = segments.map((seg, i) => {
    const isId = seg === params?.id;
    return {
      label: isId ? 'Project' : (routeLabels[seg] || seg),
      href: '/' + segments.slice(0, i + 1).join('/'),
      isLast: i === segments.length - 1,
    };
  });

  return (
    <header className="h-16 bg-[var(--bg-main)]/85 backdrop-blur-md border-b border-[var(--border-subtle)] flex items-center justify-between px-4 lg:px-6 sticky top-0 z-10 transition-colors duration-300">
      {/* Left: hamburger + breadcrumbs */}
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onMenuClick}
          aria-label="Open navigation menu"
          className="lg:hidden p-2 rounded-lg text-[var(--text-secondary)] hover:text-[var(--text-main)] hover:bg-[var(--bg-secondary)] transition-colors"
        >
          <Menu className="h-5 w-5" />
        </button>

        <nav className="flex items-center gap-1.5 text-sm truncate">
          {breadcrumbs.map((crumb, i) => (
            <div key={crumb.href} className="flex items-center gap-1.5 min-w-0">
              {i > 0 && <ChevronRight className="h-3.5 w-3.5 text-[var(--text-secondary)]/50 flex-shrink-0" />}
              {crumb.isLast ? (
                <span className="font-heading font-semibold text-[var(--text-main)] truncate">
                  {crumb.label}
                </span>
              ) : (
                <Link
                  href={crumb.href}
                  className="text-[var(--text-secondary)] hover:text-[var(--accent-primary)] transition-colors truncate"
                >
                  {crumb.label}
                </Link>
              )}
            </div>
          ))}
        </nav>
      </div>

      {/* Right: Light/Dark Mode toggle + Theme studio + notifications + avatar */}
      <div className="flex items-center gap-2.5">
        <ThemeToggle />
        <button
          type="button"
          onClick={() => setCustomizerOpen(true)}
          aria-label="Customize theme"
          title="Theme Studio"
          className="p-2 rounded-lg text-[var(--text-secondary)] hover:text-[var(--accent-primary)] hover:bg-[var(--bg-secondary)] transition-colors"
        >
          <Palette className="h-5 w-5" />
        </button>

        <div className="relative">
          <button
            type="button"
            onClick={() => setNotifOpen((prev) => !prev)}
            aria-label="Notifications"
            className="relative p-2 rounded-lg text-[#A5AEC4] hover:text-[#00F5FF] hover:bg-white/5 transition-colors"
          >
            <Bell className="h-5 w-5" />
            {publicConfig?.maintenance_mode && (
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#F59E0B]" />
            )}
          </button>

          {notifOpen && (
            <>
              <div className="fixed inset-0 z-10" onClick={() => setNotifOpen(false)} />
              <div className="absolute right-0 top-full mt-2 w-72 bg-[#101526]/95 backdrop-blur-xl rounded-xl shadow-2xl shadow-black/60 border border-white/10 z-20 p-4 animate-fade-in">
                <div className="flex items-center justify-between mb-2">
                  <span className="font-heading text-xs font-semibold uppercase tracking-wider text-[#F5F7FF]">
                    Workspace Notices
                  </span>
                  <Sparkles className="h-3.5 w-3.5 text-[#00F5FF]" />
                </div>
                <div className="space-y-2 text-xs text-[#A5AEC4]">
                  {publicConfig?.maintenance_mode ? (
                    <div className="p-2.5 rounded-lg bg-[#F59E0B]/15 border border-[#F59E0B]/30 text-[#F59E0B]">
                      Platform maintenance mode is currently active.
                    </div>
                  ) : (
                    <div className="p-2.5 rounded-lg bg-[#141B2D]/70 border border-white/10">
                      All AI, SEO, and GEO analysis pipelines are operational.
                    </div>
                  )}
                  <Link
                    href="/support"
                    onClick={() => setNotifOpen(false)}
                    className="block text-[#00F5FF] hover:underline pt-1"
                  >
                    Need help? Open Support Center →
                  </Link>
                </div>
              </div>
            </>
          )}
        </div>

        {/* Avatar dropdown */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setDropdownOpen(!dropdownOpen)}
            className="flex items-center gap-2 p-1 rounded-full hover:bg-white/5 transition-colors"
            aria-label="Account menu"
          >
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[var(--primary-blue)] to-[var(--electric-cyan)] p-[1.5px] shadow-md shadow-[#2979FF]/20">
              <div className="w-full h-full rounded-full bg-[#101526] flex items-center justify-center text-[#F5F7FF] text-sm font-semibold">
                {user?.full_name?.[0]?.toUpperCase() || 'U'}
              </div>
            </div>
          </button>

          {dropdownOpen && (
            <>
              <div
                className="fixed inset-0 z-10"
                onClick={() => setDropdownOpen(false)}
              />
              <div className="absolute right-0 top-full mt-2 w-56 bg-[#101526]/95 backdrop-blur-xl rounded-xl shadow-2xl shadow-black/60 border border-white/10 z-20 py-1.5 animate-fade-in">
                <div className="px-4 py-2.5 border-b border-white/10">
                  <p className="text-sm font-medium text-[#F5F7FF] truncate">{user?.full_name}</p>
                  <p className="text-xs text-[#A5AEC4] truncate">{user?.email}</p>
                </div>
                <Link
                  href="/settings"
                  onClick={() => setDropdownOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-sm text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5 transition-colors"
                >
                  <User className="h-4 w-4 text-[#00F5FF]" /> Profile
                </Link>
                <Link
                  href="/settings"
                  onClick={() => setDropdownOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-sm text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5 transition-colors"
                >
                  <Settings className="h-4 w-4 text-[#2979FF]" /> Settings
                </Link>
                {isAdmin && (
                  <Link
                    href="/admin"
                    onClick={() => setDropdownOpen(false)}
                    className="flex items-center gap-2.5 px-4 py-2 text-sm text-[#D8B4FE] hover:text-[#F5F7FF] hover:bg-[#A855F7]/15 transition-colors"
                  >
                    <Shield className="h-4 w-4 text-[#A855F7]" /> Admin Control
                  </Link>
                )}
                <div className="my-1 border-t border-white/10" />
                <button
                  type="button"
                  onClick={() => { setDropdownOpen(false); logout(); }}
                  className="w-full flex items-center gap-2.5 px-4 py-2 text-sm text-[#EF4444] hover:bg-[#EF4444]/10 transition-colors"
                >
                  <LogOut className="h-4 w-4" /> Sign Out
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
