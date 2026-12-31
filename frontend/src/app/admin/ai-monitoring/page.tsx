'use client';

import { useEffect, useState, useCallback } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import {
  Cpu,
  CheckCircle2,
  XCircle,
  Clock,
  Sparkles,
  AlertTriangle,
  RefreshCw,
  Bot,
  Play,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '@/lib/api';
import type { AdminAgentsOverview } from '@/types';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import { formatDateTime } from '@/lib/utils';

interface RawAiMonitoring {
  total_requests: number;
  success_count: number;
  failed_count: number;
  error_rate_pct: number;
  avg_response_time_ms: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  by_operation: Array<{
    operation: string;
    total: number;
    success: number;
    failed: number;
    avg_response_time_ms: number;
  }>;
  recent_errors: Array<{
    id: string;
    operation: string;
    model: string;
    response_time_ms: number;
    error_message?: string | null;
    created_at: string;
  }>;
  limits: {
    ai_model: string;
    api_rate_limit_per_hour: number;
    ai_alert_threshold_pct: number;
    alert_triggered: boolean;
  };
}

interface AiProvidersOverview {
  config: {
    default_provider: string;
    fallback_provider: string;
    max_concurrent_generations: number;
    providers: {
      ollama: { enabled: boolean; model: string; timeout_seconds: number };
      gemini: { enabled: boolean; model: string; timeout_seconds: number };
    };
    task_routing: Record<string, string>;
  };
  ollama: {
    connected: boolean;
    base_url: string;
    configured_model: string;
    model_available: boolean;
    installed_models: Array<{ name: string; size?: number }>;
    error?: string | null;
    api_key_configured?: boolean;
  };
  gemini: {
    configured: boolean;
    model: string;
    enabled: boolean;
  };
  queue: {
    active_jobs: number;
    queued_jobs: number;
    failed_jobs: number;
    total_tracked_jobs: number;
  };
  provider_stats: Array<{
    provider: string;
    total: number;
    success: number;
    failed: number;
    avg_response_time_ms: number;
  }>;
}

export default function AdminAiMonitoringPage() {
  const [data, setData] = useState<RawAiMonitoring | null>(null);
  const [agentsData, setAgentsData] = useState<AdminAgentsOverview | null>(null);
  const [providersData, setProvidersData] = useState<AiProvidersOverview | null>(null);
  const [ollamaModelInput, setOllamaModelInput] = useState('');
  const [defaultProviderInput, setDefaultProviderInput] = useState('ollama');
  const [fallbackProviderInput, setFallbackProviderInput] = useState('gemini');
  const [concurrencyInput, setConcurrencyInput] = useState(2);
  const [savingProvider, setSavingProvider] = useState(false);
  const [testingProvider, setTestingProvider] = useState(false);
  const [isRunningEval, setIsRunningEval] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    try {
      const [aiRes, agRes, provRes] = await Promise.allSettled([
        adminApi.getAiMonitoring(),
        adminApi.getAgents(),
        adminApi.getAiProviders(),
      ]);
      if (aiRes.status === 'fulfilled') {
        setData(aiRes.value.data as unknown as RawAiMonitoring);
      }
      if (agRes.status === 'fulfilled') {
        setAgentsData(agRes.value.data);
      }
      if (provRes.status === 'fulfilled') {
        const p = provRes.value.data as unknown as AiProvidersOverview;
        setProvidersData(p);
        setOllamaModelInput(p.config.providers.ollama.model);
        setDefaultProviderInput(p.config.default_provider);
        setFallbackProviderInput(p.config.fallback_provider);
        setConcurrencyInput(p.config.max_concurrent_generations);
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  const handleSaveProviderConfig = async () => {
    setSavingProvider(true);
    try {
      await adminApi.updateAiProviders({
        default_provider: defaultProviderInput,
        fallback_provider: fallbackProviderInput,
        ollama_model: ollamaModelInput.trim(),
        max_concurrent_generations: Number(concurrencyInput),
      });
      toast.success('AI provider configuration updated.');
      await loadData();
    } catch {
      toast.error('Failed to update AI provider configuration.');
    } finally {
      setSavingProvider(false);
    }
  };

  const handleTestProviders = async () => {
    setTestingProvider(true);
    try {
      const res = await adminApi.testAiProviders();
      const ollamaRes = (res.data as { ollama?: { connected?: boolean; model_available?: boolean; error?: string } })?.ollama;
      if (ollamaRes?.connected && ollamaRes?.model_available) {
        toast.success('Ollama connected and configured model is ready!');
      } else if (ollamaRes?.connected) {
        toast.error(ollamaRes.error || 'Ollama connected, but configured model is missing.');
      } else {
        toast.error(ollamaRes?.error || 'Ollama is currently unreachable.');
      }
      await loadData();
    } catch {
      toast.error('Provider connectivity test failed.');
    } finally {
      setTestingProvider(false);
    }
  };

  const handleUpdateTaskRouting = async (taskName: string, providerName: string) => {
    try {
      await adminApi.updateAiProviders({ task_routing: { [taskName]: providerName } });
      toast.success(`Routing for ${taskName} set to ${providerName}.`);
      await loadData();
    } catch {
      toast.error('Failed to update task routing.');
    }
  };

  const handleToggleAgent = async (agentKey: string, enabled: boolean) => {
    try {
      const res = await adminApi.updateAgentConfigs({ [agentKey]: enabled });
      setAgentsData((prev) =>
        prev ? { ...prev, agent_configs: res.data.agent_configs } : prev
      );
      toast.success(`${agentKey} agent ${enabled ? 'enabled' : 'disabled'}.`);
    } catch {
      toast.error('Failed to update agent configuration.');
    }
  };

  const handleRunEvaluation = async () => {
    setIsRunningEval(true);
    try {
      const res = await adminApi.runEvaluations();
      toast.success(`Evaluated ${res.data.cases_evaluated} categories!`);
      await loadData();
    } catch {
      toast.error('Failed to run evaluation suite.');
    } finally {
      setIsRunningEval(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (isLoading) return <AnalysisSkeleton />;

  if (!data) {
    return (
      <Card padding="lg" className="text-center space-y-3">
        <p className="text-sm text-[#EF4444]">Failed to load AI telemetry.</p>
        <Button onClick={loadData}>Retry</Button>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            AI &amp; API Monitoring
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Gemini API telemetry, latency, token consumption, and scrubbed error diagnostics.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={loadData}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh Telemetry
        </Button>
      </div>

      {/* Alert Indicator */}
      {data.limits.alert_triggered ? (
        <div className="p-4 rounded-xl bg-[#EF4444]/15 border border-[#EF4444]/40 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-[#EF4444] flex-shrink-0 mt-0.5" />
          <div className="text-sm">
            <p className="font-heading font-semibold text-[#F5F7FF]">
              AI Error Threshold Exceeded ({data.error_rate_pct}% &ge; {data.limits.ai_alert_threshold_pct}%)
            </p>
            <p className="text-xs text-[#A5AEC4] mt-0.5">
              Inspect recent error logs below or check active model limits in System Settings.
            </p>
          </div>
        </div>
      ) : (
        <div className="p-4 rounded-xl bg-[#39FF88]/10 border border-[#39FF88]/30 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-sm text-[#F5F7FF]">
            <CheckCircle2 className="h-5 w-5 text-[#39FF88]" />
            <span>
              AI Pipeline Healthy · Model{' '}
              <span className="font-mono text-[#00F5FF]">{data.limits.ai_model}</span>
            </span>
          </div>
          <div className="flex items-center gap-2 text-xs font-mono text-[#A5AEC4]">
            <span>Rate Limit: {data.limits.api_rate_limit_per_hour}/hr</span>
            <span>·</span>
            <span>Alert Threshold: {data.limits.ai_alert_threshold_pct}%</span>
          </div>
        </div>
      )}

      {/* AI Provider & Model Management */}
      {providersData && (
        <Card
          title="AI Provider & Model Management"
          description="Configure Ollama & Gemini routing, installed models, and generation concurrency limits (admin only)."
          headerAction={
            <div className="flex items-center gap-2">
              <Button size="sm" variant="secondary" isLoading={testingProvider} onClick={handleTestProviders}>
                Test Connection
              </Button>
              <Button size="sm" variant="primary" isLoading={savingProvider} onClick={handleSaveProviderConfig}>
                Save Provider Config
              </Button>
            </div>
          }
        >
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-5">
            <div className="p-3.5 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-subtle)] space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[var(--text-secondary)]">Ollama Inference</span>
                <Badge variant={providersData.ollama.connected ? 'success' : 'danger'}>
                  {providersData.ollama.connected ? 'Connected' : 'Offline'}
                </Badge>
              </div>
              <p className="text-xs font-mono text-[var(--text-main)] truncate">{providersData.ollama.base_url}</p>
              <p className="text-xs text-[var(--text-secondary)]">
                Model: <span className="font-mono text-[var(--accent-primary)]">{providersData.ollama.configured_model}</span>{' '}
                {providersData.ollama.model_available ? '(Installed)' : '(Not Found)'}
              </p>
              {providersData.ollama.error && (
                <p className="text-[11px] text-[#EF4444]">{providersData.ollama.error}</p>
              )}
            </div>

            <div className="p-3.5 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-subtle)] space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[var(--text-secondary)]">Gemini Reasoning</span>
                <Badge variant={providersData.gemini.configured ? 'info' : 'warning'}>
                  {providersData.gemini.configured ? 'Configured' : 'Key Missing'}
                </Badge>
              </div>
              <p className="text-xs text-[var(--text-secondary)]">
                Model: <span className="font-mono text-[var(--text-main)]">{providersData.gemini.model}</span>
              </p>
              <p className="text-[11px] text-[var(--text-secondary)]">
                API keys are never exposed in the dashboard.
              </p>
            </div>

            <div className="p-3.5 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-subtle)] space-y-1.5">
              <span className="text-xs font-medium text-[var(--text-secondary)]">Queue &amp; Concurrency</span>
              <div className="flex items-center gap-3 text-xs font-mono text-[var(--text-main)]">
                <span>Active: {providersData.queue.active_jobs}</span>
                <span>Queued: {providersData.queue.queued_jobs}</span>
                <span>Failed: {providersData.queue.failed_jobs}</span>
              </div>
              <p className="text-[11px] text-[var(--text-secondary)]">
                Max concurrent generations: {providersData.config.max_concurrent_generations}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Default Provider</label>
              <select
                value={defaultProviderInput}
                onChange={(e) => setDefaultProviderInput(e.target.value)}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm text-[var(--text-main)]"
              >
                <option value="ollama">Ollama</option>
                <option value="gemini">Gemini</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Fallback Provider</label>
              <select
                value={fallbackProviderInput}
                onChange={(e) => setFallbackProviderInput(e.target.value)}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm text-[var(--text-main)]"
              >
                <option value="gemini">Gemini</option>
                <option value="ollama">Ollama</option>
                <option value="none">None</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Configured Ollama Model</label>
              <input
                list="installed-ollama-models"
                value={ollamaModelInput}
                onChange={(e) => setOllamaModelInput(e.target.value)}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
                placeholder="qwen2.5-coder:7b"
              />
              <datalist id="installed-ollama-models">
                {providersData.ollama.installed_models.map((m) => (
                  <option key={m.name} value={m.name} />
                ))}
              </datalist>
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Max Concurrent Jobs</label>
              <input
                type="number"
                min={1}
                max={20}
                value={concurrencyInput}
                onChange={(e) => setConcurrencyInput(Number(e.target.value))}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
            </div>
          </div>

          <div className="border-t border-[var(--border-subtle)] pt-4">
            <p className="text-xs font-semibold text-[var(--text-main)] mb-2">Task Routing Matrix</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {Object.entries(providersData.config.task_routing).map(([taskName, prov]) => (
                <div
                  key={taskName}
                  className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)]"
                >
                  <span className="text-xs font-mono text-[var(--text-secondary)] truncate">{taskName}</span>
                  <select
                    value={prov}
                    onChange={(e) => handleUpdateTaskRouting(taskName, e.target.value)}
                    className="rounded bg-[var(--bg-card)] border border-[var(--border-subtle)] px-2 py-1 text-xs text-[var(--text-main)]"
                  >
                    <option value="ollama">ollama</option>
                    <option value="gemini">gemini</option>
                  </select>
                </div>
              ))}
            </div>
          </div>
        </Card>
      )}

      {/* Telemetry KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card padding="md">
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#A5AEC4]">Total Gemini Requests</span>
            <Cpu className="h-4 w-4 text-[#00F5FF]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F5F7FF] mt-2">
            <AnimatedCounter value={data.total_requests} />
          </div>
          <p className="text-xs font-mono text-[#39FF88] mt-1">
            {data.success_count} succeeded
          </p>
        </Card>

        <Card padding="md">
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#A5AEC4]">Failed Requests</span>
            <XCircle className="h-4 w-4 text-[#EF4444]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F5F7FF] mt-2">
            <AnimatedCounter value={data.failed_count} />
          </div>
          <p className="text-xs font-mono text-[#A5AEC4] mt-1">
            {data.error_rate_pct}% error rate
          </p>
        </Card>

        <Card padding="md">
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#A5AEC4]">Avg Response Time</span>
            <Clock className="h-4 w-4 text-[#A855F7]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F5F7FF] mt-2">
            <AnimatedCounter value={Math.round(data.avg_response_time_ms)} suffix=" ms" />
          </div>
          <p className="text-xs font-mono text-[#A5AEC4] mt-1">End-to-end Gemini latency</p>
        </Card>

        <Card padding="md">
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#A5AEC4]">Total Tokens</span>
            <Sparkles className="h-4 w-4 text-[#2979FF]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F5F7FF] mt-2">
            <AnimatedCounter value={data.total_tokens} />
          </div>
          <p className="text-xs font-mono text-[#A5AEC4] mt-1">
            {data.total_prompt_tokens} in · {data.total_completion_tokens} out
          </p>
        </Card>
      </div>

      {/* Breakdown by Operation Chart */}
      <Card
        title="Requests Breakdown by Operation"
        description="Success vs. failure volume per AI pipeline stage."
      >
        {data.by_operation.length === 0 ? (
          <p className="py-10 text-center text-sm text-[#A5AEC4]">
            No AI telemetry operations logged yet.
          </p>
        ) : (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_operation} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="operation" tick={{ fontSize: 11, fill: '#A5AEC4' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#A5AEC4' }} />
                <Tooltip
                  cursor={{ fill: 'rgba(0, 245, 255, 0.06)' }}
                  contentStyle={{
                    backgroundColor: '#101526',
                    borderRadius: '10px',
                    border: '1px solid rgba(255,255,255,0.12)',
                    color: '#F5F7FF',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', color: '#A5AEC4' }} />
                <Bar dataKey="success" name="Succeeded" fill="#39FF88" radius={[4, 4, 0, 0]} />
                <Bar dataKey="failed" name="Failed" fill="#EF4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      {/* Recent API Errors */}
      <Card title="Recent API Error Logs" padding="none">
        {data.recent_errors.length === 0 ? (
          <div className="p-8 text-center text-sm text-[#A5AEC4]">
            No recent AI API errors recorded.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                  <th className="py-3 px-4">Operation</th>
                  <th className="py-3 px-4">Model</th>
                  <th className="py-3 px-4">Latency</th>
                  <th className="py-3 px-4">Error Message</th>
                  <th className="py-3 px-4">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/10 text-xs">
                {data.recent_errors.map((err) => (
                  <tr key={err.id} className="hover:bg-white/[0.03]">
                    <td className="py-3 px-4 font-mono text-[#00F5FF]">{err.operation}</td>
                    <td className="py-3 px-4 font-mono text-[#A5AEC4]">{err.model}</td>
                    <td className="py-3 px-4 font-mono text-[#F5F7FF]">
                      <Badge variant="danger" numeric>{err.response_time_ms} ms</Badge>
                    </td>
                    <td className="py-3 px-4 text-[#F5F7FF] max-w-md truncate">
                      {err.error_message || 'Unknown error'}
                    </td>
                    <td className="py-3 px-4 font-mono text-[#A5AEC4] whitespace-nowrap">
                      {formatDateTime(err.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Agentic AI Controls, Execution Logs & Evaluation */}
      {agentsData && (
        <div className="space-y-6">
          <Card
            title="Autonomous Agent Controls & Performance"
            description={`Executions: ${agentsData.total_executions} · Failed: ${agentsData.failed_executions} · Daily Limits: ${agentsData.daily_generation_limit} gen / ${agentsData.daily_edit_limit} edits`}
            headerAction={
              <Button
                size="sm"
                variant="primary"
                isLoading={isRunningEval}
                onClick={handleRunEvaluation}
                leftIcon={<Play className="h-3.5 w-3.5" />}
              >
                Run Evaluation Suite
              </Button>
            }
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              {(['planner', 'builder', 'editor', 'seo_geo', 'tester'] as const).map((key) => {
                const enabled = agentsData.agent_configs?.[key] ?? true;
                const stat = agentsData.per_agent_stats.find((s) => s.agent_name === key);
                return (
                  <div
                    key={key}
                    className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#F5F7FF] uppercase flex items-center gap-1.5">
                        <Bot className="h-3.5 w-3.5 text-[#00F5FF]" />
                        {key}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleToggleAgent(key, !enabled)}
                        className={`text-[11px] px-2 py-0.5 rounded-full font-semibold border transition-colors ${
                          enabled
                            ? 'bg-[#39FF88]/15 border-[#39FF88]/40 text-[#39FF88]'
                            : 'bg-[#EF4444]/15 border-[#EF4444]/40 text-[#EF4444]'
                        }`}
                      >
                        {enabled ? 'Enabled' : 'Disabled'}
                      </button>
                    </div>
                    <p className="text-[11px] font-mono text-[#A5AEC4]">
                      Runs: {stat?.total_runs ?? 0} · Avg: {stat?.avg_duration_ms ?? 0} ms
                    </p>
                  </div>
                );
              })}
            </div>
          </Card>

          {agentsData.evaluations.length > 0 && (
            <Card title="Agent Evaluation Metrics" padding="none">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-[#080B14]/70 border-b border-white/10 text-[#A5AEC4] uppercase tracking-wider">
                      <th className="py-3 px-4">Category</th>
                      <th className="py-3 px-4">Code Valid</th>
                      <th className="py-3 px-4">Responsive</th>
                      <th className="py-3 px-4">SEO</th>
                      <th className="py-3 px-4">GEO</th>
                      <th className="py-3 px-4">Playwright</th>
                      <th className="py-3 px-4">Edit Acc.</th>
                      <th className="py-3 px-4">Duration</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/10">
                    {agentsData.evaluations.slice(0, 8).map((ev) => (
                      <tr key={ev.id} className="hover:bg-white/[0.03]">
                        <td className="py-3 px-4 font-semibold text-[#F5F7FF] capitalize">{ev.category}</td>
                        <td className="py-3 px-4">{ev.code_valid ? 'Yes' : 'No'}</td>
                        <td className="py-3 px-4">{ev.responsive_ok ? 'Yes' : 'No'}</td>
                        <td className="py-3 px-4 font-mono text-[#00F5FF]">{ev.seo_score ?? 0}%</td>
                        <td className="py-3 px-4 font-mono text-[#A855F7]">{ev.geo_score ?? 0}%</td>
                        <td className="py-3 px-4">
                          <Badge variant={ev.test_passed ? 'success' : 'danger'}>
                            {ev.test_passed ? 'Pass' : 'Fail'}
                          </Badge>
                        </td>
                        <td className="py-3 px-4 font-mono">{ev.edit_accuracy_score ?? 0}%</td>
                        <td className="py-3 px-4 font-mono text-[#A5AEC4]">{ev.duration_ms} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
