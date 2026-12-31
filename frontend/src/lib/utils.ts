import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(dateStr: string): string {
  const date = new Date(dateStr);
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  }).format(date);
}

export function formatDateTime(dateStr: string): string {
  const date = new Date(dateStr);
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function getSeverityColor(severity: 'high' | 'medium' | 'low'): string {
  switch (severity) {
    case 'high':
      return 'text-[#EF4444]';
    case 'medium':
      return 'text-[#F59E0B]';
    case 'low':
      return 'text-[#00F5FF]';
    default:
      return 'text-[#A5AEC4]';
  }
}

export function getSeverityBadgeClass(severity: 'high' | 'medium' | 'low'): string {
  switch (severity) {
    case 'high':
      return 'bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/35';
    case 'medium':
      return 'bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/35';
    case 'low':
      return 'bg-[#00F5FF]/15 text-[#00F5FF] border border-[#00F5FF]/35';
    default:
      return 'bg-[#141B2D] text-[#A5AEC4] border border-white/10';
  }
}

export function getStatusBadgeClass(status: string): string {
  switch (status.toLowerCase()) {
    case 'approved':
    case 'published':
    case 'completed':
    case 'passed':
    case 'resolved':
    case 'success':
      return 'bg-[#39FF88]/15 text-[#39FF88] border border-[#39FF88]/35';
    case 'pending':
    case 'warning':
    case 'generating':
    case 'in_progress':
    case 'open':
      return 'bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/35';
    case 'rejected':
    case 'failed':
    case 'error':
    case 'failure':
      return 'bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/35';
    case 'active':
    case 'info':
      return 'bg-[#00F5FF]/15 text-[#00F5FF] border border-[#00F5FF]/35';
    default:
      return 'bg-[#141B2D] text-[#A5AEC4] border border-white/10';
  }
}

export function getScoreColor(score: number): string {
  if (score >= 70) return '#39FF88'; // neon green pass
  if (score >= 40) return '#F59E0B'; // amber warning
  return '#EF4444'; // red error
}

export function getScoreLabel(score: number): string {
  if (score >= 70) return 'Good';
  if (score >= 40) return 'Needs Work';
  return 'Poor';
}

export const GEO_RULE_IDS = [
  'ANSWER_FIRST',
  'ENTITY_CLARITY',
  'CONSISTENCY',
  'FAQ_COVERAGE',
  'SOURCE_CUES',
  'STRUCTURE',
] as const;

export const GEO_AI_ASSISTED_RULES = ['ANSWER_FIRST', 'SOURCE_CUES'] as const;

export function isGeoRuleId(ruleId: string): boolean {
  return (GEO_RULE_IDS as readonly string[]).includes(ruleId.toUpperCase());
}

export function isGeoAiSuggestedRule(ruleId: string): boolean {
  return (GEO_AI_ASSISTED_RULES as readonly string[]).includes(ruleId.toUpperCase());
}

export function truncate(str: string, length: number): string {
  if (str.length <= length) return str;
  return str.slice(0, length) + '...';
}
