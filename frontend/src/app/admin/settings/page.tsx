'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import {
  Database,
  ShieldCheck,
  Save,
  RefreshCw,
  CheckCircle2,
  XCircle,
  Settings,
} from 'lucide-react';
import { adminApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import type { SystemSettings, SystemHealth, PlatformTheme } from '@/types';

export default function AdminSettingsPage() {
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [themes, setThemes] = useState<PlatformTheme[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);

  const loadAll = useCallback(async () => {
    setIsLoading(true);
    try {
      const [hRes, sRes, tRes] = await Promise.all([
        adminApi.getSystemHealth(),
        adminApi.getSettings(),
        adminApi.getThemes(),
      ]);
      setHealth(hRes.data);
      setSettings(sRes.data);
      setThemes(tRes.data || []);
    } catch {
      toast.error('Failed to load system settings or health.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setIsSaving(true);
    try {
      const res = await adminApi.updateSettings({
        app_name: settings.app_name,
        maintenance_mode: settings.maintenance_mode,
        registration_enabled: settings.registration_enabled,
        ai_model: settings.ai_model,
        api_rate_limit_per_hour: Number(settings.api_rate_limit_per_hour),
        max_projects_per_user: Number(settings.max_projects_per_user),
        max_upload_mb: Number(settings.max_upload_mb),
        default_theme_id: settings.default_theme_id || undefined,
        default_typography: settings.default_typography || {
          heading: 'Space Grotesk',
          sans: 'Inter',
          mono: 'JetBrains Mono',
        },
        ai_alert_threshold_pct: Number(settings.ai_alert_threshold_pct),
      });
      setSettings(res.data);
      toast.success('System settings saved!');
      const hRes = await adminApi.getSystemHealth();
      setHealth(hRes.data);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to update settings.';
      toast.error(msg);
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) return <AnalysisSkeleton />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            System Settings &amp; DB Health
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Inspect live PostgreSQL connectivity and configure global platform limits without exposing secrets.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={loadAll}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Re-check Health
        </Button>
      </div>

      {/* Live DB Health & Sanitized Config Flags */}
      {health && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card padding="md">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-xs text-[#A5AEC4] flex items-center gap-1.5">
                  <Database className="h-3.5 w-3.5 text-[#00F5FF]" /> PostgreSQL Database
                </p>
                <p className="text-lg font-heading font-bold text-[#F5F7FF] mt-1">
                  {health.db_connected ? 'Connected' : 'Disconnected'}
                </p>
                <p className="text-xs font-mono text-[#A5AEC4] mt-0.5">
                  Latency: {health.db_latency_ms != null ? `${health.db_latency_ms} ms` : '—'}
                </p>
              </div>
              {health.db_connected ? (
                <CheckCircle2 className="h-5 w-5 text-[#39FF88]" />
              ) : (
                <XCircle className="h-5 w-5 text-[#EF4444]" />
              )}
            </div>
          </Card>

          <Card padding="md">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-xs text-[#A5AEC4] flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-[#A855F7]" /> Gemini API Key Status
                </p>
                <p className="text-lg font-heading font-bold text-[#F5F7FF] mt-1">
                  {health.gemini_key_configured ? 'Configured' : 'Not Configured'}
                </p>
                <p className="text-xs font-mono text-[#A5AEC4] mt-0.5">
                  App Version: v{health.app_version}
                </p>
              </div>
              <Badge variant={health.gemini_key_configured ? 'success' : 'warning'}>
                {health.gemini_key_configured ? 'Ready' : 'Fallback'}
              </Badge>
            </div>
          </Card>

          <Card padding="md">
            <p className="text-xs text-[#A5AEC4] flex items-center gap-1.5">
              <Settings className="h-3.5 w-3.5 text-[#2979FF]" /> Runtime Flags
            </p>
            <div className="flex flex-wrap gap-2 mt-2.5">
              <Badge variant={health.status === 'healthy' ? 'success' : 'danger'}>
                Status: {health.status}
              </Badge>
              <Badge variant={health.debug_mode ? 'warning' : 'default'}>
                Debug: {health.debug_mode ? 'ON' : 'OFF'}
              </Badge>
              <Badge variant={health.maintenance_mode ? 'danger' : 'success'}>
                Maintenance: {health.maintenance_mode ? 'ON' : 'OFF'}
              </Badge>
            </div>
          </Card>
        </div>
      )}

      {/* Editable System Settings Form */}
      {settings && (
        <Card
          title="Global Platform Configuration"
          description="Changes take effect immediately across registration, project quotas, and AI monitoring."
        >
          <form onSubmit={handleSaveSettings} className="space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Input
                label="Application Name"
                value={settings.app_name}
                onChange={(e) => setSettings({ ...settings, app_name: e.target.value })}
                required
              />
              <Input
                label="Default AI Model"
                value={settings.ai_model}
                onChange={(e) => setSettings({ ...settings, ai_model: e.target.value })}
                required
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <Input
                label="API Rate Limit / Hour"
                type="number"
                min={1}
                max={100000}
                value={settings.api_rate_limit_per_hour}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    api_rate_limit_per_hour: Number(e.target.value),
                  })
                }
              />
              <Input
                label="Max Projects / User"
                type="number"
                min={1}
                max={10000}
                value={settings.max_projects_per_user}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    max_projects_per_user: Number(e.target.value),
                  })
                }
              />
              <Input
                label="Max Upload (MB)"
                type="number"
                min={1}
                max={500}
                value={settings.max_upload_mb}
                onChange={(e) =>
                  setSettings({ ...settings, max_upload_mb: Number(e.target.value) })
                }
              />
              <Input
                label="AI Alert Threshold (%)"
                type="number"
                min={1}
                max={100}
                value={settings.ai_alert_threshold_pct}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    ai_alert_threshold_pct: Number(e.target.value),
                  })
                }
              />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Input
                label="Daily Website Generation Limit / User (IST)"
                type="number"
                min={1}
                max={100}
                value={settings.daily_generation_limit ?? 1}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    daily_generation_limit: Number(e.target.value),
                  })
                }
              />
              <Input
                label="Daily AI Editing Limit / User (IST)"
                type="number"
                min={1}
                max={1000}
                value={settings.daily_edit_limit ?? 50}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    daily_edit_limit: Number(e.target.value),
                  })
                }
              />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-[#A5AEC4] mb-1.5">
                  Default Platform Theme
                </label>
                <select
                  value={settings.default_theme_id || ''}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      default_theme_id: e.target.value || null,
                    })
                  }
                  className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
                >
                  <option value="">System Active Default</option>
                  {themes.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} {t.is_default ? '(Current Default)' : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col justify-end gap-3 p-3 rounded-xl bg-[#080B14]/70 border border-white/10">
                <label className="flex items-center justify-between text-sm text-[#F5F7FF] cursor-pointer">
                  <span>Allow New User Registration</span>
                  <input
                    type="checkbox"
                    checked={settings.registration_enabled}
                    onChange={(e) =>
                      setSettings({ ...settings, registration_enabled: e.target.checked })
                    }
                    className="w-4 h-4 accent-[#00F5FF]"
                  />
                </label>
                <label className="flex items-center justify-between text-sm text-[#F5F7FF] cursor-pointer">
                  <span>Maintenance Mode</span>
                  <input
                    type="checkbox"
                    checked={settings.maintenance_mode}
                    onChange={(e) =>
                      setSettings({ ...settings, maintenance_mode: e.target.checked })
                    }
                    className="w-4 h-4 accent-[#EF4444]"
                  />
                </label>
              </div>
            </div>

            <div className="flex justify-end pt-2 border-t border-white/10">
              <Button
                type="submit"
                variant="primary"
                isLoading={isSaving}
                leftIcon={<Save className="h-4 w-4" />}
              >
                Save System Settings
              </Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
}
