'use client';

import { useState } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  AlertOctagon,
  Info,
  XCircle,
  ShieldCheck,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Progress } from '@/components/ui/Progress';
import { IssueCard } from './IssueCard';
import { cn } from '@/lib/utils';
import type { Issue } from '@/types';

export const SEO_RULES = [
  {
    id: 'TITLE_LENGTH',
    name: 'Title Tag Length',
    category: 'Metadata & Titles',
    description: 'Page <title> is descriptive and between 20–65 characters.',
    severity: 'medium' as const,
  },
  {
    id: 'META_DESC',
    name: 'Meta Description',
    category: 'Metadata & Titles',
    description: 'Meta description exists and is between 70–160 characters.',
    severity: 'medium' as const,
  },
  {
    id: 'H1_COUNT',
    name: 'Single H1 Heading',
    category: 'Headings & Structure',
    description: 'Each page contains exactly one <h1> tag defining its main topic.',
    severity: 'high' as const,
  },
  {
    id: 'HEADING_SKIP',
    name: 'Heading Hierarchy',
    category: 'Headings & Structure',
    description: 'Heading levels progress sequentially without gaps (H1 → H2 → H3).',
    severity: 'medium' as const,
  },
  {
    id: 'IMG_ALT',
    name: 'Image Alt Attributes',
    category: 'Accessibility & Media',
    description: 'All informative images include descriptive alt text.',
    severity: 'high' as const,
  },
  {
    id: 'VIEWPORT',
    name: 'Mobile Viewport Tag',
    category: 'Accessibility & Media',
    description: 'Responsive viewport <meta name="viewport"> tag is present.',
    severity: 'high' as const,
  },
  {
    id: 'SCHEMA_MISSING',
    name: 'JSON-LD Structured Data',
    category: 'Links & Schema',
    description: 'Valid application/ld+json schema block is embedded.',
    severity: 'medium' as const,
  },
  {
    id: 'INTERNAL_LINKS',
    name: 'Internal Linking',
    category: 'Links & Schema',
    description: 'Pages include at least 2 internal navigation or cross-links.',
    severity: 'low' as const,
  },
];

interface SEOReportProps {
  issues: Issue[];
  hasReport?: boolean;
  onApprove?: (issue: Issue) => void;
  onReject?: (issue: Issue) => void;
  processingId?: string | null;
}

export function SEOReport({
  issues,
  hasReport = true,
  onApprove,
  onReject,
  processingId,
}: SEOReportProps) {
  const [checklistExpanded, setChecklistExpanded] = useState(true);
  const [expandedRules, setExpandedRules] = useState<Record<string, boolean>>({});

  const highIssues = issues.filter((i) => i.severity === 'high');
  const mediumIssues = issues.filter((i) => i.severity === 'medium');
  const lowIssues = issues.filter((i) => i.severity === 'low');

  const ruleIssuesMap = new Map<string, Issue[]>();
  for (const issue of issues) {
    if (issue.status === 'approved') continue;
    const key = issue.rule_id.toUpperCase();
    const list = ruleIssuesMap.get(key) || [];
    list.push(issue);
    ruleIssuesMap.set(key, list);
  }

  const passedCount = SEO_RULES.filter((r) => !(ruleIssuesMap.get(r.id)?.length)).length;

  const categories = [
    'Metadata & Titles',
    'Headings & Structure',
    'Accessibility & Media',
    'Links & Schema',
  ].map((cat) => {
    const catRules = SEO_RULES.filter((r) => r.category === cat);
    const catPassed = catRules.filter((r) => !(ruleIssuesMap.get(r.id)?.length)).length;
    const pct = hasReport ? Math.round((catPassed / catRules.length) * 100) : 0;
    return { name: cat, passed: catPassed, total: catRules.length, pct };
  });

  const toggleRule = (id: string) => {
    setExpandedRules((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const groups = [
    {
      key: 'high',
      title: 'High Priority',
      icon: AlertOctagon,
      iconColor: 'text-[#EF4444]',
      badgeVariant: 'danger' as const,
      items: highIssues,
    },
    {
      key: 'medium',
      title: 'Medium Priority',
      icon: AlertTriangle,
      iconColor: 'text-[#F59E0B]',
      badgeVariant: 'warning' as const,
      items: mediumIssues,
    },
    {
      key: 'low',
      title: 'Low Priority',
      icon: Info,
      iconColor: 'text-[#00F5FF]',
      badgeVariant: 'info' as const,
      items: lowIssues,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Category Progress Breakdown */}
      <Card
        title="SEO Category Compliance"
        description="Pass-rate progress across core technical and on-page rule categories."
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {categories.map((cat) => (
            <div
              key={cat.name}
              className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 space-y-2.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-heading font-semibold text-[#F5F7FF] truncate">
                  {cat.name}
                </span>
                <span className="text-xs font-mono text-[#A5AEC4]">
                  {hasReport ? `${cat.passed}/${cat.total}` : '—'}
                </span>
              </div>
              <Progress
                value={cat.pct}
                size="sm"
                color={hasReport ? 'auto' : 'primary'}
                showValue={hasReport}
              />
            </div>
          ))}
        </div>
      </Card>

      {/* Expandable Detailed Audit Results (8 SEO Rules Checklist) */}
      <Card
        title="Detailed Audit Results (8 SEO Rules)"
        description="Click any rule to expand page-level audit findings or click the header toggle."
        headerAction={
          <div className="flex items-center gap-2">
            {hasReport && (
              <Badge variant="info" numeric>
                <ShieldCheck className="h-3.5 w-3.5" />
                {passedCount}/{SEO_RULES.length} Passed
              </Badge>
            )}
            <button
              type="button"
              onClick={() => setChecklistExpanded((v) => !v)}
              className="p-1.5 rounded-lg border border-white/10 bg-[#080B14]/80 text-[#A5AEC4] hover:text-[#F5F7FF] hover:border-[#00F5FF]/40 transition-colors"
              aria-label="Toggle SEO rules checklist"
            >
              {checklistExpanded ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </button>
          </div>
        }
      >
        {checklistExpanded && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 animate-fade-in">
            {SEO_RULES.map((rule, idx) => {
              const openIssues = ruleIssuesMap.get(rule.id) || [];
              const passed = hasReport && openIssues.length === 0;
              const isHighFail = hasReport && openIssues.some((i) => i.severity === 'high');
              const isWarn = hasReport && openIssues.length > 0 && !isHighFail;
              const isExpanded = !!expandedRules[rule.id];

              return (
                <div
                  key={rule.id}
                  className={cn(
                    'p-4 rounded-xl border transition-colors',
                    !hasReport
                      ? 'border-white/10 bg-[#080B14]/75'
                      : passed
                      ? 'border-[#39FF88]/30 bg-[#39FF88]/5'
                      : isHighFail
                      ? 'border-[#EF4444]/35 bg-[#EF4444]/5'
                      : 'border-[#F59E0B]/35 bg-[#F59E0B]/5'
                  )}
                >
                  <button
                    type="button"
                    onClick={() => toggleRule(rule.id)}
                    className="w-full text-left flex items-start gap-3"
                  >
                    <div className="mt-0.5 flex-shrink-0">
                      {!hasReport ? (
                        <div className="w-5 h-5 rounded-full border-2 border-white/15 flex items-center justify-center text-[10px] font-mono font-bold text-[#A5AEC4]">
                          {idx + 1}
                        </div>
                      ) : passed ? (
                        <CheckCircle2 className="h-5 w-5 text-[#39FF88]" />
                      ) : isHighFail ? (
                        <XCircle className="h-5 w-5 text-[#EF4444]" />
                      ) : (
                        <AlertTriangle className="h-5 w-5 text-[#F59E0B]" />
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-mono font-semibold text-[#00F5FF]">
                            {rule.id}
                          </span>
                          <h4 className="text-sm font-heading font-semibold text-[#F5F7FF]">
                            {rule.name}
                          </h4>
                        </div>
                        {openIssues.length > 0 &&
                          (isExpanded ? (
                            <ChevronUp className="h-3.5 w-3.5 text-[#A5AEC4]" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5 text-[#A5AEC4]" />
                          ))}
                      </div>
                      <p className="text-xs text-[#A5AEC4]">{rule.description}</p>
                      {hasReport && (
                        <div className="mt-2 flex items-center gap-2">
                          <Badge
                            variant={passed ? 'success' : isHighFail ? 'danger' : 'warning'}
                            numeric
                          >
                            {passed
                              ? 'Passed'
                              : isWarn
                              ? `Warning (${openIssues.length})`
                              : `Failed (${openIssues.length})`}
                          </Badge>
                          <span className="text-[11px] text-[#A5AEC4]/80">{rule.category}</span>
                        </div>
                      )}
                    </div>
                  </button>

                  {isExpanded && openIssues.length > 0 && (
                    <div className="mt-3 pt-2.5 border-t border-white/10 space-y-1.5 pl-8 animate-fade-in">
                      {openIssues.map((iss) => (
                        <div key={iss.id} className="text-xs text-[#A5AEC4] flex items-start gap-2">
                          <span className="font-mono text-[#00F5FF] flex-shrink-0">
                            /{iss.page_slug}
                          </span>
                          <span>{iss.description}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* Issues Grouped by Severity */}
      {issues.length === 0 ? (
        <div className="bg-[#39FF88]/10 border border-[#39FF88]/30 rounded-xl p-6 text-center">
          <CheckCircle2 className="h-10 w-10 text-[#39FF88] mx-auto mb-2" />
          <h3 className="font-heading font-semibold text-[#F5F7FF]">All SEO Checks Passed!</h3>
          <p className="text-sm text-[#A5AEC4] mt-1">
            No SEO issues were detected across your pages.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          {groups.map((group) => {
            if (group.items.length === 0) return null;
            const Icon = group.icon;
            return (
              <div key={group.key} className="space-y-3">
                <div className="flex items-center gap-2">
                  <Icon className={`h-5 w-5 ${group.iconColor}`} />
                  <h3 className="text-base font-heading font-semibold text-[#F5F7FF]">
                    {group.title}
                  </h3>
                  <Badge variant={group.badgeVariant} numeric>
                    {group.items.length}
                  </Badge>
                </div>
                <div className="space-y-3">
                  {group.items.map((issue) => (
                    <IssueCard
                      key={issue.id}
                      issue={issue}
                      onApprove={onApprove}
                      onReject={onReject}
                      isProcessing={processingId === issue.id}
                    />
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
