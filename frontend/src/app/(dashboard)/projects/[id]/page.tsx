'use client';

import { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import {
  FileText,
  Map,
  Code2,
  Search,
  Globe,
  BarChart3,
  CheckCircle2,
  Circle,
  ArrowRight,
  Download,
  Rocket,
  Clock,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useProject } from '@/hooks/useProject';
import { useAnalysis } from '@/hooks/useAnalysis';
import { exportApi, projects as projectsApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { ConfirmModal } from '@/components/ui/Modal';
import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { DashboardSkeleton } from '@/components/ui/Skeleton';
import { ScoreGauge } from '@/components/analysis/ScoreGauge';
import { formatDate, formatDateTime, cn } from '@/lib/utils';
import type { AuditHistoryItem } from '@/types';

export default function ProjectOverviewPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { project, brief, pages, isLoading, error, refetch } = useProject(projectId);
  const { latestReport, fetchReports } = useAnalysis(projectId);

  const [auditLogs, setAuditLogs] = useState<AuditHistoryItem[]>([]);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [publishModalOpen, setPublishModalOpen] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);

  const fetchAudit = useCallback(async () => {
    if (!projectId) return;
    setLoadingAudit(true);
    try {
      const res = await projectsApi.getAuditHistory(projectId);
      setAuditLogs(res.data);
    } catch {
      setAuditLogs([]);
    } finally {
      setLoadingAudit(false);
    }
  }, [projectId]);

  useEffect(() => {
    fetchReports();
    fetchAudit();
  }, [fetchReports, fetchAudit]);

  const handlePublish = async () => {
    setIsPublishing(true);
    try {
      await projectsApi.publish(projectId);
      toast.success('Website published!');
      setPublishModalOpen(false);
      await Promise.all([refetch(), fetchAudit()]);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to publish website.';
      toast.error(msg);
    } finally {
      setIsPublishing(false);
    }
  };

  const handleExport = async () => {
    try {
      const res = await exportApi.downloadZip(projectId);
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${project?.name || 'website'}_export.zip`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      toast.success('Website ZIP downloaded!');
      fetchAudit();
    } catch {
      toast.error('Export failed. Generate website pages first.');
    }
  };

  if (isLoading) return <DashboardSkeleton />;

  if (error || !project) {
    return (
      <Card className="text-center py-12">
        <p className="text-[#EF4444] font-medium">{error || 'Project not found'}</p>
        <Link href="/projects" className="mt-4 inline-block">
          <Button variant="secondary">Back to Projects</Button>
        </Link>
      </Card>
    );
  }

  const hasBrief = !!brief;
  const hasPlan =
    hasBrief &&
    (pages.length > 0 ||
      (typeof window !== 'undefined' && !!localStorage.getItem(`wf_plan_${projectId}`)));
  const hasGenerated = pages.length > 0 || project.status !== 'draft';
  const hasAnalyzed = !!latestReport;

  const steps = [
    {
      label: 'Brief',
      done: hasBrief,
      href: `/projects/${projectId}/brief`,
      icon: FileText,
      desc: 'Analyze your business info',
    },
    {
      label: 'Plan',
      done: hasPlan,
      href: `/projects/${projectId}/plan`,
      icon: Map,
      desc: 'Review sitemap & keywords',
    },
    {
      label: 'Generated',
      done: hasGenerated,
      href: `/projects/${projectId}/editor`,
      icon: Code2,
      desc: 'Edit pages & live preview',
    },
    {
      label: 'Analyzed',
      done: hasAnalyzed,
      href: `/projects/${projectId}/reports`,
      icon: BarChart3,
      desc: 'SEO, GEO & Quality reports',
    },
  ];

  const statusVariant =
    project.status === 'published'
      ? 'success'
      : project.status === 'active'
      ? 'info'
      : 'default';

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#F5F7FF]">
              {project.name}
            </h1>
            <Badge variant={statusVariant} dot className="capitalize">
              {project.status}
            </Badge>
            {project.is_archived && <Badge variant="warning">Archived</Badge>}
          </div>
          <p className="text-sm text-[#A5AEC4] mt-1.5">
            {project.description || 'AI-powered business website project'} · Created{' '}
            <span className="font-mono text-xs text-[#A5AEC4]/80">
              {formatDate(project.created_at)}
            </span>
          </p>
        </div>
        {hasGenerated && (
          <div className="flex flex-wrap items-center gap-2.5">
            {pages.length > 0 && project.status !== 'published' && (
              <Button
                variant="secondary"
                onClick={() => setPublishModalOpen(true)}
                leftIcon={<Rocket className="h-4 w-4 text-[#00F5FF]" />}
              >
                Publish Website
              </Button>
            )}
            <Button
              variant="primary"
              onClick={handleExport}
              leftIcon={<Download className="h-4 w-4" />}
            >
              Export ZIP
            </Button>
          </div>
        )}
      </div>

      {/* Progress Tracker */}
      <Card
        title="Workflow Progress"
        description="Follow each step to build, optimize, and export your website."
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {steps.map((step, idx) => {
            const Icon = step.icon;
            return (
              <Link
                key={step.label}
                href={step.href}
                className={cn(
                  'group p-4 rounded-xl border transition-all duration-200 hover:-translate-y-0.5',
                  step.done
                    ? 'bg-[#2979FF]/15 border-[#00F5FF]/35 hover:border-[#00F5FF]/65'
                    : 'bg-[#080B14]/70 border-white/10 hover:bg-[#101526] hover:border-[#2979FF]/50'
                )}
              >
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-[#A5AEC4]">
                      0{idx + 1}
                    </span>
                    <Icon
                      className={cn(
                        'h-4 w-4 transition-colors',
                        step.done ? 'text-[#00F5FF]' : 'text-[#2979FF]'
                      )}
                    />
                  </div>
                  {step.done ? (
                    <CheckCircle2 className="h-5 w-5 text-[#39FF88]" />
                  ) : (
                    <Circle className="h-5 w-5 text-white/20" />
                  )}
                </div>
                <h3 className="font-heading font-semibold text-sm text-[#F5F7FF] group-hover:text-[#00F5FF] transition-colors">
                  {step.label}
                </h3>
                <p className="text-xs text-[#A5AEC4] mt-1 leading-relaxed">{step.desc}</p>
              </Link>
            );
          })}
        </div>
      </Card>

      {/* Last Analysis Scores if available */}
      {(latestReport || project.seo_score !== undefined || project.geo_score !== undefined) && (
        <Card
          title="Latest Analysis Scores"
          description="Compliance snapshot from your most recent scan."
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 py-2">
            <div className="flex flex-col items-center">
              <ScoreGauge
                score={latestReport?.seo_score ?? project.seo_score ?? 0}
                label="SEO Score"
                size="sm"
                colorOverride="#2979FF"
              />
            </div>
            <div className="flex flex-col items-center">
              <ScoreGauge
                score={latestReport?.geo_score ?? project.geo_score ?? 0}
                label="GEO Score"
                size="sm"
                colorOverride="#00F5FF"
              />
            </div>
            <div className="flex flex-col items-center justify-center text-center">
              <p className="text-3xl font-bold text-[#F5F7FF]">
                <AnimatedCounter value={latestReport?.total_issues ?? 0} />
              </p>
              <p className="text-xs text-[#A5AEC4] mt-1">Total Issues Detected</p>
              <Link href={`/projects/${projectId}/reports`} className="mt-3">
                <Button size="sm" variant="secondary" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
                  View Full Report
                </Button>
              </Link>
            </div>
          </div>
        </Card>
      )}

      {/* Quick Links */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {[
          {
            title: 'SEO Analyzer',
            desc: 'Audit meta tags, headings, alt text, and semantic HTML.',
            href: `/projects/${projectId}/seo`,
            icon: Search,
            color: 'bg-[#2979FF]/20 border border-[#2979FF]/35 text-[#2979FF]',
          },
          {
            title: 'GEO Optimizer',
            desc: 'Check AI search readiness and structured data schema.',
            href: `/projects/${projectId}/geo`,
            icon: Globe,
            color: 'bg-[#00F5FF]/15 border border-[#00F5FF]/35 text-[#00F5FF]',
          },
          {
            title: 'Website Editor',
            desc: 'Customize page copy, metadata, and inspect version history.',
            href: `/projects/${projectId}/editor`,
            icon: Code2,
            color: 'bg-[#39FF88]/15 border border-[#39FF88]/35 text-[#39FF88]',
          },
        ].map((item) => (
          <Link key={item.title} href={item.href}>
            <Card hover padding="md" className="h-full">
              <div className="flex items-start gap-3">
                <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${item.color}`}>
                  <item.icon className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="font-heading font-semibold text-sm text-[#F5F7FF]">
                    {item.title}
                  </h3>
                  <p className="text-xs text-[#A5AEC4] mt-1 leading-relaxed">{item.desc}</p>
                </div>
              </div>
            </Card>
          </Link>
        ))}
      </div>

      {/* Audit History */}
      <Card
        title="Audit History"
        description="Chronological log of edits, fix approvals, exports, and publish events."
        headerAction={<Clock className="h-5 w-5 text-[#00F5FF]" />}
      >
        {loadingAudit ? (
          <p className="text-sm text-[#A5AEC4]">Loading audit log...</p>
        ) : auditLogs.length === 0 ? (
          <p className="text-sm text-[#A5AEC4]">
            No audit events recorded yet. Actions like page edits, issue approvals, exports, and publishing appear here.
          </p>
        ) : (
          <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
            {auditLogs.map((entry) => (
              <div
                key={entry.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="info" className="font-mono">
                      {entry.action}
                    </Badge>
                    <Badge variant="default" className="capitalize">
                      {entry.entity_type}
                    </Badge>
                  </div>
                  {(entry.new_value || entry.old_value) && (
                    <p className="text-xs text-[#A5AEC4] font-mono truncate max-w-xl">
                      {entry.new_value
                        ? JSON.stringify(entry.new_value)
                        : JSON.stringify(entry.old_value)}
                    </p>
                  )}
                </div>
                <span className="font-mono text-xs text-[#A5AEC4]/75 whitespace-nowrap">
                  {formatDateTime(entry.created_at)}
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>

      <ConfirmModal
        isOpen={publishModalOpen}
        onClose={() => setPublishModalOpen(false)}
        onConfirm={handlePublish}
        title="Publish Website?"
        description={`This will mark "${project.name}" as published and record the release in your project's audit history.`}
        confirmLabel="Publish Website"
        isLoading={isPublishing}
      />
    </div>
  );
}
