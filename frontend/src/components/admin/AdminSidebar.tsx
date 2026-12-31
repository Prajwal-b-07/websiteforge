'use client';

import { useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import { BRANDING } from '@/config/branding';
import type { User } from '@/types';
import {
  LayoutDashboard,
  Users,
  Globe,
  Cpu,
  KeyRound,
  BarChart3,
  Palette,
  Settings,
  ScrollText,
  LifeBuoy,
  Shield,
  BookOpen,
  ArrowLeft,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';

const adminNavItems = [
  { href: '/admin', label: 'Dashboard', icon: LayoutDashboard, exact: true },
  { href: '/admin/users', label: 'Users', icon: Users },
  { href: '/admin/websites', label: 'Websites', icon: Globe },
  { href: '/admin/ai-monitoring', label: 'AI Monitoring', icon: Cpu },
  { href: '/admin/ai-infrastructure', label: 'AI Infrastructure', icon: KeyRound },
  { href: '/admin/knowledge-base', label: 'Knowledge Base', icon: BookOpen },
  { href: '/admin/seo-geo', label: 'SEO & GEO', icon: BarChart3 },
  { href: '/admin/themes', label: 'Themes', icon: Palette },
  { href: '/admin/settings', label: 'Settings', icon: Settings },
  { href: '/admin/audit-logs', label: 'Audit Logs', icon: ScrollText },
  { href: '/admin/support', label: 'Support', icon: LifeBuoy },
];

interface AdminSidebarProps {
  isOpen: boolean;
  onClose: () => void;
  adminUser: User | null;
  onLogout: () => void;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}

export function AdminSidebar({
  isOpen,
  onClose,
  adminUser,
  onLogout,
  collapsed: controlledCollapsed,
  onToggleCollapse,
}: AdminSidebarProps) {
  const pathname = usePathname();
  const [internalCollapsed, setInternalCollapsed] = useState(false);

  const isCollapsed = controlledCollapsed ?? internalCollapsed;
  const handleToggleCollapse =
    onToggleCollapse ?? (() => setInternalCollapsed((prev) => !prev));

  const isActive = (href: string, exact?: boolean) => {
    if (exact) return pathname === href;
    return pathname === href || pathname.startsWith(`${href}/`);
  };

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 bg-[#080B14]/80 backdrop-blur-sm z-20 lg:hidden"
          onClick={onClose}
        />
      )}

      <aside
        className={cn(
          'fixed top-0 left-0 h-screen bg-[var(--bg-card)]/95 backdrop-blur-xl border-r border-[var(--border-subtle)] z-30 flex flex-col flex-shrink-0',
          'transition-all duration-300 ease-in-out',
          'lg:sticky lg:top-0 lg:translate-x-0 lg:z-auto',
          isCollapsed ? 'lg:w-20 w-64' : 'w-64',
          isOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Brand + Collapse Toggle */}
        <div
          className={cn(
            'flex items-center h-16 border-b border-[var(--border-subtle)]',
            isCollapsed ? 'lg:justify-center lg:px-2 px-5 justify-between' : 'justify-between px-5'
          )}
        >
          <Link
            href="/admin"
            className={cn('flex items-center gap-2.5 min-w-0', isCollapsed && 'lg:justify-center')}
            title={`${BRANDING.name} Admin Control`}
          >
            <div className="w-8 h-8 bg-gradient-to-br from-[var(--accent-primary)] to-[var(--accent-secondary)] rounded-lg flex items-center justify-center shadow-md shadow-[var(--accent-primary)]/25 flex-shrink-0">
              <Shield className="h-4 w-4 text-white" />
            </div>
            <div className={cn('min-w-0', isCollapsed && 'lg:hidden')}>
              <span className="font-heading font-bold text-[var(--text-main)] text-sm tracking-tight block truncate">
                Admin Control
              </span>
              <span className="text-[10px] font-mono text-[var(--accent-primary)] uppercase tracking-wider block">
                {BRANDING.name}
              </span>
            </div>
          </Link>

          {!isCollapsed && (
            <button
              type="button"
              onClick={handleToggleCollapse}
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
              className="hidden lg:inline-flex p-1.5 rounded-lg text-[#A5AEC4] hover:text-[#00F5FF] hover:bg-white/5 transition-colors"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}

          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="lg:hidden p-1.5 rounded-lg text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {isCollapsed && (
          <div className="hidden lg:flex justify-center py-2.5 border-b border-white/10">
            <button
              type="button"
              onClick={handleToggleCollapse}
              title="Expand sidebar"
              aria-label="Expand sidebar"
              className="p-1.5 rounded-lg text-[#A5AEC4] hover:text-[#00F5FF] hover:bg-white/5 transition-colors"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto py-4 px-3 scrollbar-hide space-y-1">
          {adminNavItems.map((item) => {
            const active = isActive(item.href, item.exact);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onClose}
                title={isCollapsed ? item.label : undefined}
                className={cn(
                  'sidebar-link group',
                  active && 'sidebar-link-active',
                  isCollapsed && 'lg:justify-center lg:px-2'
                )}
              >
                <item.icon
                  className={cn(
                    'h-4 w-4 flex-shrink-0 transition-colors',
                    active
                      ? 'text-[#00F5FF]'
                      : 'text-[#A855F7] group-hover:text-[#00F5FF]'
                  )}
                />
                <span className={cn('font-sans truncate', isCollapsed && 'lg:hidden')}>
                  {item.label}
                </span>
              </Link>
            );
          })}

          <div className="pt-4 mt-4 border-t border-white/10">
            <Link
              href="/dashboard"
              onClick={onClose}
              title={isCollapsed ? 'Return to App' : undefined}
              className={cn(
                'sidebar-link group text-[#A5AEC4]',
                isCollapsed && 'lg:justify-center lg:px-2'
              )}
            >
              <ArrowLeft className="h-4 w-4 flex-shrink-0 text-[#2979FF] group-hover:text-[#00F5FF]" />
              <span className={cn('font-sans truncate', isCollapsed && 'lg:hidden')}>
                Return to App
              </span>
            </Link>
          </div>
        </nav>

        {/* Admin Identity & Logout */}
        <div className="border-t border-[var(--border-subtle)] p-3">
          <div
            className={cn(
              'flex items-center gap-3 p-2 rounded-xl bg-[var(--bg-secondary)]/80 border border-[var(--border-subtle)]',
              isCollapsed && 'lg:flex-col lg:gap-2 lg:p-2'
            )}
          >
            <div
              className="w-8 h-8 rounded-full bg-gradient-to-br from-[var(--accent-primary)] to-[var(--accent-secondary)] p-[1.5px] flex-shrink-0"
              title={adminUser?.full_name || 'Admin'}
            >
              <div className="w-full h-full rounded-full bg-[var(--bg-card)] flex items-center justify-center text-[var(--text-main)] text-xs font-semibold">
                {adminUser?.full_name?.[0]?.toUpperCase() || 'A'}
              </div>
            </div>
            <div className={cn('flex-1 min-w-0', isCollapsed && 'lg:hidden')}>
              <p className="text-xs font-semibold text-[var(--text-main)] truncate">
                {adminUser?.full_name || 'Administrator'}
              </p>
              <p className="text-[11px] font-mono text-[var(--accent-primary)] truncate">
                {adminUser?.email}
              </p>
            </div>
            <button
              type="button"
              onClick={onLogout}
              className="p-1.5 rounded-lg text-[var(--text-secondary)] hover:text-[#EF4444] hover:bg-[#EF4444]/10 transition-colors"
              title="Admin Logout"
              aria-label="Admin Logout"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}
