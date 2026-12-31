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
  Cell,
} from 'recharts';
import { Filter, RefreshCw, AlertTriangle } from 'lucide-react';
import { adminApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { ScoreGauge } from '@/components/analysis/ScoreGauge';
import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import { formatDateTime } from '@/lib/utils';

interface RawSeoGeoMonitoring {
  total_analyses: number;
  seo_analyses: number;
  geo_analyses: number;
  quality_analyses: number;
  avg_seo_score: number;
  avg_geo_score: number;
  avg_quality_score: number;
  top_failing_seo_rules: Array<{ rule_id: string; count: number }>;
  top_failing_geo_rules: Array<{ rule_id: string; count: number }>;
  error_count: number;
  recent_analyses: Array<{
    id: string;
    project_id: string;
    report_type: string;
    seo_score?: number | null;
    geo_score?: number | null;
    quality_score?: number | null;
    total_issues: number;
    created_at: string;
  }>;
}

export default function AdminSeoGeoMonitoringPage() {
  const [data, setData] = useState<RawSeoGeoMonitoring | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [userId, setUserId] = useState('');

  const loadData = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await adminApi.getSeoGeoMonitoring({
        date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
        date_to: dateTo ? new Date(`${dateTo}T23:59:59`).toISOString() : undefined,
        user_id: userId.trim() || undefined,
      });
      setData(res.data as unknown as RawSeoGeoMonitoring);
    } finally {
      setIsLoading(false);
    }
  }, [dateFrom, dateTo, userId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (isLoading) return <AnalysisSkeleton />;

  if (!data) {
    return (
      <Card padding="lg" className="text-center space-y-3">
        <p className="text-sm text-[#EF4444]">Failed to load SEO &amp; GEO monitoring.</p>
        <Button onClick={loadData}>Retry</Button>
      </Card>
    );
  }

  const combinedRules = [
    ...data.top_failing_seo_rules.map((r) => ({ ...r, category: 'SEO', color: '#2979FF' })),
    ...data.top_failing_geo_rules.map((r) => ({ ...r, category: 'GEO', color: '#A855F7' })),
  ].sort((a, b) => b.count - a.count);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            SEO &amp; GEO Platform Monitoring
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Aggregate compliance scores, top failing rule IDs, and recent audit activity across all projects.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={loadData}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh
        </Button>
      </div>

      {/* Filters */}
      <Card padding="md">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-3">
            <Input
              label="From Date"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
            />
          </div>
          <div className="md:col-span-3">
            <Input
              label="To Date"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
            />
          </div>
          <div className="md:col-span-4">
            <Input
              label="Filter by User UUID (optional)"
              placeholder="e.g. 550e8400-e29b-41d4-a716-446655440000"
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
            />
          </div>
          <div className="md:col-span-2 flex gap-2">
            <Button
              variant="primary"
              className="w-full"
              onClick={loadData}
              leftIcon={<Filter className="h-4 w-4" />}
            >
              Apply
            </Button>
          </div>
        </div>
      </Card>

      {/* Counts + Gauges */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <Card padding="md" className="flex flex-col justify-between">
          <div className="space-y-3">
            <p className="text-xs font-medium text-[#A5AEC4] uppercase tracking-wider">
              Analysis Volume
            </p>
            <div className="text-3xl font-bold font-mono text-[#F5F7FF]">
              <AnimatedCounter value={data.total_analyses} />
            </div>
            <div className="space-y-1 text-xs font-mono text-[#A5AEC4]">
              <p>SEO: {data.seo_analyses}</p>
              <p>GEO: {data.geo_analyses}</p>
              <p>Quality: {data.quality_analyses}</p>
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-white/10 flex items-center justify-between text-xs">
            <span className="text-[#A5AEC4] flex items-center gap-1">
              <AlertTriangle className="h-3.5 w-3.5 text-[#EF4444]" /> GEO Errors
            </span>
            <Badge variant={data.error_count > 0 ? 'danger' : 'success'} numeric>
              {data.error_count}
            </Badge>
          </div>
        </Card>

        <Card padding="lg" className="flex flex-col items-center justify-center text-center">
          <ScoreGauge score={data.avg_seo_score} label="Avg SEO Score" size="md" />
        </Card>

        <Card padding="lg" className="flex flex-col items-center justify-center text-center">
          <ScoreGauge score={data.avg_geo_score} label="Avg GEO Score" size="md" />
        </Card>

        <Card padding="lg" className="flex flex-col items-center justify-center text-center">
          <ScoreGauge score={data.avg_quality_score} label="Avg Quality Score" size="md" />
        </Card>
      </div>

      {/* Top Failing Rules Chart */}
      <Card
        title="Most Common Failing SEO & GEO Rule IDs"
        description="Frequency of triggered rules across filtered platform reports."
      >
        {combinedRules.length === 0 ? (
          <p className="py-10 text-center text-sm text-[#A5AEC4]">
            No failing rule data in the selected range.
          </p>
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={combinedRules} margin={{ top: 10, right: 20, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis
                  dataKey="rule_id"
                  tick={{ fontSize: 10, fill: '#A5AEC4' }}
                  angle={-20}
                  textAnchor="end"
                  height={55}
                />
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
                <Bar dataKey="count" name="Occurrences" radius={[6, 6, 0, 0]} barSize={38}>
                  {combinedRules.map((entry, idx) => (
                    <Cell key={idx} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      {/* Recent Analysis Activity */}
      <Card title="Recent Analysis Activity" padding="none">
        {data.recent_analyses.length === 0 ? (
          <div className="p-8 text-center text-sm text-[#A5AEC4]">
            No analysis reports found for this filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Project ID</th>
                  <th className="py-3 px-4">SEO</th>
                  <th className="py-3 px-4">GEO</th>
                  <th className="py-3 px-4">Quality</th>
                  <th className="py-3 px-4">Issues</th>
                  <th className="py-3 px-4">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/10 text-xs">
                {data.recent_analyses.map((rep) => (
                  <tr key={rep.id} className="hover:bg-white/[0.03]">
                    <td className="py-3 px-4">
                      <Badge variant="info" className="uppercase font-mono">
                        {rep.report_type}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 font-mono text-[#A5AEC4]">{rep.project_id}</td>
                    <td className="py-3 px-4 font-mono text-[#F5F7FF]">
                      {rep.seo_score != null ? `${Math.round(rep.seo_score)}%` : '—'}
                    </td>
                    <td className="py-3 px-4 font-mono text-[#F5F7FF]">
                      {rep.geo_score != null ? `${Math.round(rep.geo_score)}%` : '—'}
                    </td>
                    <td className="py-3 px-4 font-mono text-[#F5F7FF]">
                      {rep.quality_score != null ? `${Math.round(rep.quality_score)}%` : '—'}
                    </td>
                    <td className="py-3 px-4 font-mono text-[#F5F7FF]">{rep.total_issues}</td>
                    <td className="py-3 px-4 font-mono text-[#A5AEC4] whitespace-nowrap">
                      {formatDateTime(rep.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
