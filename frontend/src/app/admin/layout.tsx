'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { Menu, ShieldAlert, ArrowLeft, LogOut, Shield } from 'lucide-react';
import { auth as authApi, adminApi } from '@/lib/api';
import { isAuthenticated, removeToken } from '@/lib/auth';
import { AdminSidebar } from '@/components/admin/AdminSidebar';
import { Button } from '@/components/ui/Button';
import { ThemeToggle } from '@/components/ui/ThemeToggle';
import { DashboardSkeleton } from '@/components/ui/Skeleton';
import type { User } from '@/types';

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const isLoginRoute = pathname === '/admin/login';

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [adminUser, setAdminUser] = useState<User | null>(null);
  const [authStatus, setAuthStatus] = useState<'checking' | 'authorized' | 'forbidden'>('checking');

  useEffect(() => {
    if (isLoginRoute) return;

    if (!isAuthenticated()) {
      router.replace('/admin/login');
      return;
    }

    let cancelled = false;
    setAuthStatus('checking');

    authApi
      .me()
      .then((res) => {
        if (cancelled) return;
        const me = res.data;
        if (me.role !== 'ADMIN') {
          setAdminUser(me);
          setAuthStatus('forbidden');
          return;
        }
        setAdminUser(me);
        try {
          localStorage.setItem('wf_user', JSON.stringify(me));
        } catch {
          // ignore
        }
        setAuthStatus('authorized');
      })
      .catch(() => {
        if (cancelled) return;
        removeToken();
        router.replace('/admin/login');
      });

    return () => {
      cancelled = true;
    };
  }, [isLoginRoute, router, pathname]);

  const handleLogout = useCallback(async () => {
    await adminApi.logout();
    removeToken();
    try {
      localStorage.removeItem('wf_user');
    } catch {
      // ignore
    }
    router.push('/admin/login');
  }, [router]);

  if (isLoginRoute) {
    return <>{children}</>;
  }

  if (authStatus === 'checking') {
    return (
      <div className="min-h-screen bg-[#080B14] p-6 sm:p-10">
        <div className="max-w-7xl mx-auto">
          <DashboardSkeleton />
        </div>
      </div>
    );
  }

  if (authStatus === 'forbidden') {
    return (
      <div className="min-h-screen bg-[#080B14] flex items-center justify-center p-4">
        <div className="max-w-md w-full bg-[#141B2D]/85 backdrop-blur-xl border border-[#EF4444]/40 rounded-2xl p-8 text-center space-y-4 shadow-2xl">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-[#EF4444]/15 border border-[#EF4444]/35 flex items-center justify-center">
            <ShieldAlert className="h-7 w-7 text-[#EF4444]" />
          </div>
          <p className="text-xs font-mono uppercase tracking-widest text-[#EF4444]">
            403 Access Denied
          </p>
          <h1 className="text-2xl font-heading font-bold text-[#F5F7FF]">
            Administrator Access Required
          </h1>
          <p className="text-sm text-[#A5AEC4]">
            Your account ({adminUser?.email}) does not have <span className="font-mono text-[#F5F7FF]">ADMIN</span> privileges.
          </p>
          <div className="pt-2 flex items-center justify-center gap-3">
            <Link href="/dashboard">
              <Button variant="primary" leftIcon={<ArrowLeft className="h-4 w-4" />}>
                Return to Dashboard
              </Button>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex bg-[#080B14] text-[#F5F7FF] relative">
      <div
        className="pointer-events-none fixed inset-0 overflow-hidden z-0"
        aria-hidden="true"
      >
        <div className="absolute -top-40 left-1/4 w-[520px] h-[520px] rounded-full bg-[#A855F7]/10 blur-[120px]" />
        <div className="absolute bottom-0 right-1/4 w-[460px] h-[460px] rounded-full bg-[#00F5FF]/8 blur-[120px]" />
      </div>

      <AdminSidebar
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        adminUser={adminUser}
        onLogout={handleLogout}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
      />

      <div className="flex-1 flex flex-col min-w-0 relative z-10">
        {/* Admin Top Bar */}
        <header className="sticky top-0 z-10 h-16 bg-[var(--bg-card)]/90 backdrop-blur-xl border-b border-[var(--border-subtle)] px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open admin menu"
              className="lg:hidden p-2 rounded-lg text-[var(--text-secondary)] hover:text-[var(--accent-primary)] hover:bg-[var(--bg-secondary)] transition-colors"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono bg-[var(--accent-primary)]/12 text-[var(--accent-primary)] border border-[var(--accent-primary)]/30">
                <Shield className="h-3 w-3" />
                ADMIN
              </span>
              <span className="hidden sm:inline text-sm font-heading font-semibold text-[var(--text-main)]">
                Platform Control Center
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <ThemeToggle />
            <Link href="/dashboard">
              <Button size="sm" variant="secondary" leftIcon={<ArrowLeft className="h-3.5 w-3.5" />}>
                User App
              </Button>
            </Link>
            <Button
              size="sm"
              variant="ghost"
              onClick={handleLogout}
              leftIcon={<LogOut className="h-3.5 w-3.5 text-[#EF4444]" />}
            >
              Logout
            </Button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto">
          <div className="max-w-7xl mx-auto page-enter">{children}</div>
        </main>
      </div>
    </div>
  );
}
