'use client';

import { useCallback, useEffect, useState } from 'react';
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
  KeyRound,
  ShieldCheck,
  Wallet,
  Activity,
  Plus,
  Trash2,
  RefreshCw,
  Download,
  CheckCircle2,
  AlertTriangle,
  Power,
  Zap,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { aiInfraApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import { formatDateTime } from '@/lib/utils';

type TabId = 'analytics' | 'keys' | 'budget' | 'failovers';

export default function AdminAiInfrastructurePage() {
  const [tab, setTab] = useState<TabId>('analytics');
  const [period, setPeriod] = useState<'daily' | 'weekly' | 'monthly'>('weekly');
  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState<Record<string, unknown> | null>(null);
  const [keys, setKeys] = useState<Array<Record<string, unknown>>>([]);
  const [projects, setProjects] = useState<Array<Record<string, unknown>>>([]);
  const [budget, setBudget] = useState<Record<string, unknown> | null>(null);
  const [analytics, setAnalytics] = useState<Record<string, unknown> | null>(null);
  const [failovers, setFailovers] = useState<Array<Record<string, unknown>>>([]);

  // Add Key Form
  const [keyLabel, setKeyLabel] = useState('');
  const [keySecret, setKeySecret] = useState('');
  const [keyProjectId, setKeyProjectId] = useState('');
  const [keyPriority, setKeyPriority] = useState(10);
  const [keyModel, setKeyModel] = useState('gemini-1.5-flash');
  const [submittingKey, setSubmittingKey] = useState(false);

  // Budget Form
  const [budgetForm, setBudgetForm] = useState<Record<string, unknown>>({});
  const [savingBudget, setSavingBudget] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, ks, pr, bg, an, fo] = await Promise.allSettled([
        aiInfraApi.getOverview(),
        aiInfraApi.listKeys(),
        aiInfraApi.listProjects(),
        aiInfraApi.getBudget(),
        aiInfraApi.getAnalytics(period),
        aiInfraApi.listFailoverEvents(50),
      ]);
      if (ov.status === 'fulfilled') setOverview(ov.value.data);
      if (ks.status === 'fulfilled') setKeys(ks.value.data.items || []);
      if (pr.status === 'fulfilled') setProjects(pr.value.data.items || []);
      if (bg.status === 'fulfilled') {
        setBudget(bg.value.data);
        setBudgetForm((bg.value.data.config as Record<string, unknown>) || {});
      }
      if (an.status === 'fulfilled') setAnalytics(an.value.data);
      if (fo.status === 'fulfilled') setFailovers(fo.value.data.items || []);
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleAddKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!keyLabel.trim() || !keySecret.trim() || !keyProjectId.trim()) {
      toast.error('Label, API key, and GCP Project ID are required.');
      return;
    }
    setSubmittingKey(true);
    try {
      await aiInfraApi.addKey({
        label: keyLabel.trim(),
        api_key: keySecret.trim(),
        project_identifier: keyProjectId.trim(),
        priority: Number(keyPriority),
        preferred_model: keyModel.trim(),
      });
      setKeyLabel('');
      setKeySecret('');
      setKeyProjectId('');
      toast.success('Gemini API key encrypted and added.');
      await loadAll();
    } catch {
      toast.error('Failed to add Gemini key.');
    } finally {
      setSubmittingKey(false);
    }
  };

  const handleToggleKey = async (id: string, enabled: boolean) => {
    try {
      await aiInfraApi.updateKey(id, { is_enabled: enabled });
      toast.success(`Key ${enabled ? 'enabled' : 'disabled'}.`);
      await loadAll();
    } catch {
      toast.error('Failed to update key.');
    }
  };

  const handleTestKey = async (id: string) => {
    try {
      const res = await aiInfraApi.testKey(id);
      if (res.data.ok) toast.success(res.data.message);
      else toast.error(res.data.message);
      await loadAll();
    } catch {
      toast.error('Key test failed.');
    }
  };

  const handleDeleteKey = async (id: string) => {
    try {
      await aiInfraApi.deleteKey(id);
      toast.success('Gemini key deleted.');
      await loadAll();
    } catch {
      toast.error('Failed to delete key.');
    }
  };

  const handleResetCooldown = async (projectId: string) => {
    try {
      await aiInfraApi.resetProjectCooldown(projectId);
      toast.success('Project cooldown cleared.');
      await loadAll();
    } catch {
      toast.error('Failed to clear cooldown.');
    }
  };

  const handleSaveBudget = async () => {
    setSavingBudget(true);
    try {
      await aiInfraApi.updateBudget({
        daily_token_target: Number(budgetForm.daily_token_target ?? 250000),
        monthly_token_target: Number(budgetForm.monthly_token_target ?? 5000000),
        daily_monetary_budget_usd: Number(budgetForm.daily_monetary_budget_usd ?? 0),
        monthly_monetary_budget_usd: Number(budgetForm.monthly_monetary_budget_usd ?? 0),
        is_free_tier: Boolean(budgetForm.is_free_tier),
        warning_threshold_pct: Number(budgetForm.warning_threshold_pct ?? 75),
        critical_threshold_pct: Number(budgetForm.critical_threshold_pct ?? 90),
        hard_limit_enabled: Boolean(budgetForm.hard_limit_enabled),
        emergency_disable_gemini: Boolean(budgetForm.emergency_disable_gemini),
        max_gemini_calls_per_generation: Number(budgetForm.max_gemini_calls_per_generation ?? 3),
        max_gemini_calls_per_user_daily: Number(budgetForm.max_gemini_calls_per_user_daily ?? 25),
        load_balance_projects: Boolean(budgetForm.load_balance_projects),
      });
      toast.success('Budget controller configuration saved.');
      await loadAll();
    } catch {
      toast.error('Failed to update budget settings.');
    } finally {
      setSavingBudget(false);
    }
  };

  const handleExportCsv = async () => {
    try {
      const res = await aiInfraApi.exportAnalyticsCsv(period);
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = `websiteforge-ai-usage-${period}.csv`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      toast.error('Failed to export usage CSV.');
    }
  };

  if (loading && !overview) return <AnalysisSkeleton />;

  const dailySeries = (analytics?.daily_series as Array<Record<string, unknown>>) || [];
  const byAgent = (analytics?.by_agent as Array<Record<string, unknown>>) || [];
  const byModel = (analytics?.by_model as Array<Record<string, unknown>>) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[var(--text-main)]">
            AI Infrastructure Control
          </h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Gemini Multi-Key Manager, Project Quota Pools, Token Budget Controller &amp; Smart Ollama Routing.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="secondary" onClick={handleExportCsv} leftIcon={<Download className="h-4 w-4" />}>
            Export CSV
          </Button>
          <Button size="sm" variant="secondary" onClick={loadAll} leftIcon={<RefreshCw className="h-4 w-4" />}>
            Refresh
          </Button>
        </div>
      </div>

      {/* Overview KPI Cards */}
      {overview && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card padding="md">
            <div className="flex items-center justify-between">
              <span className="text-xs text-[var(--text-secondary)]">Gemini Keys / Projects</span>
              <KeyRound className="h-4 w-4 text-[var(--accent-primary)]" />
            </div>
            <div className="text-2xl font-bold font-mono text-[var(--text-main)] mt-2">
              {String(overview.total_gemini_keys ?? 0)} / {String(overview.unique_gemini_projects ?? 0)}
            </div>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              Healthy: {String(overview.healthy_projects ?? 0)} · Cooldown: {String(overview.projects_in_cooldown ?? 0)} · Attention: {String(overview.projects_requiring_attention ?? 0)}
            </p>
          </Card>

          <Card padding="md">
            <div className="flex items-center justify-between">
              <span className="text-xs text-[var(--text-secondary)]">Actual Daily / Monthly Tokens</span>
              <Activity className="h-4 w-4 text-[#0EA5E9]" />
            </div>
            <div className="text-2xl font-bold font-mono text-[var(--text-main)] mt-2">
              {Number(overview.daily_total_tokens ?? 0).toLocaleString()}
            </div>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              In: {Number(overview.daily_input_tokens ?? 0).toLocaleString()} · Out: {Number(overview.daily_output_tokens ?? 0).toLocaleString()} · Monthly: {Number(overview.monthly_total_tokens ?? 0).toLocaleString()}
            </p>
          </Card>

          <Card padding="md">
            <div className="flex items-center justify-between">
              <span className="text-xs text-[var(--text-secondary)]">Local Ollama Workload</span>
              <Zap className="h-4 w-4 text-[#22C55E]" />
            </div>
            <div className="text-2xl font-bold font-mono text-[var(--text-main)] mt-2">
              {String(overview.local_workload_pct ?? 0)}%
            </div>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              Ollama calls: {String(overview.ollama_requests ?? 0)} · Gemini calls (today): {String(overview.daily_requests ?? 0)}
            </p>
          </Card>

          <Card padding="md">
            <div className="flex items-center justify-between">
              <span className="text-xs text-[var(--text-secondary)]">Budget &amp; Estimated Cost</span>
              <Wallet className="h-4 w-4 text-[#A855F7]" />
            </div>
            <div className="text-2xl font-bold font-mono text-[var(--text-main)] mt-2">
              ${Number(overview.monthly_cost_usd ?? 0).toFixed(4)}
            </div>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              Status: <span className="uppercase font-semibold">{String(overview.budget_level ?? 'normal')}</span> ({String(overview.budget_utilization_pct ?? 0)}%)
              {overview.is_free_tier ? ' · Free Tier' : ''}
            </p>
          </Card>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-[var(--border-subtle)] pb-3">
        {(
          [
            ['analytics', 'Analytics & Usage'],
            ['keys', 'Gemini Key Manager'],
            ['budget', 'Budget Controller'],
            ['failovers', 'Failover & Health'],
          ] as Array<[TabId, string]>
        ).map(([id, label]) => (
          <Button
            key={id}
            size="sm"
            variant={tab === id ? 'primary' : 'secondary'}
            onClick={() => setTab(id)}
          >
            {label}
          </Button>
        ))}
      </div>

      {/* TAB 1: Analytics */}
      {tab === 'analytics' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <h2 className="font-heading text-lg font-semibold text-[var(--text-main)]">
              Token Consumption &amp; Provider Distribution
            </h2>
            <div className="flex items-center gap-2">
              {(['daily', 'weekly', 'monthly'] as const).map((p) => (
                <Button key={p} size="sm" variant={period === p ? 'primary' : 'ghost'} onClick={() => setPeriod(p)}>
                  {p.charAt(0).toUpperCase() + p.slice(1)}
                </Button>
              ))}
            </div>
          </div>

          <Card title="Daily Token & Request Breakdown" description="Actual provider telemetry recorded in PostgreSQL.">
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dailySeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" />
                  <XAxis dataKey="date" stroke="#94A3B8" fontSize={12} />
                  <YAxis stroke="#94A3B8" fontSize={12} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="input_tokens" name="Input Tokens" fill="#7657F6" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="output_tokens" name="Output Tokens" fill="#22C55E" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card title="Usage by Agent">
              <div className="space-y-2">
                {byAgent.length === 0 ? (
                  <p className="text-xs text-[var(--text-secondary)]">No agent telemetry recorded in this window.</p>
                ) : (
                  byAgent.map((a) => (
                    <div key={String(a.agent)} className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-[var(--bg-secondary)]">
                      <span className="font-mono text-[var(--text-main)]">{String(a.agent)}</span>
                      <span className="text-[var(--text-secondary)]">
                        {String(a.requests)} reqs · {Number(a.tokens ?? 0).toLocaleString()} tokens
                      </span>
                    </div>
                  ))
                )}
              </div>
            </Card>

            <Card title="Usage by Model">
              <div className="space-y-2">
                {byModel.length === 0 ? (
                  <p className="text-xs text-[var(--text-secondary)]">No model telemetry recorded in this window.</p>
                ) : (
                  byModel.map((m) => (
                    <div key={String(m.model)} className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-[var(--bg-secondary)]">
                      <span className="font-mono text-[var(--text-main)]">{String(m.model)} ({String(m.provider)})</span>
                      <span className="text-[var(--text-secondary)]">
                        {String(m.requests)} reqs · {Number(m.tokens ?? 0).toLocaleString()} tokens
                      </span>
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* TAB 2: Gemini Key Manager */}
      {tab === 'keys' && (
        <div className="space-y-6">
          <Card
            title="Add Gemini API Key"
            description="Keys are encrypted at rest with AES-256-GCM and grouped by Google Cloud Project ID so shared quotas are respected."
          >
            <form onSubmit={handleAddKey} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <input
                value={keyLabel}
                onChange={(e) => setKeyLabel(e.target.value)}
                placeholder="Friendly Label (e.g. Prod Key A)"
                className="rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm text-[var(--text-main)]"
              />
              <input
                type="password"
                value={keySecret}
                onChange={(e) => setKeySecret(e.target.value)}
                placeholder="AIza... (never stored plaintext)"
                className="rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
              <input
                value={keyProjectId}
                onChange={(e) => setKeyProjectId(e.target.value)}
                placeholder="GCP Project ID (e.g. gcp-proj-a)"
                className="rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
              <input
                type="number"
                min={1}
                max={1000}
                value={keyPriority}
                onChange={(e) => setKeyPriority(Number(e.target.value))}
                placeholder="Priority (1=highest)"
                className="rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
              <Button type="submit" variant="primary" isLoading={submittingKey} leftIcon={<Plus className="h-4 w-4" />}>
                Add Key
              </Button>
            </form>
          </Card>

          <Card title="Encrypted Gemini Keys" description="Masked view only. Keys sharing a GCP Project ID form one quota pool.">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                  <tr>
                    <th className="py-2 pr-3">Label</th>
                    <th className="py-2 pr-3">Masked Key</th>
                    <th className="py-2 pr-3">GCP Project</th>
                    <th className="py-2 pr-3">Priority</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Last Success</th>
                    <th className="py-2 pr-3">Last Failure</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {keys.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-6 text-center text-[var(--text-secondary)]">
                        No encrypted Gemini keys stored yet. Add keys above or use .env GEMINI_API_KEY fallback.
                      </td>
                    </tr>
                  ) : (
                    keys.map((k) => (
                      <tr key={String(k.id)}>
                        <td className="py-2.5 pr-3 font-medium text-[var(--text-main)]">{String(k.label)}</td>
                        <td className="py-2.5 pr-3 font-mono text-[var(--text-secondary)]">{String(k.masked_key)}</td>
                        <td className="py-2.5 pr-3 font-mono text-[var(--text-main)]">{String(k.project_identifier)}</td>
                        <td className="py-2.5 pr-3 font-mono">{String(k.priority)}</td>
                        <td className="py-2.5 pr-3">
                          <Badge variant={k.is_enabled ? (k.project_health_status === 'healthy' ? 'success' : 'info') : 'warning'}>
                            {k.is_enabled ? String(k.project_health_status) : 'disabled'}
                          </Badge>
                        </td>
                        <td className="py-2.5 pr-3 text-[var(--text-secondary)]">
                          {k.last_success_at ? formatDateTime(String(k.last_success_at)) : '—'}
                        </td>
                        <td className="py-2.5 pr-3 text-[#EF4444]">
                          {k.last_error_category ? String(k.last_error_category) : '—'}
                        </td>
                        <td className="py-2.5 text-right space-x-1.5">
                          <Button size="sm" variant="secondary" onClick={() => handleTestKey(String(k.id))}>
                            Test
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleToggleKey(String(k.id), !Boolean(k.is_enabled))}
                          >
                            {k.is_enabled ? 'Disable' : 'Enable'}
                          </Button>
                          <Button size="sm" variant="ghost" onClick={() => handleDeleteKey(String(k.id))}>
                            <Trash2 className="h-3.5 w-3.5 text-[#EF4444]" />
                          </Button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {/* TAB 3: Budget Controller */}
      {tab === 'budget' && budget && (
        <Card
          title="Gemini Token Budget Controller"
          description="Configure token safety targets, monetary caps, thresholds, and emergency kill-switch."
          headerAction={
            <Button size="sm" variant="primary" isLoading={savingBudget} onClick={handleSaveBudget}>
              Save Budget Rules
            </Button>
          }
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Daily Token Target</label>
              <input
                type="number"
                value={Number(budgetForm.daily_token_target ?? 250000)}
                onChange={(e) => setBudgetForm({ ...budgetForm, daily_token_target: Number(e.target.value) })}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Monthly Token Target</label>
              <input
                type="number"
                value={Number(budgetForm.monthly_token_target ?? 5000000)}
                onChange={(e) => setBudgetForm({ ...budgetForm, monthly_token_target: Number(e.target.value) })}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Max Gemini Calls / Generation</label>
              <input
                type="number"
                value={Number(budgetForm.max_gemini_calls_per_generation ?? 3)}
                onChange={(e) => setBudgetForm({ ...budgetForm, max_gemini_calls_per_generation: Number(e.target.value) })}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Daily Monetary Budget (USD)</label>
              <input
                type="number"
                step="0.01"
                value={Number(budgetForm.daily_monetary_budget_usd ?? 0)}
                onChange={(e) => setBudgetForm({ ...budgetForm, daily_monetary_budget_usd: Number(e.target.value) })}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Monthly Monetary Budget (USD)</label>
              <input
                type="number"
                step="0.01"
                value={Number(budgetForm.monthly_monetary_budget_usd ?? 0)}
                onChange={(e) => setBudgetForm({ ...budgetForm, monthly_monetary_budget_usd: Number(e.target.value) })}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
            </div>
            <div>
              <label className="block text-xs text-[var(--text-secondary)] mb-1">Max Gemini Calls / User / Day</label>
              <input
                type="number"
                value={Number(budgetForm.max_gemini_calls_per_user_daily ?? 25)}
                onChange={(e) => setBudgetForm({ ...budgetForm, max_gemini_calls_per_user_daily: Number(e.target.value) })}
                className="w-full rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] px-3 py-2 text-sm font-mono text-[var(--text-main)]"
              />
            </div>
          </div>

          <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              ['is_free_tier', 'Free-Tier Mode ($0 billable)'],
              ['hard_limit_enabled', 'Enforce Hard Budget Limit'],
              ['load_balance_projects', 'Load Balance Healthy Projects'],
              ['emergency_disable_gemini', 'Emergency Disable Gemini'],
            ].map(([field, label]) => (
              <label
                key={field}
                className="flex items-center justify-between p-3 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-subtle)] cursor-pointer text-xs text-[var(--text-main)]"
              >
                <span>{label}</span>
                <input
                  type="checkbox"
                  checked={Boolean(budgetForm[field])}
                  onChange={(e) => setBudgetForm({ ...budgetForm, [field]: e.target.checked })}
                />
              </label>
            ))}
          </div>
        </Card>
      )}

      {/* TAB 4: Failovers & Project Health */}
      {tab === 'failovers' && (
        <div className="space-y-6">
          <Card title="Gemini Project Quota Pools" description="Projects in cooldown are automatically skipped until recovery.">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {projects.length === 0 ? (
                <p className="text-xs text-[var(--text-secondary)]">No Gemini projects configured yet.</p>
              ) : (
                projects.map((p) => (
                  <div key={String(p.id)} className="p-3.5 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-subtle)] flex items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-mono font-semibold text-[var(--text-main)]">{String(p.project_identifier)}</p>
                      <p className="text-xs text-[var(--text-secondary)]">
                        Status: {String(p.health_status)} · Keys: {String(p.key_count)} · Requests: {String(p.observed_requests)}
                      </p>
                    </div>
                    <Button size="sm" variant="secondary" onClick={() => handleResetCooldown(String(p.id))}>
                      Reset Cooldown
                    </Button>
                  </div>
                ))
              )}
            </div>
          </Card>

          <Card title="Failover & Cooldown Activity" description="Sanitized infrastructure events (no user prompts or API keys).">
            <div className="space-y-2">
              {failovers.length === 0 ? (
                <p className="text-xs text-[var(--text-secondary)]">No failover events recorded yet.</p>
              ) : (
                failovers.map((ev) => (
                  <div key={String(ev.id)} className="p-3 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] flex items-start justify-between gap-4 text-xs">
                    <div>
                      <Badge variant={ev.event_type === 'project_recovered' ? 'success' : 'warning'}>
                        {String(ev.event_type)}
                      </Badge>
                      <p className="text-[var(--text-main)] mt-1">{String(ev.reason)}</p>
                    </div>
                    <span className="text-[var(--text-secondary)] font-mono flex-shrink-0">
                      {formatDateTime(String(ev.created_at))}
                    </span>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
