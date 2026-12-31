'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Loader2,
  MinusCircle,
  PauseCircle,
  RefreshCw,
  RotateCcw,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { agenticApi, generate as generateApi } from '@/lib/api';
import { getToken } from '@/lib/auth';
import { formatDateTime } from '@/lib/utils';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Progress } from '@/components/ui/Progress';
import type {
  AgentExecutionItem,
  AgentLifecycleStatus,
  AgentSummaryItem,
} from '@/types';

const AGENT_DISPLAY_ORDER: Array<{ key: string; label: string }> = [
  { key: 'planner', label: 'Planning Agent' },
  { key: 'builder', label: 'Website Builder Agent' },
  { key: 'editor', label: 'Website Editor Agent' },
  { key: 'seo_geo', label: 'SEO / GEO Agent' },
  { key: 'tester', label: 'Quality Testing Agent' },
];

export function deriveOverallExecutionStatus(
  execution: AgentExecutionItem | undefined,
  agents: AgentSummaryItem[]
): string {
  if (!execution) return 'idle';
  const raw = (execution.status || '').toLowerCase();
  if (raw === 'cancelled' || raw === 'idle') return raw;

  const wf = (execution.workflow_type || 'generate').toLowerCase();
  const participating = new Set(
    wf === 'edit' ? ['editor', 'tester'] : ['planner', 'builder', 'seo_geo', 'tester']
  );
  const partAgents = agents.filter((a) => participating.has(a.agent_name));

  if (raw === 'running' || raw === 'pending' || partAgents.some((a) => a.status === 'running')) {
    return 'running';
  }
  if (agents.some((a) => a.status === 'failed') || raw === 'failed') {
    return 'failed';
  }
  if (
    partAgents.length > 0 &&
    partAgents.every((a) => a.status === 'completed' || a.status === 'skipped') &&
    partAgents.some((a) => a.status === 'completed')
  ) {
    return 'completed';
  }
  return raw || 'completed';
}

export function deriveClientAgentStatuses(
  execution: AgentExecutionItem | undefined
): { agents: AgentSummaryItem[]; progressPct: number; overallStatus: string } {
  if (!execution) {
    const idleAgents = AGENT_DISPLAY_ORDER.map((a) => ({
      agent_name: a.key,
      label: a.label,
      status: 'idle' as AgentLifecycleStatus,
      step_order: null,
      duration_ms: 0,
      retry_count: 0,
      output_summary: null,
      error_message: null,
      error_details: [],
      timestamp: null,
    }));
    return {
      agents: idleAgents,
      progressPct: 0,
      overallStatus: 'idle',
    };
  }

  if (Array.isArray(execution.agents_summary) && execution.agents_summary.length === 5) {
    const overallStatus = deriveOverallExecutionStatus(execution, execution.agents_summary);
    return {
      agents: execution.agents_summary,
      progressPct: typeof execution.progress_pct === 'number' ? execution.progress_pct : 0,
      overallStatus,
    };
  }

  const orderedSteps = [...(execution.steps || [])].sort(
    (a, b) => a.step_order - b.step_order
  );
  const latestByAgent = new Map<string, (typeof orderedSteps)[number]>();
  const attemptsByAgent = new Map<string, number>();
  for (const s of orderedSteps) {
    latestByAgent.set(s.agent_name, s);
    attemptsByAgent.set(s.agent_name, (attemptsByAgent.get(s.agent_name) || 0) + 1);
  }

  const wf = (execution.workflow_type || 'generate').toLowerCase();
  const participating = new Set(
    wf === 'edit' ? ['editor', 'tester'] : ['planner', 'builder', 'seo_geo', 'tester']
  );

  let doneUnits = 0;
  const agents: AgentSummaryItem[] = AGENT_DISPLAY_ORDER.map(({ key, label }) => {
    const step = latestByAgent.get(key);
    if (!participating.has(key) && !step) {
      return {
        agent_name: key,
        label,
        status: wf === 'edit' ? 'idle' : 'skipped',
        step_order: null,
        duration_ms: 0,
        retry_count: 0,
        output_summary:
          wf === 'edit'
            ? 'Not part of AI Edit workflow.'
            : 'Stands by during initial generation (used in AI Chat Editor).',
        error_message: null,
        error_details: [],
        timestamp: null,
      };
    }

    let statusVal: AgentLifecycleStatus;
    let errMsg: string | null = null;
    let note: string | null = null;

    if (step) {
      statusVal = (step.status as AgentLifecycleStatus) || 'completed';
      if (statusVal === 'failed') {
        errMsg =
          step.error_message ||
          execution.error_message ||
          step.output_summary ||
          `${label} exited with failed status during step ${step.step_order}.`;
      }
      note = step.output_summary || null;
    } else if (execution.status === 'running' || execution.status === 'pending') {
      statusVal = execution.current_agent === key ? 'running' : 'waiting';
      note = statusVal === 'running' ? 'Executing...' : 'Waiting for upstream dependency.';
    } else if (execution.status === 'failed') {
      if (execution.current_agent === key) {
        statusVal = 'failed';
        errMsg =
          execution.error_message ||
          `${label} aborted prior to recording a step output.`;
        note = 'Failed before step completion.';
      } else {
        statusVal = 'skipped';
        note = 'Not run due to upstream failure.';
      }
    } else {
      statusVal = 'skipped';
      note = 'Bypassed in this execution.';
    }

    if (participating.has(key)) {
      if (statusVal === 'completed' || statusVal === 'skipped' || statusVal === 'failed') {
        doneUnits += 1;
      } else if (statusVal === 'running') {
        doneUnits += 0.5;
      }
    }

    return {
      agent_name: key,
      label,
      status: statusVal,
      step_order: step?.step_order ?? null,
      duration_ms: step?.duration_ms ?? 0,
      retry_count: step
        ? Math.max(step.retry_count || 0, Math.max(0, (attemptsByAgent.get(key) || 1) - 1))
        : 0,
      output_summary: note,
      error_message: errMsg,
      error_details: [],
      timestamp: step?.created_at ?? null,
    };
  });

  const progressPct = Math.min(100, Math.round((doneUnits / Math.max(1, participating.size)) * 100));
  const overallStatus = deriveOverallExecutionStatus(execution, agents);

  return { agents, progressPct, overallStatus };
}

function formatDuration(ms: number): string {
  if (!ms || ms <= 0) return '—';
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

interface AgentActivityCardProps {
  initialExecutions: AgentExecutionItem[];
}

export function AgentActivityCard({ initialExecutions }: AgentActivityCardProps) {
  const [executions, setExecutions] = useState<AgentExecutionItem[]>(initialExecutions);
  const [workflowFilter, setWorkflowFilter] = useState<'all' | 'generate' | 'edit'>('all');
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null);
  const [streamConnected, setStreamConnected] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isRetrying, setIsRetrying] = useState(false);
  const lastExecutionIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (initialExecutions.length > 0 && executions.length === 0) {
      setExecutions(initialExecutions);
    }
  }, [initialExecutions, executions.length]);

  const fetchLatest = useCallback(async () => {
    try {
      const res = await agenticApi.listAgentExecutions(10);
      if (Array.isArray(res.data)) {
        setExecutions(res.data);
      }
    } catch {
      // Keep last known executions on transient network failure
    }
  }, []);

  // Real-time SSE stream with Authorization header + polling fallback
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    async function connectStream() {
      const token = getToken();
      if (!token) return;
      const baseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      try {
        const resp = await fetch(`${baseUrl}/agent-executions/stream?limit=10`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        if (!resp.ok || !resp.body) {
          if (active) setStreamConnected(false);
          return;
        }
        if (active) setStreamConnected(true);
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let currentEvent = 'message';

        while (active) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split(/\r?\n/);
          buffer = lines.pop() || '';
          for (const line of lines) {
            if (line.startsWith('event:')) {
              currentEvent = line.slice(6).trim();
            } else if (line.startsWith('data:') && currentEvent === 'executions') {
              try {
                const parsed = JSON.parse(line.slice(5).trim());
                if (Array.isArray(parsed) && active) {
                  setExecutions(parsed);
                }
              } catch {
                // Ignore malformed partial chunk
              }
            } else if (line === '') {
              currentEvent = 'message';
            }
          }
        }
      } catch {
        // Closed or aborted
      } finally {
        if (active) {
          setStreamConnected(false);
          reconnectTimer = setTimeout(connectStream, 3000);
        }
      }
    }

    connectStream();
    return () => {
      active = false;
      controller.abort();
      if (reconnectTimer) clearTimeout(reconnectTimer);
    };
  }, []);

  const hasRunningExecution = useMemo(
    () => executions.some((e) => e.status === 'running' || e.status === 'pending'),
    [executions]
  );

  // Fallback polling while a run is active or SSE isn't connected
  useEffect(() => {
    if (streamConnected && !hasRunningExecution) return;
    const intervalMs = hasRunningExecution ? 3000 : 15000;
    const id = setInterval(fetchLatest, intervalMs);
    return () => clearInterval(id);
  }, [streamConnected, hasRunningExecution, fetchLatest]);

  const activeExecution = useMemo(() => {
    if (workflowFilter === 'all') return executions[0];
    return executions.find((e) => e.workflow_type === workflowFilter);
  }, [executions, workflowFilter]);

  // Reset selected detail drawer cleanly when a new execution starts
  useEffect(() => {
    const newId = activeExecution?.id || null;
    if (lastExecutionIdRef.current !== null && lastExecutionIdRef.current !== newId) {
      setSelectedAgent(null);
    }
    lastExecutionIdRef.current = newId;
  }, [activeExecution?.id]);

  const { agents, progressPct, overallStatus } = useMemo(
    () => deriveClientAgentStatuses(activeExecution),
    [activeExecution]
  );

  const failedAgents = useMemo(
    () => agents.filter((a) => a.status === 'failed'),
    [agents]
  );

  const inspectedAgent = useMemo(
    () => agents.find((a) => a.agent_name === selectedAgent) || null,
    [agents, selectedAgent]
  );

  const inspectedHistory = useMemo(() => {
    if (!inspectedAgent || !activeExecution?.steps) return [];
    return [...activeExecution.steps]
      .filter((s) => s.agent_name === inspectedAgent.agent_name)
      .sort((a, b) => a.step_order - b.step_order);
  }, [activeExecution?.steps, inspectedAgent]);

  const handleManualRefresh = async () => {
    setIsRefreshing(true);
    await fetchLatest();
    setIsRefreshing(false);
  };

  const handleRetryExecution = async () => {
    if (!activeExecution) return;
    const retryMode =
      activeExecution.retry_mode ||
      (failedAgents.some((a) => a.agent_name === 'tester') ? 'retry_tester' : 'resume_generation');

    if (retryMode === 'retry_tester') {
      setIsRetrying(true);
      setExecutions((prev) =>
        prev.map((item) => {
          if (item.id !== activeExecution.id) return item;
          const updatedSummary = Array.isArray(item.agents_summary)
            ? item.agents_summary.map((ag) =>
                ag.agent_name === 'tester'
                  ? {
                      ...ag,
                      status: 'running' as AgentLifecycleStatus,
                      output_summary: 'Retrying Quality Testing Agent validation...',
                      error_message: null,
                    }
                  : ag
              )
            : item.agents_summary;
          return {
            ...item,
            status: 'running',
            current_agent: 'tester',
            error_message: null,
            agents_summary: updatedSummary,
          };
        })
      );
      try {
        const res = await agenticApi.retryExecution(activeExecution.id);
        const updated = res.data;
        setExecutions((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
        if (updated.status === 'completed') {
          toast.success('Quality Testing Agent passed on retry.');
        } else {
          toast.error(
            updated.error_message || 'Quality Testing Agent retry still detected issues.'
          );
        }
        await fetchLatest();
      } catch (err: unknown) {
        const msg =
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          'Quality Test retry failed.';
        toast.error(msg);
        await fetchLatest();
      } finally {
        setIsRetrying(false);
      }
      return;
    }

    if (!activeExecution.project_id) return;
    setIsRetrying(true);
    try {
      await generateApi.resumeGeneration(activeExecution.project_id);
      toast.success('Retrying website generation from saved checkpoint...');
      await fetchLatest();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Retry could not be started.';
      toast.error(msg);
    } finally {
      setIsRetrying(false);
    }
  };

  const renderStatusIcon = (st: AgentLifecycleStatus) => {
    if (st === 'running') {
      return <Loader2 className="h-3.5 w-3.5 text-[#00F5FF] animate-spin flex-shrink-0" aria-hidden="true" />;
    }
    if (st === 'completed') {
      return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 flex-shrink-0" aria-hidden="true" />;
    }
    if (st === 'failed') {
      return <AlertTriangle className="h-3.5 w-3.5 text-red-400 flex-shrink-0" aria-hidden="true" />;
    }
    if (st === 'waiting') {
      return <Clock className="h-3.5 w-3.5 text-[#A5AEC4] flex-shrink-0" aria-hidden="true" />;
    }
    if (st === 'skipped') {
      return <MinusCircle className="h-3.5 w-3.5 text-slate-400 flex-shrink-0" aria-hidden="true" />;
    }
    return <PauseCircle className="h-3.5 w-3.5 text-slate-500 flex-shrink-0" aria-hidden="true" />;
  };

  const getBadgeVariant = (st: AgentLifecycleStatus) => {
    if (st === 'completed') return 'success' as const;
    if (st === 'running') return 'info' as const;
    if (st === 'failed') return 'danger' as const;
    if (st === 'skipped') return 'warning' as const;
    return 'default' as const;
  };

  return (
    <Card
      title="AI Agent Activity"
      description="Live status of WebsiteForge's 5 specialized autonomous agents."
      headerAction={
        <div className="flex items-center gap-2">
          <span
            className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#A5AEC4]"
            title={streamConnected ? 'Real-time SSE connected' : 'Polling synchronization active'}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                hasRunningExecution
                  ? 'bg-[#00F5FF] animate-ping'
                  : streamConnected
                  ? 'bg-emerald-400'
                  : 'bg-slate-500'
              }`}
            />
            {hasRunningExecution ? 'Live' : streamConnected ? 'Synced' : 'Ready'}
          </span>
          <button
            type="button"
            onClick={handleManualRefresh}
            aria-label="Refresh agent activity"
            className="p-1.5 rounded-lg text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5 transition-colors"
          >
            <RefreshCw className={`h-4 w-4 ${isRefreshing ? 'animate-spin' : ''}`} />
          </button>
          <Bot className="h-5 w-5 text-[#00F5FF]" aria-hidden="true" />
        </div>
      }
      className="lg:col-span-7"
    >
      {/* Workflow Selector & Active Execution Context */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="inline-flex items-center rounded-lg bg-[#080B14] border border-white/10 p-0.5 text-[11px]">
          {(['all', 'generate', 'edit'] as const).map((wf) => (
            <button
              key={wf}
              type="button"
              onClick={() => setWorkflowFilter(wf)}
              className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                workflowFilter === wf
                  ? 'bg-[#2979FF]/25 text-[#00F5FF]'
                  : 'text-[#A5AEC4] hover:text-[#F5F7FF]'
              }`}
            >
              {wf === 'all' ? 'Latest' : wf === 'generate' ? 'Generation' : 'AI Edit'}
            </button>
          ))}
        </div>

        {activeExecution ? (
          <div className="flex items-center gap-2 text-[11px] text-[#A5AEC4]">
            <span className="px-2 py-0.5 rounded bg-white/5 border border-white/10 font-mono text-[#F5F7FF]">
              {activeExecution.workflow_type.toUpperCase()}
            </span>
            {activeExecution.project_name && (
              <span className="truncate max-w-[160px] text-[#F5F7FF] font-medium">
                {activeExecution.project_name}
              </span>
            )}
            <span className="font-mono opacity-75">#{activeExecution.id.slice(0, 8)}</span>
          </div>
        ) : (
          <span className="text-[11px] text-[#A5AEC4]">No executions yet — agents idle</span>
        )}
      </div>

      {/* Execution Progress Bar */}
      {activeExecution && (
        <div className="mb-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#A5AEC4] mb-1">
            <span className="inline-flex items-center gap-1.5">
              Execution status:{' '}
              <strong
                className={`capitalize ${
                  overallStatus === 'failed'
                    ? 'text-red-300'
                    : overallStatus === 'completed'
                    ? 'text-emerald-300'
                    : overallStatus === 'running'
                    ? 'text-[#00F5FF]'
                    : 'text-[#F5F7FF]'
                }`}
              >
                {overallStatus}
              </strong>
              {typeof activeExecution.duration_ms === 'number' &&
                activeExecution.duration_ms > 0 && (
                  <span className="font-mono text-[10px] opacity-80">
                    · {formatDuration(activeExecution.duration_ms)}
                  </span>
                )}
              {(activeExecution.completed_at || activeExecution.started_at) && (
                <span className="text-[10px] opacity-75">
                  · {formatDateTime(activeExecution.completed_at || activeExecution.started_at)}
                </span>
              )}
            </span>
            <span className="font-mono text-[#F5F7FF]">{progressPct}%</span>
          </div>
          <Progress
            value={progressPct}
            size="sm"
            color={overallStatus === 'failed' ? 'danger' : 'auto'}
          />
        </div>
      )}

      {/* 5 Agent Status Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {agents.map((ag) => {
          const isSelected = selectedAgent === ag.agent_name;
          const borderHighlight =
            ag.status === 'running'
              ? 'border-[#00F5FF]/50 shadow-[0_0_16px_-6px_rgba(0,245,255,0.45)]'
              : ag.status === 'failed'
              ? 'border-red-500/40 bg-red-500/[0.04]'
              : ag.status === 'completed'
              ? 'border-emerald-500/25'
              : 'border-white/10';

          return (
            <button
              key={ag.agent_name}
              type="button"
              onClick={() =>
                setSelectedAgent((prev) => (prev === ag.agent_name ? null : ag.agent_name))
              }
              aria-expanded={isSelected}
              className={`w-full text-left flex items-center justify-between gap-2 p-3 rounded-xl bg-[#080B14]/70 border transition-all hover:border-white/25 ${borderHighlight}`}
            >
              <div className="flex items-center gap-2 min-w-0">
                {renderStatusIcon(ag.status)}
                <div className="min-w-0">
                  <div className="text-xs font-medium text-[#F5F7FF] truncate">{ag.label}</div>
                  <div className="text-[10px] text-[#A5AEC4] flex items-center gap-2">
                    {ag.duration_ms > 0 && <span>{formatDuration(ag.duration_ms)}</span>}
                    {ag.retry_count > 0 && (
                      <span className="text-amber-300">
                        {ag.retry_count} {ag.retry_count === 1 ? 'retry' : 'retries'}
                      </span>
                    )}
                    {ag.duration_ms === 0 && ag.retry_count === 0 && (
                      <span>{ag.step_order ? `Step ${ag.step_order}` : 'Click for details'}</span>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-1.5 flex-shrink-0">
                <Badge
                  variant={getBadgeVariant(ag.status)}
                  dot={ag.status === 'running'}
                  className={`capitalize ${ag.status === 'running' ? 'animate-pulse' : ''}`}
                >
                  {ag.status}
                </Badge>
                {isSelected ? (
                  <ChevronUp className="h-3.5 w-3.5 text-[#A5AEC4]" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-[#A5AEC4]" aria-hidden="true" />
                )}
              </div>
            </button>
          );
        })}
      </div>

      {/* Expandable Individual Agent Execution Details */}
      {inspectedAgent && (
        <div
          className="mt-3 p-3 rounded-xl bg-[#080B14] border border-white/15 text-xs space-y-1.5"
          role="region"
          aria-label={`${inspectedAgent.label} execution details`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-[#F5F7FF]">{inspectedAgent.label} Details</span>
            <span className="text-[11px] text-[#A5AEC4] font-mono">
              {inspectedAgent.step_order ? `Step #${inspectedAgent.step_order}` : 'No step recorded'}
              {inspectedAgent.duration_ms > 0 ? ` · ${formatDuration(inspectedAgent.duration_ms)}` : ''}
            </span>
          </div>
          {inspectedAgent.output_summary && (
            <p className="text-[11px] text-[#A5AEC4]">{inspectedAgent.output_summary}</p>
          )}
          {inspectedAgent.error_message && (
            <p className="text-[11px] text-red-300 font-mono break-words">
              Error: {inspectedAgent.error_message}
            </p>
          )}
          {inspectedAgent.timestamp && (
            <p className="text-[10px] text-[#A5AEC4]">
              Recorded: {formatDateTime(inspectedAgent.timestamp)}
            </p>
          )}
          {inspectedHistory.length > 1 && (
            <div className="pt-2 mt-2 border-t border-white/10 space-y-1">
              <div className="text-[10px] font-semibold text-[#A5AEC4] uppercase tracking-wider">
                Attempt History ({inspectedHistory.length})
              </div>
              {inspectedHistory.map((st) => (
                <div
                  key={`${st.agent_name}-${st.step_order}`}
                  className="flex items-center justify-between gap-2 text-[10px] text-[#A5AEC4] font-mono"
                >
                  <span>
                    Step #{st.step_order} · {st.status}
                    {st.retry_count > 0 ? ` (retry #${st.retry_count})` : ''}
                  </span>
                  <span>
                    {formatDuration(st.duration_ms)}
                    {st.created_at ? ` · ${formatDateTime(st.created_at)}` : ''}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Failure Diagnostics Panel */}
      {(failedAgents.length > 0 || overallStatus === 'failed') && activeExecution && (
        <div
          className="mt-4 p-3.5 rounded-xl bg-red-500/10 border border-red-500/35 space-y-2"
          role="alert"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-red-300">
              <AlertTriangle className="h-4 w-4 text-red-400" aria-hidden="true" />
              <span>Failure Diagnostics</span>
            </div>
            {(activeExecution.retry_available ||
              failedAgents.some((a) => a.agent_name === 'tester')) &&
              activeExecution.project_id && (
                <Button
                  size="sm"
                  variant="secondary"
                  isLoading={isRetrying}
                  onClick={handleRetryExecution}
                  leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                >
                  {activeExecution.retry_mode === 'retry_tester' ||
                  failedAgents.some((a) => a.agent_name === 'tester')
                    ? 'Retry Quality Test'
                    : 'Retry from Checkpoint'}
                </Button>
              )}
          </div>

          {failedAgents.length > 0 ? (
            <div className="space-y-1.5">
              {failedAgents.map((fa) => (
                <div
                  key={fa.agent_name}
                  className="text-[11px] text-red-200/90 bg-black/25 rounded-lg p-2 space-y-1"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-red-200">{fa.label}</span>
                    <span className="font-mono text-[10px] text-red-300/80">
                      {fa.step_order ? `Step ${fa.step_order}` : 'Aborted'} ·{' '}
                      {formatDuration(fa.duration_ms)}
                      {(fa.timestamp || activeExecution.completed_at || activeExecution.started_at) &&
                        ` · ${formatDateTime(
                          fa.timestamp || activeExecution.completed_at || activeExecution.started_at
                        )}`}
                    </span>
                  </div>
                  <p className="font-mono text-[11px] break-words">
                    {fa.error_message ||
                      activeExecution.error_message ||
                      fa.output_summary ||
                      `Step ${fa.step_order ?? '?'} terminated in failed state.`}
                  </p>
                  {Array.isArray(fa.error_details) && fa.error_details.length > 0 && (
                    <ul className="list-disc pl-4 space-y-0.5 text-[10px] text-red-200/80">
                      {fa.error_details.map((det, idx) => (
                        <li key={idx}>
                          <span className="font-semibold">
                            [{det.page_slug}/{det.viewport}/{det.category}/{det.severity}]
                          </span>{' '}
                          {det.description}
                          {det.recommended_fix ? ` — Fix: ${det.recommended_fix}` : ''}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="text-[11px] font-mono text-red-200 break-words space-y-0.5">
              <p>
                {activeExecution.error_message ||
                  `Execution ended in failed state${
                    activeExecution.current_agent ? ` at ${activeExecution.current_agent}` : ''
                  }.`}
              </p>
              <p className="text-[10px] text-red-300/80">
                Duration: {formatDuration(activeExecution.duration_ms || 0)} ·{' '}
                {formatDateTime(activeExecution.completed_at || activeExecution.started_at)}
              </p>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
