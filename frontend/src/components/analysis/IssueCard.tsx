'use client';

import { useState } from 'react';
import {
  ChevronDown,
  ChevronUp,
  Check,
  X,
  Sparkles,
  Info,
  FileCode2,
  Wrench,
  BookOpen,
} from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { cn, getSeverityBadgeClass, isGeoAiSuggestedRule } from '@/lib/utils';
import type { Issue } from '@/types';

interface IssueCardProps {
  issue: Issue;
  onApprove?: (issue: Issue) => void;
  onReject?: (issue: Issue) => void;
  isProcessing?: boolean;
}

export function IssueCard({
  issue,
  onApprove,
  onReject,
  isProcessing = false,
}: IssueCardProps) {
  const [expanded, setExpanded] = useState(false);

  const isGeoAiSuggestion = isGeoAiSuggestedRule(issue.rule_id);
  const statusVariant =
    issue.status === 'approved'
      ? 'success'
      : issue.status === 'rejected'
      ? 'danger'
      : 'warning';

  const hasDetails = Boolean(issue.why_it_matters || issue.recommended_fix);

  return (
    <div className="bg-[#141B2D]/75 backdrop-blur-xl rounded-xl border border-white/10 p-4 shadow-lg shadow-black/25 hover:border-[#00F5FF]/40 transition-all duration-200">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div className="space-y-2 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={cn(
                'inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold uppercase',
                getSeverityBadgeClass(issue.severity)
              )}
            >
              {issue.severity}
            </span>
            <Badge variant="default" numeric className="font-mono">
              {issue.rule_id}
            </Badge>
            <span className="inline-flex items-center gap-1 text-xs font-mono text-[#A5AEC4]">
              <FileCode2 className="h-3.5 w-3.5 text-[#00F5FF]" />
              /{issue.page_slug}
            </span>
            {isGeoAiSuggestion && (
              <span
                className="inline-flex items-center gap-1 text-xs font-medium text-[#00F5FF] bg-[#00F5FF]/15 border border-[#00F5FF]/35 px-2 py-0.5 rounded-full"
                title="This is a suggestion based on AI analysis, not a guarantee"
              >
                <Sparkles className="h-3 w-3" />
                AI Suggestion
                <Info className="h-3 w-3 text-[#00F5FF]" />
              </span>
            )}
            <Badge variant={statusVariant} className="capitalize">
              {issue.status}
            </Badge>
          </div>

          <p className="text-sm font-medium text-[#F5F7FF] leading-relaxed">
            {issue.description}
          </p>
        </div>

        {issue.status === 'pending' && (onApprove || onReject) && (
          <div className="flex items-center gap-2 flex-shrink-0">
            {onApprove && (
              <Button
                size="sm"
                variant="primary"
                onClick={() => onApprove(issue)}
                disabled={isProcessing}
                leftIcon={<Check className="h-3.5 w-3.5" />}
              >
                Approve
              </Button>
            )}
            {onReject && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => onReject(issue)}
                disabled={isProcessing}
                leftIcon={<X className="h-3.5 w-3.5" />}
              >
                Reject
              </Button>
            )}
          </div>
        )}
      </div>

      {/* Expandable Why It Matters & Recommended Fix Accordion */}
      {hasDetails && (
        <div className="mt-3 pt-2.5 border-t border-white/10">
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            className="flex items-center gap-1.5 text-xs font-medium text-[#00F5FF] hover:text-[#67E8F9] transition-colors"
          >
            {expanded ? (
              <>
                <ChevronUp className="h-3.5 w-3.5" /> Hide guidance &amp; recommended fix
              </>
            ) : (
              <>
                <ChevronDown className="h-3.5 w-3.5" /> Why it matters &amp; recommended fix
              </>
            )}
          </button>

          {expanded && (
            <div className="mt-2.5 grid grid-cols-1 md:grid-cols-2 gap-3 animate-fade-in">
              {issue.why_it_matters && (
                <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-[#F5F7FF]">
                    <BookOpen className="h-3.5 w-3.5 text-[#00F5FF]" />
                    Why it matters
                  </div>
                  <p className="text-xs text-[#A5AEC4] leading-relaxed">
                    {issue.why_it_matters}
                  </p>
                </div>
              )}

              {issue.recommended_fix && (
                <div className="p-3 rounded-lg bg-[#101526]/90 border border-[#00F5FF]/25 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-[#00F5FF]">
                    <Wrench className="h-3.5 w-3.5" />
                    Recommended fix
                  </div>
                  <p className="text-xs text-[#A5AEC4] leading-relaxed">
                    {issue.recommended_fix}
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
