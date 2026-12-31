'use client';

import { useState } from 'react';
import Link from 'next/link';
import { usePathname, useParams } from 'next/navigation';
import { cn } from '@/lib/utils';
import { useAuth } from '@/hooks/useAuth';
import { useTheme } from '@/context/ThemeContext';
import {
  LayoutDashboard,
  FolderOpen,
  Settings,
  LifeBuoy,
  Shield,
  Palette,
  FileText,
  Map,
  Code2,
  Search,
  Globe,
  BarChart3,
  Zap,
  LogOut,
  ChevronRight,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';

const mainNavItems = [
  { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/projects', label: 'My Projects', icon: FolderOpen },
  { href: '/support', label: 'Support', icon: LifeBuoy },
  { href: '/settings', label: 'Settings', icon: Settings },
];

const projectNavItems = [
  { href: 'brief', label: 'Brief Analyzer', icon: FileText },
  { href: 'plan', label: 'Content Plan', icon: Map },
  { href: 'editor', label: 'Website Editor', icon: Code2 },
  { href: 'seo', label: 'SEO Analyzer', icon: Search },
  { href: 'geo', label: 'GEO Optimizer', icon: Globe },
  { href: 'reports', label: 'Quality Reports', icon: BarChart3 },
];

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}

export function Sidebar({
  isOpen,
  onClose,
  collapsed: controlledCollapsed,
  onToggleCollapse,
}: SidebarProps) {
  const pathname = usePathname();
  const params = useParams();
  const { user, isAdmin, logout } = useAuth();
  const { setCustomizerOpen } = useTheme();
  const [internalCollapsed, setInternalCollapsed] = useState(false);

  const isCollapsed = controlledCollapsed ?? internalCollapsed;
  const handleToggleCollapse =
    onToggleCollapse ?? (() => setInternalCollapsed((prev) => !prev));

  const projectId = params?.id as string | undefined;

  const isActive = (href: string) => {
    if (href === '/dashboard') return pathname === '/dashboard';
    return pathname.startsWith(href);
  };

  const isProjectLinkActive = (suffix: string) => {
    return pathname.endsWith(`/${suffix}`) || pathname.includes(`/${suffix}/`);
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
        {/* Logo & Collapse toggle */}
        <div
          className={cn(
            'flex items-center h-16 border-b border-[var(--border-subtle)]',
            isCollapsed ? 'lg:justify-center lg:px-2 px-5 justify-between' : 'justify-between px-5'
          )}
        >
          <Link
            href="/dashboard"
            className={cn('flex items-center gap-2.5 min-w-0', isCollapsed && 'lg:justify-center')}
            title="WebsiteForge"
          >
            <div className="w-8 h-8 bg-gradient-to-br from-[var(--accent-primary)] to-[var(--accent-secondary)] rounded-lg flex items-center justify-center shadow-md shadow-[var(--accent-primary)]/20 flex-shrink-0">
              <Zap className="h-4 w-4 text-white" />
            </div>
            <span
              className={cn(
                'font-heading font-bold text-[var(--text-main)] text-sm tracking-tight truncate transition-all duration-300',
                isCollapsed && 'lg:hidden'
              )}
            >
              WebsiteForge
            </span>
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

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto py-4 px-3 scrollbar-hide">
          <div className="space-y-1">
            {mainNavItems.map((item) => {
              const active = isActive(item.href);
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
                        : 'text-[#2979FF] group-hover:text-[#00F5FF]'
                    )}
                  />
                  <span className={cn('font-sans truncate transition-opacity duration-200', isCollapsed && 'lg:hidden')}>
                    {item.label}
                  </span>
                </Link>
              );
            })}

            {/* Theme Studio trigger */}
            <button
              type="button"
              onClick={() => {
                setCustomizerOpen(true);
                onClose();
              }}
              title={isCollapsed ? 'Customize Theme' : undefined}
              className={cn(
                'w-full sidebar-link group',
                isCollapsed && 'lg:justify-center lg:px-2'
              )}
            >
              <Palette className="h-4 w-4 flex-shrink-0 text-[#A855F7] group-hover:text-[#00F5FF] transition-colors" />
              <span className={cn('font-sans truncate', isCollapsed && 'lg:hidden')}>
                Theme Studio
              </span>
            </button>

            {/* Admin Portal link - ONLY shown when user.role === 'ADMIN' */}
            {isAdmin && (
              <Link
                href="/admin"
                onClick={onClose}
                title={isCollapsed ? 'Admin Control' : undefined}
                className={cn(
                  'sidebar-link group mt-2 border border-[#A855F7]/30 bg-[#A855F7]/10',
                  pathname.startsWith('/admin') && 'sidebar-link-active',
                  isCollapsed && 'lg:justify-center lg:px-2'
                )}
              >
                <Shield className="h-4 w-4 flex-shrink-0 text-[#A855F7] group-hover:text-[#00F5FF] transition-colors" />
                <span className={cn('font-sans truncate text-[#F5F7FF]', isCollapsed && 'lg:hidden')}>
                  Admin Control
                </span>
              </Link>
            )}
          </div>

          {/* Project-specific nav */}
          {projectId && (
            <div className="mt-6 pt-4 border-t border-white/10">
              <div
                className={cn(
                  'flex items-center gap-2 px-3 mb-2',
                  isCollapsed && 'lg:hidden'
                )}
              >
                <ChevronRight className="h-3 w-3 text-[#00F5FF]" />
                <span className="text-[11px] font-semibold text-[#A5AEC4]/75 uppercase tracking-wider">
                  Current Project
                </span>
              </div>
              <div className="space-y-1">
                {projectNavItems.map((item) => {
                  const active = isProjectLinkActive(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={`/projects/${projectId}/${item.href}`}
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
                            : 'text-[#2979FF] group-hover:text-[#00F5FF]'
                        )}
                      />
                      <span className={cn('font-sans truncate transition-opacity duration-200', isCollapsed && 'lg:hidden')}>
                        {item.label}
                      </span>
                    </Link>
                  );
                })}
              </div>
            </div>
          )}
        </nav>

        {/* User profile */}
        <div className="border-t border-[var(--border-subtle)] p-3">
          <div
            className={cn(
              'flex items-center gap-3 p-2 rounded-xl bg-[var(--bg-secondary)]/80 border border-[var(--border-subtle)]',
              isCollapsed && 'lg:flex-col lg:gap-2 lg:p-2'
            )}
          >
            <div
              className="w-8 h-8 rounded-full bg-gradient-to-br from-[var(--accent-primary)] to-[var(--accent-secondary)] p-[1.5px] flex-shrink-0"
              title={user?.full_name || 'User'}
            >
              <div className="w-full h-full rounded-full bg-[var(--bg-card)] flex items-center justify-center text-[var(--text-main)] text-xs font-semibold">
                {user?.full_name?.[0]?.toUpperCase() || 'U'}
              </div>
            </div>
            <div className={cn('flex-1 min-w-0', isCollapsed && 'lg:hidden')}>
              <p className="text-sm font-medium text-[var(--text-main)] truncate">{user?.full_name}</p>
              <p className="text-xs text-[var(--text-secondary)] truncate">{user?.email}</p>
            </div>
            <button
              type="button"
              onClick={logout}
              className="p-1.5 rounded-lg text-[var(--text-secondary)] hover:text-[#EF4444] hover:bg-[#EF4444]/10 transition-colors"
              title="Logout"
              aria-label="Logout"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}
