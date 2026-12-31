'use client';

import { useState } from 'react';
import {
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Sparkles,
  Info,
  AlertCircle,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Progress } from '@/components/ui/Progress';
import { IssueCard } from './IssueCard';
import { cn, isGeoRuleId } from '@/lib/utils';
import type { Issue } from '@/types';

export const GEO_RULES = [
  {
    id: 'ANSWER_FIRST',
    name: 'Answer-First Formatting',
    category: 'Answer-Readiness',
    description: 'Primary customer question answered directly in the first 2 sentences.',
    aiAssisted: true,
  },
  {
    id: 'ENTITY_CLARITY',
    name: 'Entity Clarity',
    category: 'Entity & NAP Clarity',
    description: 'Business name, location, and services appear clearly on Home and About pages.',
    aiAssisted: false,
  },
  {
    id: 'CONSISTENCY',
    name: 'Identity & NAP Consistency',
    category: 'Entity & NAP Clarity',
    description: 'Name, address, and contact details are consistent across content and JSON-LD.',
    aiAssisted: false,
  },
  {
    id: 'FAQ_COVERAGE',
    name: 'FAQ Coverage',
    category: 'FAQ & Citation Cues',
    description: 'At least 1 Q&A per service on FAQ and Services pages.',
    aiAssisted: false,
  },
  {
    id: 'SOURCE_CUES',
    name: 'Source & Citation Cues',
    category: 'FAQ & Citation Cues',
    description: 'Flags unsourced claims containing numbers, percentages, or dates.',
    aiAssisted: true,
  },
  {
    id: 'STRUCTURE',
    name: 'Semantic Structure & Lists',
    category: 'Answer-Readiness',
    description: 'Descriptive headings and structured list elements (<ul>/<ol>) present.',
    aiAssisted: false,
  },
];

interface GEOReportProps {
  issues: Issue[];
  hasReport: boolean;
  onApprove?: (issue: Issue) => void;
  onReject?: (issue: Issue) => void;
  processingId?: string | null;
}

export function GEOReport({
  issues,
  hasReport,
  onApprove,
  onReject,
  processingId,
}: GEOReportProps) {
  const [expandedRules, setExpandedRules] = useState<Record<string, boolean>>({});
  const geoIssues = issues.filter((i) => isGeoRuleId(i.rule_id));

  const ruleIssuesMap = new Map<string, Issue[]>();
  for (const issue of geoIssues) {
    if (issue.status === 'approved') continue;
    const key = issue.rule_id.toUpperCase();
    const list = ruleIssuesMap.get(key) || [];
    list.push(issue);
    ruleIssuesMap.set(key, list);
  }

  const categories = ['Answer-Readiness', 'Entity & NAP Clarity', 'FAQ & Citation Cues'].map(
    (cat) => {
      const catRules = GEO_RULES.filter((r) => r.category === cat);
      const catPassed = catRules.filter((r) => !(ruleIssuesMap.get(r.id)?.length)).length;
      const pct = hasReport ? Math.round((catPassed / catRules.length) * 100) : 0;
      return { name: cat, passed: catPassed, total: catRules.length, pct };
    }
  );

  const toggleRule = (id: string) => {
    setExpandedRules((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="space-y-6">
      {/* Mandatory Disclaimer Banner */}
      <div className="bg-[#00F5FF]/10 border border-[#00F5FF]/30 rounded-xl p-4 flex items-start gap-3">
        <AlertCircle className="h-5 w-5 text-[#00F5FF] flex-shrink-0 mt-0.5" />
        <div className="text-sm text-[#A5AEC4]">
          <span className="font-heading font-semibold text-[#F5F7FF]">GEO Compliance Notice: </span>
          GEO scores represent compliance with documented rules. They do not predict AI citations.
        </div>
      </div>

      {/* Category Progress Bars */}
      <Card
        title="GEO Dimension Breakdown"
        description="Compliance progress across answer-readiness, entity clarity, and citation cues."
      >
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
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

      {/* 6 GEO Rules Checklist */}
      <Card
        title="GEO Optimization Rules Checklist"
        description="Click any rule card to inspect flagged pages across all 6 Generative Engine Optimization rules."
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {GEO_RULES.map((rule, idx) => {
            const openIssues = ruleIssuesMap.get(rule.id) || [];
            const passed = hasReport && openIssues.length === 0;
            const isWarn = hasReport && openIssues.length > 0 && rule.aiAssisted;
            const isFail = hasReport && openIssues.length > 0 && !rule.aiAssisted;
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
                    : isWarn
                    ? 'border-[#F59E0B]/35 bg-[#F59E0B]/5'
                    : 'border-[#EF4444]/35 bg-[#EF4444]/5'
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
                    ) : isWarn ? (
                      <AlertTriangle className="h-5 w-5 text-[#F59E0B]" />
                    ) : (
                      <XCircle className="h-5 w-5 text-[#EF4444]" />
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
                        {rule.aiAssisted && (
                          <span
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-[#00F5FF] bg-[#00F5FF]/15 border border-[#00F5FF]/35 px-2 py-0.5 rounded-full cursor-help"
                            title="This is a suggestion based on AI analysis, not a guarantee"
                          >
                            <Sparkles className="h-3 w-3" />
                            AI Suggestion
                            <Info className="h-3 w-3 text-[#00F5FF]" />
                          </span>
                        )}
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
                      <div className="mt-2">
                        <Badge variant={passed ? 'success' : isFail ? 'danger' : 'warning'} numeric>
                          {passed
                            ? 'Passed'
                            : isWarn
                            ? `Review Suggestion (${openIssues.length})`
                            : `Needs Improvement (${openIssues.length})`}
                        </Badge>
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
      </Card>

      {/* Suggestions List */}
      <div className="space-y-3">
        <h3 className="text-base font-heading font-semibold text-[#F5F7FF]">
          AI-Assisted GEO Suggestions (<span className="font-mono">{geoIssues.length}</span>)
        </h3>
        {geoIssues.length === 0 ? (
          <Card padding="md" className="text-center text-sm text-[#A5AEC4]">
            {hasReport
              ? 'No outstanding GEO suggestions! All GEO checks passed.'
              : 'Run GEO Analysis to generate rule checks and AI-assisted suggestions.'}
          </Card>
        ) : (
          <div className="space-y-3">
            {geoIssues.map((issue) => (
              <IssueCard
                key={issue.id}
                issue={issue}
                onApprove={onApprove}
                onReject={onReject}
                isProcessing={processingId === issue.id}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
