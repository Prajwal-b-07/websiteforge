'use client';

import {
  BarChart,
  Bar,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import { BarChart3, Activity } from 'lucide-react';
import { Card } from '@/components/ui/Card';

interface AnalyticsPoint {
  name: string;
  SEO: number;
  GEO: number;
  Quality: number;
}

interface TrendPoint {
  name: string;
  Score: number;
}

interface DashboardChartsProps {
  projectCount: number;
  hasAnyScores: boolean;
  analyticsData: AnalyticsPoint[];
  trendData: TrendPoint[];
}

export function DashboardCharts({
  projectCount,
  hasAnyScores,
  analyticsData,
  trendData,
}: DashboardChartsProps) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <Card
        title="SEO / GEO / Quality Comparison"
        description="Compliance comparison across your active projects."
        headerAction={<BarChart3 className="h-5 w-5 text-[#00F5FF]" />}
        className="lg:col-span-7"
      >
        {!projectCount || !hasAnyScores ? (
          <div className="py-12 text-center space-y-2">
            <p className="text-sm text-[#A5AEC4]">
              {projectCount === 0
                ? 'Create a project and run SEO/GEO analysis to view performance analytics.'
                : 'No analysis reports recorded yet. Open a project and run SEO or GEO analysis to populate metrics.'}
            </p>
          </div>
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analyticsData} margin={{ top: 10, right: 16, left: -12, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 11, fill: '#A5AEC4', fontFamily: 'var(--font-mono)' }}
                  axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
                />
                <YAxis
                  domain={[0, 100]}
                  tick={{ fontSize: 11, fill: '#A5AEC4', fontFamily: 'var(--font-mono)' }}
                  axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#101526',
                    borderColor: 'rgba(255,255,255,0.12)',
                    borderRadius: '10px',
                    color: '#F5F7FF',
                    fontSize: '12px',
                    fontFamily: 'var(--font-mono)',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', color: '#A5AEC4' }} />
                <Bar dataKey="SEO" fill="#2979FF" radius={[6, 6, 0, 0]} maxBarSize={28} />
                <Bar dataKey="GEO" fill="#00F5FF" radius={[6, 6, 0, 0]} maxBarSize={28} />
                <Bar dataKey="Quality" fill="#39FF88" radius={[6, 6, 0, 0]} maxBarSize={28} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card
        title="Score Distribution Trend"
        description="Chronological quality trend across audited websites."
        headerAction={<Activity className="h-5 w-5 text-[#A855F7]" />}
        className="lg:col-span-5"
      >
        {!trendData.length ? (
          <div className="py-12 text-center">
            <p className="text-sm text-[#A5AEC4]">
              Run SEO or GEO analysis on at least one project to view score trends.
            </p>
          </div>
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 10, right: 12, left: -14, bottom: 5 }}>
                <defs>
                  <linearGradient id="wfNeonQualityFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#00F5FF" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#2979FF" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 11, fill: '#A5AEC4', fontFamily: 'var(--font-mono)' }}
                  axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
                />
                <YAxis
                  domain={[0, 100]}
                  tick={{ fontSize: 11, fill: '#A5AEC4', fontFamily: 'var(--font-mono)' }}
                  axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#101526',
                    borderColor: 'rgba(255,255,255,0.12)',
                    borderRadius: '10px',
                    color: '#F5F7FF',
                    fontSize: '12px',
                    fontFamily: 'var(--font-mono)',
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="Score"
                  stroke="#00F5FF"
                  strokeWidth={2.5}
                  fillOpacity={1}
                  fill="url(#wfNeonQualityFill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>
    </div>
  );
}
