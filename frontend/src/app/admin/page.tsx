'use client';

import { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import {
  Users,
  Globe,
  Cpu,
  AlertOctagon,
  BarChart3,
  LifeBuoy,
  RefreshCw,
  ArrowRight,
  UserCheck,
} from 'lucide-react';
import { adminApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { DashboardSkeleton } from '@/components/ui/Skeleton';
import { formatDateTime } from '@/lib/utils';

interface TimeseriesRow {
  date: string;
  registrations: number;
  websites: number;
  analyses: number;
  ai_requests: number;
}

interface RawAdminStats {
  total_users: number;
  active_users: number;
  total_projects: number;
  published_projects?: number;
  archived_projects?: number;
  total_pages?: number;
  total_analyses: number;
  total_ai_requests: number;
  failed_ai_requests?: number;
  open_support_tickets?: number;
  avg_seo_score: number;
  avg_geo_score: number;
  avg_quality_score?: number;
  timeseries_14d?: TimeseriesRow[];
  recent_registrations?: Array<{
    id: string;
    email: string;
    full_name: string;
    role: string;
    is_active: boolean;
    created_at: string;
  }>;
  recent_activity?: Array<{
    id: string;
    admin_email?: string | null;
    action: string;
    target_type: string;
    target_id?: string | null;
    status: string;
    created_at: string;
  }>;
}

export default function AdminDashboardPage() {
  const [stats, setStats] = useState<RawAdminStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadStats = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await adminApi.getStats();
      setStats(res.data as unknown as RawAdminStats);
    } catch {
      setError('Failed to load platform telemetry.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  if (isLoading) return <DashboardSkeleton />;

  if (error || !stats) {
    return (
      <Card padding="lg" className="text-center space-y-4">
        <p className="text-sm text-[#EF4444]">{error || 'Unable to load stats.'}</p>
        <Button variant="primary" onClick={loadStats}>
          Retry
        </Button>
      </Card>
    );
  }

  const inactiveUsers = Math.max(0, stats.total_users - stats.active_users);
  const series = (stats.timeseries_14d ?? []).map((pt) => ({
    ...pt,
    label: pt.date.slice(5), // MM-DD
  }));

  const metricCards = [
    {
      label: 'Total Users',
      value: stats.total_users,
      sub: `${stats.active_users} active · ${inactiveUsers} inactive`,
      icon: Users,
      accent: 'text-[#00F5FF]',
      ring: 'bg-[#00F5FF]/10 border-[#00F5FF]/30',
    },
    {
      label: 'Active Users',
      value: stats.active_users,
      sub: `${stats.open_support_tickets ?? 0} open support tickets`,
      icon: UserCheck,
      accent: 'text-[#39FF88]',
      ring: 'bg-[#39FF88]/10 border-[#39FF88]/30',
    },
    {
      label: 'Generated Websites',
      value: stats.total_projects,
      sub: `${stats.published_projects ?? 0} published · ${stats.total_pages ?? 0} pages`,
      icon: Globe,
      accent: 'text-[#2979FF]',
      ring: 'bg-[#2979FF]/15 border-[#2979FF]/35',
    },
    {
      label: 'SEO & GEO Analyses',
      value: stats.total_analyses,
      sub: `Avg SEO ${Math.round(stats.avg_seo_score)}% · GEO ${Math.round(stats.avg_geo_score)}%`,
      icon: BarChart3,
      accent: 'text-[#A855F7]',
      ring: 'bg-[#A855F7]/15 border-[#A855F7]/35',
    },
    {
      label: 'AI API Requests',
      value: stats.total_ai_requests,
      sub: 'Gemini telemetry calls logged',
      icon: Cpu,
      accent: 'text-[#00F5FF]',
      ring: 'bg-[#00F5FF]/10 border-[#00F5FF]/30',
    },
    {
      label: 'Failed API Requests',
      value: stats.failed_ai_requests ?? 0,
      sub:
        stats.total_ai_requests > 0
          ? `${(((stats.failed_ai_requests ?? 0) / stats.total_ai_requests) * 100).toFixed(1)}% failure rate`
          : '0.0% failure rate',
      icon: AlertOctagon,
      accent: 'text-[#EF4444]',
      ring: 'bg-[#EF4444]/10 border-[#EF4444]/30',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF] tracking-tight">
            Platform Telemetry Overview
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Real-time PostgreSQL metrics across users, generated websites, SEO/GEO audits, and AI requests.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link href="/admin/support">
            <Button size="sm" variant="secondary" leftIcon={<LifeBuoy className="h-4 w-4" />}>
              Tickets ({stats.open_support_tickets ?? 0})
            </Button>
          </Link>
          <Button
            size="sm"
            variant="primary"
            onClick={loadStats}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Refresh
          </Button>
        </div>
      </div>

      {/* KPI Metric Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {metricCards.map((m) => (
          <Card key={m.label} padding="md" className="hover:border-[#00F5FF]/35">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-medium text-[#A5AEC4] uppercase tracking-wider">
                  {m.label}
                </p>
                <div className="text-3xl font-bold font-mono tabular-nums text-[#F5F7FF] mt-1.5">
                  <AnimatedCounter value={m.value} />
                </div>
                <p className="text-xs font-mono text-[#A5AEC4] mt-1">{m.sub}</p>
              </div>
              <div className={`w-11 h-11 rounded-xl border flex items-center justify-center ${m.ring}`}>
                <m.icon className={`h-5 w-5 ${m.accent}`} />
              </div>
            </div>
          </Card>
        ))}
      </div>

      {/* 14-Day Interactive Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card
          title="User Registrations & Website Generation (14d)"
          description="Daily onboarding and AI project creation volume."
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                <defs>
                  <linearGradient id="regGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#00F5FF" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#00F5FF" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="webGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2979FF" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#2979FF" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#A5AEC4' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#A5AEC4' }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#101526',
                    borderRadius: '10px',
                    border: '1px solid rgba(255,255,255,0.12)',
                    color: '#F5F7FF',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', color: '#A5AEC4' }} />
                <Area
                  type="monotone"
                  dataKey="registrations"
                  name="Users"
                  stroke="#00F5FF"
                  fill="url(#regGrad)"
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="websites"
                  name="Websites"
                  stroke="#2979FF"
                  fill="url(#webGrad)"
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card
          title="SEO/GEO Analyses & AI API Requests (14d)"
          description="Daily analysis runs and Gemini API operations."
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={series} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#A5AEC4' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#A5AEC4' }} />
                <Tooltip
                  cursor={{ fill: 'rgba(0, 245, 255, 0.06)' }}
                  contentStyle={{
                    backgroundColor: '#101526',
                    borderRadius: '10px',
                    border: '1px solid rgba(255,255,255,0.12)',
                    color: '#F5F7FF',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', color: '#A5AEC4' }} />
                <Bar dataKey="analyses" name="SEO/GEO Audits" fill="#A855F7" radius={[4, 4, 0, 0]} />
                <Bar dataKey="ai_requests" name="AI Requests" fill="#39FF88" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Recent Registrations & Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card
          title="Recent User Registrations"
          padding="none"
          headerAction={
            <Link href="/admin/users">
              <Button size="sm" variant="ghost" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
                All Users
              </Button>
            </Link>
          }
        >
          <div className="divide-y divide-white/10">
            {(stats.recent_registrations ?? []).length === 0 ? (
              <p className="p-6 text-sm text-[#A5AEC4] text-center">No recent registrations.</p>
            ) : (
              (stats.recent_registrations ?? []).map((u) => (
                <div key={u.id} className="px-5 py-3.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-[#F5F7FF] truncate">{u.full_name}</p>
                    <p className="text-xs font-mono text-[#A5AEC4] truncate">{u.email}</p>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <Badge variant={u.role === 'ADMIN' ? 'purple' : 'default'}>{u.role}</Badge>
                    <Badge variant={u.is_active ? 'success' : 'danger'}>
                      {u.is_active ? 'Active' : 'Inactive'}
                    </Badge>
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card
          title="Recent Admin & Security Activity"
          padding="none"
          headerAction={
            <Link href="/admin/audit-logs">
              <Button size="sm" variant="ghost" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
                Audit Logs
              </Button>
            </Link>
          }
        >
          <div className="divide-y divide-white/10">
            {(stats.recent_activity ?? []).length === 0 ? (
              <p className="p-6 text-sm text-[#A5AEC4] text-center">No admin activity logged yet.</p>
            ) : (
              (stats.recent_activity ?? []).slice(0, 6).map((log) => (
                <div key={log.id} className="px-5 py-3.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-semibold text-[#00F5FF]">
                        {log.action}
                      </span>
                      <span className="text-xs text-[#A5AEC4]">{log.target_type}</span>
                    </div>
                    <p className="text-[11px] font-mono text-[#A5AEC4]/80 truncate mt-0.5">
                      {log.admin_email || 'system'} · {formatDateTime(log.created_at)}
                    </p>
                  </div>
                  <Badge variant={log.status === 'success' ? 'success' : 'danger'}>
                    {log.status}
                  </Badge>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
