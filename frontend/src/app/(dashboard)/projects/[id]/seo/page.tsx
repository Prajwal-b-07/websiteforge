'use client';

import { useState, useEffect, useMemo } from 'react';
import { useParams } from 'next/navigation';
import toast from 'react-hot-toast';
import {
  Search,
  Play,
  Tag,
  Image as ImageIcon,
  Hash,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Target,
} from 'lucide-react';
import { issues as issuesApi } from '@/lib/api';
import { useProject } from '@/hooks/useProject';
import { useAnalysis } from '@/hooks/useAnalysis';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Progress } from '@/components/ui/Progress';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import { ScoreGauge } from '@/components/analysis/ScoreGauge';
import { SEOReport } from '@/components/analysis/SEOReport';
import { isGeoRuleId } from '@/lib/utils';
import type { Issue } from '@/types';

export default function SEOAnalyzerPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { project, brief, pages, isLoading } = useProject(projectId);
  const { seoReport, isAnalyzing, fetchReports, runAnalysis, setSeoReport } =
    useAnalysis(projectId);
  const [processingId, setProcessingId] = useState<string | null>(null);

  useEffect(() => {
    fetchReports();
  }, [fetchReports]);

  const seoIssues = useMemo(() => {
    const all = seoReport?.issues ?? [];
    return all.filter((i) => !isGeoRuleId(i.rule_id));
  }, [seoReport]);

  // Per-page breakdown computed from issues
  const pageBreakdown = useMemo(() => {
    const slugs =
      pages.length > 0
        ? pages.map((p) => p.slug)
        : Array.from(new Set(seoIssues.map((i) => i.page_slug)));
    return slugs.map((slug) => {
      const pageIssues = seoIssues.filter(
        (i) => i.page_slug === slug && i.status !== 'approved'
      );
      const penalty = pageIssues.reduce(
        (acc, i) => acc + (i.severity === 'high' ? 18 : i.severity === 'medium' ? 10 : 5),
        0
      );
      const score = Math.max(0, Math.min(100, 100 - penalty));
      return { slug, score, issueCount: pageIssues.length };
    });
  }, [pages, seoIssues]);

  // Meta tag, image alt-text, and brief-derived keyword readiness benchmarks
  const seoHighlights = useMemo(() => {
    const openIssues = seoIssues.filter((i) => i.status !== 'approved');
    const metaIssues = openIssues.filter(
      (i) => i.rule_id === 'TITLE_LENGTH' || i.rule_id === 'META_DESC'
    );
    const imgAltIssues = openIssues.filter((i) => i.rule_id === 'IMG_ALT');
    const schemaIssues = openIssues.filter((i) => i.rule_id === 'SCHEMA_MISSING');

    const pageKeywords = pages.flatMap((p) => (Array.isArray(p.keywords) ? p.keywords : []));
    const briefKeywords = [
      ...(brief?.services ?? []),
      ...(brief?.niche ? [brief.niche] : []),
      ...(brief?.location ? [brief.location] : []),
    ];
    const uniqueKeywords = Array.from(new Set([...pageKeywords, ...briefKeywords])).filter(Boolean);

    const pagesWithValidMeta = pages.filter(
      (p) =>
        p.meta_title &&
        p.meta_title.length >= 20 &&
        p.meta_title.length <= 65 &&
        p.meta_description &&
        p.meta_description.length >= 70 &&
        p.meta_description.length <= 160
    ).length;

    const passedCount = Math.max(0, 8 - new Set(openIssues.map((i) => i.rule_id)).size);

    return {
      metaIssuesCount: metaIssues.length,
      imgAltIssuesCount: imgAltIssues.length,
      schemaReadyCount: Math.max(0, pages.length - schemaIssues.length),
      uniqueKeywords,
      pagesWithValidMeta,
      passedRulesCount: seoReport ? passedCount : 0,
      openIssuesCount: openIssues.length,
    };
  }, [pages, brief, seoIssues, seoReport]);

  const handleApprove = async (issue: Issue) => {
    setProcessingId(issue.id);
    try {
      const res = await issuesApi.approve(issue.id);
      if (seoReport) {
        setSeoReport({
          ...seoReport,
          issues: seoReport.issues.map((i) =>
            i.id === issue.id ? { ...i, status: 'approved' } : i
          ),
        });
      }
      toast.success(
        res.data.page_version != null
          ? `Fix applied, new version v${res.data.page_version} created`
          : res.data.message || 'Issue approved'
      );
    } catch {
      toast.error('Failed to approve fix.');
    } finally {
      setProcessingId(null);
    }
  };

  const handleReject = async (issue: Issue) => {
    setProcessingId(issue.id);
    try {
      await issuesApi.reject(issue.id);
      if (seoReport) {
        setSeoReport({
          ...seoReport,
          issues: seoReport.issues.map((i) =>
            i.id === issue.id ? { ...i, status: 'rejected' } : i
          ),
        });
      }
      toast.success('Issue rejected.');
    } catch {
      toast.error('Failed to reject issue.');
    } finally {
      setProcessingId(null);
    }
  };

  if (isLoading) return <AnalysisSkeleton />;

  const seoScore = seoReport?.seo_score ?? 0;

  return (
    <div className="space-y-6 page-enter">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF] tracking-tight">
            SEO Analyzer {project ? <span className="text-[#00F5FF]">· {project.name}</span> : ''}
          </h1>
          <p className="text-sm sm:text-base text-[#A5AEC4] mt-1">
            Audit your pages against 8 documented technical &amp; on-page SEO rules.
          </p>
        </div>
        <Button
          variant="primary"
          onClick={() => runAnalysis('seo')}
          isLoading={isAnalyzing}
          leftIcon={<Play className="h-4 w-4" />}
        >
          {isAnalyzing ? 'Analyzing...' : 'Run SEO Analysis'}
        </Button>
      </div>

      {/* Overall Score + Per-Page Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card padding="lg" className="flex flex-col items-center justify-center text-center">
          <ScoreGauge score={seoScore} label="Overall SEO Score" size="lg" />
          <p className="text-xs text-[#A5AEC4] mt-3">
            {seoReport
              ? `${seoHighlights.passedRulesCount}/8 rules passed · ${seoHighlights.openIssuesCount} open issue${
                  seoHighlights.openIssuesCount === 1 ? '' : 's'
                }`
              : 'Click "Run SEO Analysis" to evaluate your website'}
          </p>
        </Card>

        <Card
          title="Per-Page SEO Breakdown"
          description="Estimated compliance score and open issues per generated page."
          className="lg:col-span-2"
        >
          {pageBreakdown.length === 0 ? (
            <div className="py-8 text-center text-sm text-[#A5AEC4]">
              <Search className="h-8 w-8 text-[#A5AEC4]/70 mx-auto mb-2" />
              Run SEO analysis after generating pages to see per-page scores.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
              {pageBreakdown.map((item) => (
                <div
                  key={item.slug}
                  className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 space-y-2 hover:border-[#00F5FF]/35 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-heading font-semibold text-[#F5F7FF] capitalize">
                      /{item.slug}
                    </p>
                    <Badge
                      numeric
                      variant={
                        item.score >= 70
                          ? 'success'
                          : item.score >= 40
                          ? 'warning'
                          : 'danger'
                      }
                    >
                      {item.score}%
                    </Badge>
                  </div>
                  <Progress value={item.score} size="sm" color="auto" />
                  <p className="text-xs font-mono text-[#A5AEC4]">
                    {item.issueCount} open issue{item.issueCount === 1 ? '' : 's'}
                  </p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Keyword Research & Competitor Readiness Benchmarks + Meta & Alt-Text Analysis */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card padding="md">
          <div className="flex items-start justify-between gap-3">
            <div className="flex-1">
              <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4]">
                <Tag className="h-3.5 w-3.5 text-[#00F5FF]" />
                Meta Tag Analysis
              </div>
              <p className="text-lg font-heading font-bold text-[#F5F7FF] mt-1 font-mono tabular-nums">
                {pages.length > 0
                  ? `${seoHighlights.pagesWithValidMeta}/${pages.length} Optimal`
                  : 'No Pages'}
              </p>
              <p className="text-xs text-[#A5AEC4] mt-1">
                {seoHighlights.metaIssuesCount === 0
                  ? 'Titles (20–65) and meta descriptions (70–160) pass rule checks.'
                  : `${seoHighlights.metaIssuesCount} title or meta description warning(s).`}
              </p>
            </div>
            {seoHighlights.metaIssuesCount === 0 ? (
              <CheckCircle2 className="h-5 w-5 text-[#39FF88] flex-shrink-0" />
            ) : (
              <AlertTriangle className="h-5 w-5 text-[#F59E0B] flex-shrink-0" />
            )}
          </div>
        </Card>

        <Card padding="md">
          <div className="flex items-start justify-between gap-3">
            <div className="flex-1">
              <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4]">
                <ImageIcon className="h-3.5 w-3.5 text-[#00F5FF]" />
                Image Alt-Text Analysis
              </div>
              <p className="text-lg font-heading font-bold text-[#F5F7FF] mt-1 font-mono tabular-nums">
                {seoHighlights.imgAltIssuesCount === 0
                  ? '100% Covered'
                  : `${seoHighlights.imgAltIssuesCount} Missing`}
              </p>
              <p className="text-xs text-[#A5AEC4] mt-1">
                {seoHighlights.imgAltIssuesCount === 0
                  ? 'Every informative <img> element includes descriptive alt attributes.'
                  : 'Add descriptive alt text to informative images for accessibility & SEO.'}
              </p>
            </div>
            {seoHighlights.imgAltIssuesCount === 0 ? (
              <CheckCircle2 className="h-5 w-5 text-[#39FF88] flex-shrink-0" />
            ) : (
              <XCircle className="h-5 w-5 text-[#EF4444] flex-shrink-0" />
            )}
          </div>
        </Card>

        <Card padding="md">
          <div className="flex items-start justify-between gap-3">
            <div className="flex-1">
              <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4]">
                <Target className="h-3.5 w-3.5 text-[#00F5FF]" />
                Compliance Readiness Benchmark
              </div>
              <p className="text-lg font-heading font-bold text-[#F5F7FF] mt-1 font-mono tabular-nums">
                {seoScore >= 70 ? 'Target Met (≥70%)' : 'Target: 70%+'}
              </p>
              <p className="text-xs text-[#A5AEC4] mt-1">
                {pages.length > 0
                  ? `${seoHighlights.schemaReadyCount}/${pages.length} page(s) carry valid JSON-LD schema.`
                  : 'Generate pages to benchmark schema & technical readiness.'}
              </p>
            </div>
            <Badge variant={seoScore >= 70 ? 'success' : seoScore >= 40 ? 'warning' : 'default'} numeric>
              {seoScore}%
            </Badge>
          </div>
        </Card>
      </div>

      {/* Brief-Derived Keyword Themes */}
      <Card
        title="Keyword Themes & Target Coverage"
        description="Brief-derived keyword themes & rule-based compliance benchmarks (no live search volume estimates)."
        padding="md"
        headerAction={
          <Badge variant="info" numeric>
            <Hash className="h-3 w-3" />
            {seoHighlights.uniqueKeywords.length} Themes
          </Badge>
        }
      >
        {seoHighlights.uniqueKeywords.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {seoHighlights.uniqueKeywords.map((kw) => (
              <Badge key={kw} variant="info">
                {kw}
              </Badge>
            ))}
          </div>
        ) : (
          <p className="text-xs text-[#A5AEC4]">
            Target keywords appear here once your Business Brief and Content Plan pages are generated.
          </p>
        )}
      </Card>

      {/* Expandable Detailed Audit Results + Issues */}
      <SEOReport
        issues={seoIssues}
        hasReport={!!seoReport}
        onApprove={handleApprove}
        onReject={handleReject}
        processingId={processingId}
      />
    </div>
  );
}
