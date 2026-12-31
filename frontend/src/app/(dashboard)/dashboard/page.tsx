'use client';

import { useEffect, useState, useMemo } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import {
  Plus,
  TrendingUp,
  Globe,
  ShieldCheck,
  FolderOpen,
  ArrowRight,
  Clock,
  Activity,
  Zap,
} from 'lucide-react';
import { projects as projectsApi, analysis as analysisApi, agenticApi } from '@/lib/api';
import { useAuth } from '@/hooks/useAuth';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Progress } from '@/components/ui/Progress';
import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { DashboardSkeleton } from '@/components/ui/Skeleton';
import { ProjectCard } from '@/components/projects/ProjectCard';
import { AgentActivityCard } from '@/components/dashboard/AgentActivityCard';
import { formatDate, formatDateTime, truncate } from '@/lib/utils';
import type { Project, AnalysisReport, UsageSummary, AgentExecutionItem } from '@/types';

const DashboardCharts = dynamic(
  () => import('@/components/dashboard/DashboardCharts').then((m) => m.DashboardCharts),
  {
    ssr: false,
    loading: () => (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 h-80 rounded-2xl bg-white/[0.03] border border-white/10 animate-pulse" />
        <div className="lg:col-span-5 h-80 rounded-2xl bg-white/[0.03] border border-white/10 animate-pulse" />
      </div>
    ),
  }
);

interface EnrichedProject extends Project {
  quality_score?: number;
  total_issues?: number;
  last_report_at?: string;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [projectList, setProjectList] = useState<EnrichedProject[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [executions, setExecutions] = useState<AgentExecutionItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [res, usageRes, execRes] = await Promise.allSettled([
          projectsApi.list(),
          agenticApi.getMyUsage(),
          agenticApi.listAgentExecutions(5),
        ]);
        const items = res.status === 'fulfilled' ? res.value.data : [];
        if (active && usageRes.status === 'fulfilled') setUsage(usageRes.value.data);
        if (active && execRes.status === 'fulfilled') setExecutions(execRes.value.data);

        // Only fetch per-project reports for projects missing summary scores (avoids N+1 fan-out)
        const needReports = items
          .slice(0, 8)
          .filter((p) => p.seo_score === undefined || p.seo_score === null || p.geo_score === undefined || p.geo_score === null);
        const reportResults = needReports.length
          ? await Promise.allSettled(needReports.map((p) => analysisApi.getAllReports(p.id)))
          : [];
        const reportById = new Map<string, AnalysisReport>();
        needReports.forEach((p, idx) => {
          const repResult = reportResults[idx];
          if (repResult && repResult.status === 'fulfilled' && Array.isArray(repResult.value.data) && repResult.value.data[0]) {
            reportById.set(p.id, repResult.value.data[0]);
          }
        });

        const enriched: EnrichedProject[] = items.map((proj) => {
          const latest = reportById.get(proj.id);
          const seo = latest?.seo_score ?? proj.seo_score;
          const geo = latest?.geo_score ?? proj.geo_score;
          const quality =
            latest?.quality_score ??
            (seo !== undefined && geo !== undefined ? Math.round((seo + geo) / 2) : undefined);

          return {
            ...proj,
            seo_score: seo,
            geo_score: geo,
            quality_score: quality,
            total_issues: latest?.total_issues,
            last_report_at: latest?.created_at,
          };
        });

        if (active) setProjectList(enriched);
      } catch {
        // Handled by empty state
      } finally {
        if (active) setIsLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  const generatedCount = useMemo(
    () => projectList.filter((p) => p.status !== 'draft').length,
    [projectList]
  );

  const avgSeo = useMemo(() => {
    const scored = projectList.filter((p) => p.seo_score !== undefined);
    if (!scored.length) return 0;
    return Math.round(scored.reduce((acc, p) => acc + (p.seo_score || 0), 0) / scored.length);
  }, [projectList]);

  const avgGeo = useMemo(() => {
    const scored = projectList.filter((p) => p.geo_score !== undefined);
    if (!scored.length) return 0;
    return Math.round(scored.reduce((acc, p) => acc + (p.geo_score || 0), 0) / scored.length);
  }, [projectList]);

  const avgQuality = useMemo(() => {
    const scored = projectList.filter((p) => p.quality_score !== undefined);
    if (!scored.length) return 0;
    return Math.round(scored.reduce((acc, p) => acc + (p.quality_score || 0), 0) / scored.length);
  }, [projectList]);

  const analyticsData = useMemo(
    () =>
      projectList.slice(0, 6).map((p) => ({
        name: truncate(p.name, 14),
        SEO: Math.round(p.seo_score ?? 0),
        GEO: Math.round(p.geo_score ?? 0),
        Quality: Math.round(p.quality_score ?? 0),
      })),
    [projectList]
  );

  const trendData = useMemo(
    () =>
      [...projectList]
        .filter((p) => p.seo_score !== undefined || p.geo_score !== undefined)
        .sort(
          (a, b) =>
            new Date(a.last_report_at || a.updated_at || a.created_at).getTime() -
            new Date(b.last_report_at || b.updated_at || b.created_at).getTime()
        )
        .slice(-8)
        .map((p) => ({
          name: truncate(p.name, 12),
          Score: Math.round(p.quality_score ?? p.seo_score ?? 0),
        })),
    [projectList]
  );

  const recentActivity = useMemo(() => {
    const events: {
      id: string;
      projectId: string;
      projectName: string;
      label: string;
      status: 'draft' | 'active' | 'published';
      timestamp: string;
    }[] = [];

    for (const p of projectList) {
      if (p.last_report_at) {
        events.push({
          id: `${p.id}-report`,
          projectId: p.id,
          projectName: p.name,
          label: `SEO/GEO audit completed (Quality ${Math.round(p.quality_score ?? 0)}%)`,
          status: p.status,
          timestamp: p.last_report_at,
        });
      }
      events.push({
        id: `${p.id}-update`,
        projectId: p.id,
        projectName: p.name,
        label:
          p.status === 'published'
            ? 'Website published'
            : p.status === 'active'
            ? 'Website generated & active'
            : 'Project created in draft',
        status: p.status,
        timestamp: p.updated_at || p.created_at,
      });
    }

    return events
      .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
      .slice(0, 6);
  }, [projectList]);

  const hasAnyScores = projectList.some(
    (p) => p.seo_score !== undefined || p.geo_score !== undefined || p.quality_score !== undefined
  );

  if (isLoading) return <DashboardSkeleton />;

  const generatedRatio = projectList.length
    ? Math.round((generatedCount / projectList.length) * 100)
    : 0;

  return (
    <div className="space-y-8">
      {/* Welcome banner */}
      <div className="glass-panel neon-border rounded-2xl p-6 md:p-8 neon-glow">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-5">
          <div>
            <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#F5F7FF] tracking-tight mb-1.5">
              Welcome back, {user?.full_name?.split(' ')[0] || 'Creator'}
            </h1>
            <p className="text-[#A5AEC4] text-sm leading-relaxed max-w-2xl">
              {projectList.length === 0
                ? 'Launch your first AI-powered business website with automated SEO and GEO compliance scoring.'
                : `You have ${projectList.length} project${projectList.length > 1 ? 's' : ''} (${generatedCount} generated) in your workspace.`}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Link href="/projects">
              <Button variant="secondary">Browse Projects</Button>
            </Link>
            <Link href="/projects/new">
              <Button variant="primary" leftIcon={<Plus className="h-4 w-4" />}>
                + New Website
              </Button>
            </Link>
          </div>
        </div>
      </div>

      {/* 4 Large Analytics Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card padding="md" className="hover:border-[#00F5FF]/40">
          <div className="flex items-start justify-between mb-3">
            <div className="w-10 h-10 bg-[#2979FF]/20 border border-[#2979FF]/35 rounded-xl flex items-center justify-center">
              <FolderOpen className="h-5 w-5 text-[#2979FF]" />
            </div>
            <Badge variant="purple" numeric>
              {projectList.length} total
            </Badge>
          </div>
          <p className="text-xs font-medium text-[#A5AEC4]">Total Websites Generated</p>
          <p className="text-3xl font-bold text-[#F5F7FF] mt-1">
            <AnimatedCounter value={generatedCount} />
          </p>
          <div className="mt-3">
            <Progress value={generatedRatio} size="sm" color="primary" />
          </div>
        </Card>

        <Card padding="md" className="hover:border-[#00F5FF]/40">
          <div className="flex items-start justify-between mb-3">
            <div className="w-10 h-10 bg-[#00F5FF]/15 border border-[#00F5FF]/35 rounded-xl flex items-center justify-center">
              <TrendingUp className="h-5 w-5 text-[#00F5FF]" />
            </div>
            <Badge variant="info">8 rules</Badge>
          </div>
          <p className="text-xs font-medium text-[#A5AEC4]">Average SEO Score</p>
          <p className="text-3xl font-bold text-[#F5F7FF] mt-1">
            <AnimatedCounter value={avgSeo} suffix="%" />
          </p>
          <div className="mt-3">
            <Progress value={avgSeo} size="sm" color="auto" />
          </div>
        </Card>

        <Card padding="md" className="hover:border-[#00F5FF]/40">
          <div className="flex items-start justify-between mb-3">
            <div className="w-10 h-10 bg-[#A855F7]/20 border border-[#A855F7]/35 rounded-xl flex items-center justify-center">
              <Globe className="h-5 w-5 text-[#A855F7]" />
            </div>
            <Badge variant="purple">6 rules</Badge>
          </div>
          <p className="text-xs font-medium text-[#A5AEC4]">Average GEO Score</p>
          <p className="text-3xl font-bold text-[#F5F7FF] mt-1">
            <AnimatedCounter value={avgGeo} suffix="%" />
          </p>
          <div className="mt-3">
            <Progress value={avgGeo} size="sm" color="auto" />
          </div>
        </Card>

        <Card padding="md" className="hover:border-[#00F5FF]/40">
          <div className="flex items-start justify-between mb-3">
            <div className="w-10 h-10 bg-[#39FF88]/15 border border-[#39FF88]/35 rounded-xl flex items-center justify-center">
              <ShieldCheck className="h-5 w-5 text-[#39FF88]" />
            </div>
            <Badge variant="success">Compliance</Badge>
          </div>
          <p className="text-xs font-medium text-[#A5AEC4]">Overall Content Quality</p>
          <p className="text-3xl font-bold text-[#F5F7FF] mt-1">
            <AnimatedCounter value={avgQuality} suffix="%" />
          </p>
          <div className="mt-3">
            <Progress value={avgQuality} size="sm" color="auto" />
          </div>
        </Card>
      </div>

      {/* AI Agent Activity & Daily Usage Allowance */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <AgentActivityCard initialExecutions={executions} />

        <Card
          title="Usage Allowance (IST)"
          description="Daily generation resets at 12:00 AM Asia/Kolkata. Editing never consumes generations."
          headerAction={<Zap className="h-5 w-5 text-[#39FF88]" />}
          className="lg:col-span-5"
        >
          <div className="space-y-4">
            <div>
              <div className="flex justify-between text-xs mb-1.5">
                <span className="text-[#A5AEC4]">Daily Website Generations</span>
                <span className="font-mono text-[#F5F7FF]">
                  {usage ? `${usage.generations_remaining}/${usage.daily_generation_limit} left` : '1/1 left'}
                </span>
              </div>
              <Progress
                value={
                  usage
                    ? Math.round((usage.generations_used / Math.max(1, usage.daily_generation_limit)) * 100)
                    : 0
                }
                size="sm"
                color="auto"
              />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1.5">
                <span className="text-[#A5AEC4]">AI Website Edits Today</span>
                <span className="font-mono text-[#F5F7FF]">
                  {usage ? `${usage.edits_used}/${usage.daily_edit_limit} used` : '0/50 used'}
                </span>
              </div>
              <Progress
                value={
                  usage
                    ? Math.round((usage.edits_used / Math.max(1, usage.daily_edit_limit)) * 100)
                    : 0
                }
                size="sm"
                color="auto"
              />
            </div>
          </div>
        </Card>
      </div>

      {/* Interactive Recharts Performance Analytics (lazy-loaded chunk) */}
      <DashboardCharts
        projectCount={projectList.length}
        hasAnyScores={hasAnyScores}
        analyticsData={analyticsData}
        trendData={trendData}
      />

      {/* Recent Projects + Recent Project Activity */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-8 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-heading text-lg font-semibold text-[#F5F7FF]">Recent Projects</h2>
            <Link
              href="/projects"
              className="text-sm text-[#00F5FF] hover:underline font-medium transition-colors"
            >
              View all →
            </Link>
          </div>

          {projectList.length === 0 ? (
            <Card padding="lg" className="text-center">
              <div className="flex flex-col items-center gap-4 py-8">
                <div className="w-16 h-16 bg-[#101526] border border-white/10 rounded-2xl flex items-center justify-center">
                  <FolderOpen className="h-8 w-8 text-[#00F5FF]" />
                </div>
                <div>
                  <h3 className="font-heading font-semibold text-[#F5F7FF] mb-1">No projects yet</h3>
                  <p className="text-sm text-[#A5AEC4]">
                    Create your first project to get started.
                  </p>
                </div>
                <Link href="/projects/new">
                  <Button leftIcon={<Plus className="h-4 w-4" />}>
                    Create First Project
                  </Button>
                </Link>
              </div>
            </Card>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {projectList.slice(0, 4).map((project) => (
                <ProjectCard key={project.id} project={project} />
              ))}
            </div>
          )}
        </div>

        <Card
          title="Recent Project Activity"
          description="Latest recorded project milestones and audit scans."
          headerAction={<Clock className="h-5 w-5 text-[#00F5FF]" />}
          className="xl:col-span-4"
        >
          {recentActivity.length === 0 ? (
            <p className="text-sm text-[#A5AEC4] py-4">
              No project activity recorded yet. Create a project to begin tracking activity.
            </p>
          ) : (
            <div className="space-y-3">
              {recentActivity.map((item) => (
                <Link
                  key={item.id}
                  href={`/projects/${item.projectId}`}
                  className="block p-3 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/45 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-heading text-xs font-semibold text-[#F5F7FF] truncate">
                      {item.projectName}
                    </span>
                    <Badge
                      variant={
                        item.status === 'published'
                          ? 'success'
                          : item.status === 'active'
                          ? 'info'
                          : 'default'
                      }
                      className="capitalize flex-shrink-0"
                    >
                      {item.status}
                    </Badge>
                  </div>
                  <p className="text-xs text-[#A5AEC4] leading-relaxed">{item.label}</p>
                  <p className="font-mono text-[11px] text-[#A5AEC4]/70 mt-1.5">
                    {formatDateTime(item.timestamp)}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Website Project Overview Table */}
      {projectList.length > 0 && (
        <Card
          title="Website Project Overview"
          description="Quick status and compliance summary across your recent websites."
          padding="none"
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                  <th className="py-3.5 px-4">Project</th>
                  <th className="py-3.5 px-4">Status</th>
                  <th className="py-3.5 px-4">SEO</th>
                  <th className="py-3.5 px-4">GEO</th>
                  <th className="py-3.5 px-4">Updated</th>
                  <th className="py-3.5 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/10 text-sm">
                {projectList.slice(0, 6).map((p) => (
                  <tr key={p.id} className="hover:bg-white/5 transition-colors">
                    <td className="py-3.5 px-4 font-heading font-medium text-[#F5F7FF]">
                      <div className="flex items-center gap-2">
                        <span>{p.name}</span>
                        {p.is_archived && <Badge variant="warning">Archived</Badge>}
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <Badge
                        variant={
                          p.status === 'published'
                            ? 'success'
                            : p.status === 'active'
                            ? 'info'
                            : 'default'
                        }
                        className="capitalize"
                      >
                        {p.status}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4 font-mono tabular-nums text-[#A5AEC4]">
                      {p.seo_score !== undefined ? `${Math.round(p.seo_score)}%` : '—'}
                    </td>
                    <td className="py-3.5 px-4 font-mono tabular-nums text-[#A5AEC4]">
                      {p.geo_score !== undefined ? `${Math.round(p.geo_score)}%` : '—'}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-xs text-[#A5AEC4]/75">
                      {formatDate(p.updated_at || p.created_at)}
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <Link href={`/projects/${p.id}`}>
                        <Button size="sm" variant="ghost" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
                          Open
                        </Button>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
