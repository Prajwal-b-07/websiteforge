'use client';

import { useState, useMemo, Fragment } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import {
  AlertTriangle,
  Check,
  X,
  Download,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Progress } from '@/components/ui/Progress';
import { ConfirmModal } from '@/components/ui/Modal';
import { ScoreGauge } from './ScoreGauge';
import { cn, getSeverityBadgeClass } from '@/lib/utils';
import type { AnalysisReport, Issue } from '@/types';

interface QualityDashboardProps {
  report: AnalysisReport | null;
  seoScore: number;
  geoScore: number;
  qualityScore: number;
  onRunAnalysis: () => Promise<void>;
  onApproveIssue: (issueId: string) => Promise<void>;
  onRejectIssue: (issueId: string) => Promise<void>;
  onExportZip: () => Promise<void>;
  isAnalyzing?: boolean;
  isExporting?: boolean;
}

const PAGE_SIZE = 8;

export function QualityDashboard({
  report,
  seoScore,
  geoScore,
  qualityScore,
  onRunAnalysis,
  onApproveIssue,
  onRejectIssue,
  onExportZip,
  isAnalyzing = false,
  isExporting = false,
}: QualityDashboardProps) {
  const [page, setPage] = useState(1);
  const [confirmIssue, setConfirmIssue] = useState<Issue | null>(null);
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [expandedRowId, setExpandedRowId] = useState<string | null>(null);

  const issues = useMemo(() => report?.issues ?? [], [report]);

  const highCount = report?.high_priority ?? issues.filter((i) => i.severity === 'high').length;
  const mediumCount = report?.medium_priority ?? issues.filter((i) => i.severity === 'medium').length;
  const lowCount = report?.low_priority ?? issues.filter((i) => i.severity === 'low').length;

  const chartData = [
    { name: 'High Priority', count: highCount, color: '#EF4444' },
    { name: 'Medium Priority', count: mediumCount, color: '#F59E0B' },
    { name: 'Low Priority', count: lowCount, color: '#00F5FF' },
  ];

  const totalPages = Math.max(1, Math.ceil(issues.length / PAGE_SIZE));
  const paginatedIssues = issues.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const handleConfirmApprove = async () => {
    if (!confirmIssue) return;
    setProcessingId(confirmIssue.id);
    try {
      await onApproveIssue(confirmIssue.id);
      setConfirmIssue(null);
    } finally {
      setProcessingId(null);
    }
  };

  const handleReject = async (issueId: string) => {
    setProcessingId(issueId);
    try {
      await onRejectIssue(issueId);
    } finally {
      setProcessingId(null);
    }
  };

  return (
    <div className="space-y-6 page-enter">
      {/* Header actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF] tracking-tight">
            Quality Dashboard
          </h1>
          <p className="text-sm sm:text-base text-[#A5AEC4] mt-1">
            Review SEO, GEO, and content quality scores and approve recommended fixes.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="secondary"
            onClick={onRunAnalysis}
            isLoading={isAnalyzing}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Re-run Analysis
          </Button>
          <Button
            variant="primary"
            onClick={onExportZip}
            isLoading={isExporting}
            leftIcon={<Download className="h-4 w-4" />}
          >
            Export ZIP
          </Button>
        </div>
      </div>

      {/* Mandatory Disclaimer Box */}
      <div className="bg-[#F59E0B]/10 border border-[#F59E0B]/30 rounded-xl p-4 flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-[#F59E0B] flex-shrink-0 mt-0.5" />
        <p className="text-sm text-[#F5F7FF] font-medium">
          Scores represent compliance with documented SEO and GEO rules. They do not predict search rankings or guarantee AI citations.
        </p>
      </div>

      {/* Score Cards Row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card padding="lg" className="flex flex-col items-center text-center">
          <ScoreGauge score={seoScore} label="SEO Compliance Score" size="md" />
          <div className="w-full mt-4 pt-3 border-t border-white/10">
            <Progress value={seoScore} size="sm" color="auto" label="8 SEO Rules" showValue />
          </div>
        </Card>

        <Card padding="lg" className="flex flex-col items-center text-center">
          <ScoreGauge score={geoScore} label="GEO Compliance Score" size="md" />
          <div className="w-full mt-4 pt-3 border-t border-white/10">
            <Progress value={geoScore} size="sm" color="auto" label="6 GEO Rules" showValue />
          </div>
        </Card>

        <Card padding="lg" className="flex flex-col items-center text-center">
          <ScoreGauge score={qualityScore} label="Content Quality Score" size="md" />
          <div className="w-full mt-4 pt-3 border-t border-white/10">
            <Progress
              value={qualityScore}
              size="sm"
              color="auto"
              label="Combined Benchmark"
              showValue
            />
          </div>
        </Card>
      </div>

      {/* Issues Summary Bar Chart */}
      <Card
        title="Issues Summary by Severity"
        description={`Total issues detected: ${issues.length}`}
      >
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
              <XAxis
                dataKey="name"
                tick={{ fontSize: 12, fill: '#A5AEC4' }}
                axisLine={{ stroke: 'rgba(255,255,255,0.12)' }}
                tickLine={{ stroke: 'rgba(255,255,255,0.12)' }}
              />
              <YAxis
                allowDecimals={false}
                tick={{ fontSize: 12, fill: '#A5AEC4' }}
                axisLine={{ stroke: 'rgba(255,255,255,0.12)' }}
                tickLine={{ stroke: 'rgba(255,255,255,0.12)' }}
              />
              <Tooltip
                cursor={{ fill: 'rgba(0, 245, 255, 0.08)' }}
                contentStyle={{
                  backgroundColor: '#101526',
                  borderRadius: '10px',
                  border: '1px solid rgba(255,255,255,0.12)',
                  color: '#F5F7FF',
                  fontSize: '12px',
                }}
                itemStyle={{ color: '#F5F7FF' }}
                labelStyle={{ color: '#A5AEC4', fontWeight: 600 }}
              />
              <Bar dataKey="count" radius={[8, 8, 0, 0]} barSize={56}>
                {chartData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* Issues Table */}
      <Card
        title="Detected Issues & Recommendations"
        description="Approve fixes to automatically update your page and create a new version."
        padding="none"
      >
        {issues.length === 0 ? (
          <div className="p-8 text-center text-sm text-[#A5AEC4]">
            No issues found. Run analysis to inspect your generated website pages.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                    <th className="py-3.5 px-4">Severity</th>
                    <th className="py-3.5 px-4">Page</th>
                    <th className="py-3.5 px-4">Rule ID</th>
                    <th className="py-3.5 px-4">Description</th>
                    <th className="py-3.5 px-4">Status</th>
                    <th className="py-3.5 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10 text-sm">
                  {paginatedIssues.map((issue) => {
                    const isExpanded = expandedRowId === issue.id;
                    const hasExtra = Boolean(issue.why_it_matters || issue.recommended_fix);
                    return (
                      <Fragment key={issue.id}>
                        <tr className="hover:bg-white/[0.03] transition-colors">
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            <span
                              className={cn(
                                'inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold uppercase',
                                getSeverityBadgeClass(issue.severity)
                              )}
                            >
                              {issue.severity}
                            </span>
                          </td>
                          <td className="py-3.5 px-4 whitespace-nowrap font-mono text-xs text-[#00F5FF]">
                            /{issue.page_slug}
                          </td>
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            <Badge variant="default" numeric className="font-mono">
                              {issue.rule_id}
                            </Badge>
                          </td>
                          <td className="py-3.5 px-4 max-w-md">
                            <p className="text-[#F5F7FF] font-medium text-xs sm:text-sm">
                              {issue.description}
                            </p>
                            {hasExtra && (
                              <button
                                type="button"
                                onClick={() => setExpandedRowId(isExpanded ? null : issue.id)}
                                className="mt-1 inline-flex items-center gap-1 text-[11px] font-medium text-[#00F5FF] hover:text-[#67E8F9] transition-colors"
                              >
                                {isExpanded ? (
                                  <>
                                    <ChevronUp className="h-3 w-3" /> Hide details
                                  </>
                                ) : (
                                  <>
                                    <ChevronDown className="h-3 w-3" /> Why it matters &amp; fix
                                  </>
                                )}
                              </button>
                            )}
                          </td>
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            <Badge
                              variant={
                                issue.status === 'approved'
                                  ? 'success'
                                  : issue.status === 'rejected'
                                  ? 'danger'
                                  : 'warning'
                              }
                              className="capitalize"
                            >
                              {issue.status}
                            </Badge>
                          </td>
                          <td className="py-3.5 px-4 whitespace-nowrap text-right">
                            {issue.status === 'pending' ? (
                              <div className="inline-flex items-center gap-2">
                                <Button
                                  size="sm"
                                  variant="primary"
                                  disabled={processingId === issue.id}
                                  onClick={() => setConfirmIssue(issue)}
                                  leftIcon={<Check className="h-3.5 w-3.5" />}
                                >
                                  Approve
                                </Button>
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  disabled={processingId === issue.id}
                                  onClick={() => handleReject(issue.id)}
                                  leftIcon={<X className="h-3.5 w-3.5" />}
                                >
                                  Reject
                                </Button>
                              </div>
                            ) : (
                              <span className="text-xs font-mono text-[#A5AEC4]">—</span>
                            )}
                          </td>
                        </tr>
                        {isExpanded && hasExtra && (
                          <tr className="bg-[#080B14]/75">
                            <td colSpan={6} className="px-4 py-3">
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs animate-fade-in">
                                {issue.why_it_matters && (
                                  <div className="p-3 rounded-lg bg-[#101526]/85 border border-white/10">
                                    <span className="font-semibold text-[#F5F7FF]">
                                      Why it matters:{' '}
                                    </span>
                                    <span className="text-[#A5AEC4]">{issue.why_it_matters}</span>
                                  </div>
                                )}
                                {issue.recommended_fix && (
                                  <div className="p-3 rounded-lg bg-[#141B2D]/85 border border-[#00F5FF]/25">
                                    <span className="font-semibold text-[#00F5FF]">
                                      Recommended fix:{' '}
                                    </span>
                                    <span className="text-[#A5AEC4]">{issue.recommended_fix}</span>
                                  </div>
                                )}
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between px-4 py-3 border-t border-white/10 bg-[#080B14]/50">
                <p className="text-xs font-mono text-[#A5AEC4]">
                  Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, issues.length)} of{' '}
                  {issues.length} issues
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={page === 1}
                    onClick={() => setPage((p) => p - 1)}
                    leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                  >
                    Prev
                  </Button>
                  <span className="text-xs font-mono font-medium text-[#A5AEC4]">
                    Page {page} of {totalPages}
                  </span>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={page === totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    rightIcon={<ChevronRight className="h-3.5 w-3.5" />}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </>
        )}
      </Card>

      {/* Approve Confirmation Modal */}
      <ConfirmModal
        isOpen={!!confirmIssue}
        onClose={() => setConfirmIssue(null)}
        onConfirm={handleConfirmApprove}
        title="Approve & Apply Fix?"
        description={
          confirmIssue
            ? `This will apply the recommended correction for "${confirmIssue.rule_id}" on /${confirmIssue.page_slug} and create a new page version.`
            : ''
        }
        confirmLabel="Approve & Apply Fix"
        isLoading={!!processingId}
      />
    </div>
  );
}
