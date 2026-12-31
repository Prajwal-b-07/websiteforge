'use client';

import { useState, useEffect, useMemo } from 'react';
import { useParams } from 'next/navigation';
import toast from 'react-hot-toast';
import { Play, Sparkles, CheckCircle2, AlertTriangle, XCircle } from 'lucide-react';
import { issues as issuesApi } from '@/lib/api';
import { useProject } from '@/hooks/useProject';
import { useAnalysis } from '@/hooks/useAnalysis';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import { ScoreGauge } from '@/components/analysis/ScoreGauge';
import { GEOReport } from '@/components/analysis/GEOReport';
import { isGeoRuleId } from '@/lib/utils';
import type { Issue } from '@/types';

export default function GEOOptimizerPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { project, isLoading } = useProject(projectId);
  const { geoReport, isAnalyzing, fetchReports, runAnalysis, setGeoReport } =
    useAnalysis(projectId);
  const [processingId, setProcessingId] = useState<string | null>(null);

  useEffect(() => {
    fetchReports();
  }, [fetchReports]);

  const geoMetrics = useMemo(() => {
    const geoIssues = (geoReport?.issues ?? []).filter(
      (i) => isGeoRuleId(i.rule_id) && i.status !== 'approved'
    );
    const hasRuleIssue = (ruleId: string) =>
      geoIssues.some((i) => i.rule_id.toUpperCase() === ruleId);

    return [
      {
        label: 'Answer-First Readiness',
        passed: !!geoReport && !hasRuleIssue('ANSWER_FIRST'),
        isWarning: true,
      },
      {
        label: 'Entity Clarity',
        passed: !!geoReport && !hasRuleIssue('ENTITY_CLARITY'),
        isWarning: false,
      },
      {
        label: 'FAQ Answer Coverage',
        passed: !!geoReport && !hasRuleIssue('FAQ_COVERAGE'),
        isWarning: false,
      },
      {
        label: 'Source & Citation Cues',
        passed: !!geoReport && !hasRuleIssue('SOURCE_CUES'),
        isWarning: true,
      },
    ];
  }, [geoReport]);

  const handleApprove = async (issue: Issue) => {
    setProcessingId(issue.id);
    try {
      const res = await issuesApi.approve(issue.id);
      if (geoReport) {
        setGeoReport({
          ...geoReport,
          issues: geoReport.issues.map((i) =>
            i.id === issue.id ? { ...i, status: 'approved' } : i
          ),
        });
      }
      toast.success(
        res.data.page_version != null
          ? `Fix applied, new version v${res.data.page_version} created`
          : res.data.message || 'Suggestion approved'
      );
    } catch {
      toast.error('Failed to approve suggestion.');
    } finally {
      setProcessingId(null);
    }
  };

  const handleReject = async (issue: Issue) => {
    setProcessingId(issue.id);
    try {
      await issuesApi.reject(issue.id);
      if (geoReport) {
        setGeoReport({
          ...geoReport,
          issues: geoReport.issues.map((i) =>
            i.id === issue.id ? { ...i, status: 'rejected' } : i
          ),
        });
      }
      toast.success('Suggestion dismissed.');
    } catch {
      toast.error('Failed to reject suggestion.');
    } finally {
      setProcessingId(null);
    }
  };

  if (isLoading) return <AnalysisSkeleton />;

  const geoScore = geoReport?.geo_score ?? 0;

  return (
    <div className="space-y-6 page-enter">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF] tracking-tight">
            GEO Optimizer {project ? <span className="text-[#00F5FF]">· {project.name}</span> : ''}
          </h1>
          <p className="text-sm sm:text-base text-[#A5AEC4] mt-1">
            Optimize your website for Generative Engine Optimization (AI search engines &amp; answer citations).
          </p>
        </div>
        <Button
          variant="primary"
          onClick={() => runAnalysis('geo')}
          isLoading={isAnalyzing}
          leftIcon={<Play className="h-4 w-4" />}
        >
          {isAnalyzing ? 'Analyzing...' : 'Run GEO Analysis'}
        </Button>
      </div>

      {/* Overall GEO Gauge & AI Readability / Answer-Readiness Evaluation */}
      <Card padding="lg" className="flex flex-col lg:flex-row items-center gap-6">
        <ScoreGauge score={geoScore} label="Overall GEO Score" size="lg" />
        <div className="flex-1 space-y-4 text-center lg:text-left">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-[#00F5FF] mb-1">
              <Sparkles className="h-3.5 w-3.5" />
              AI Readability &amp; Answer-Readiness Evaluation
            </div>
            <h2 className="text-lg font-heading font-semibold text-[#F5F7FF]">
              Generative Engine Optimization Compliance
            </h2>
            <p className="text-sm text-[#A5AEC4] max-w-2xl mt-1">
              Measures how well your pages follow structured entity clarity, Q&amp;A formatting,
              JSON-LD schema markup, and semantic HTML guidelines used by modern AI crawlers.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2.5">
            {geoMetrics.map((metric) => (
              <div
                key={metric.label}
                className="flex items-center justify-between gap-2 px-3 py-2.5 rounded-lg bg-[#080B14]/75 border border-white/10"
              >
                <span className="text-xs font-medium text-[#A5AEC4] truncate">
                  {metric.label}
                </span>
                {!geoReport ? (
                  <Badge variant="default">Pending</Badge>
                ) : metric.passed ? (
                  <CheckCircle2 className="h-4 w-4 text-[#39FF88] flex-shrink-0" />
                ) : metric.isWarning ? (
                  <AlertTriangle className="h-4 w-4 text-[#F59E0B] flex-shrink-0" />
                ) : (
                  <XCircle className="h-4 w-4 text-[#EF4444] flex-shrink-0" />
                )}
              </div>
            ))}
          </div>
        </div>
      </Card>

      {/* Rules Checklist + AI Suggestions */}
      <GEOReport
        issues={geoReport?.issues ?? []}
        hasReport={!!geoReport}
        onApprove={handleApprove}
        onReject={handleReject}
        processingId={processingId}
      />
    </div>
  );
}
