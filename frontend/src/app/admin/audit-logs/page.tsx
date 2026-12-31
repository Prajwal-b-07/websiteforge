'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import { Search, ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react';
import { adminApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { SkeletonCard } from '@/components/ui/Skeleton';
import { formatDateTime } from '@/lib/utils';
import type { AdminActivityLogItem } from '@/types';

export default function AdminAuditLogsPage() {
  const [logs, setLogs] = useState<AdminActivityLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [actionFilter, setActionFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'success' | 'failure'>('ALL');
  const [isLoading, setIsLoading] = useState(true);

  const fetchLogs = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await adminApi.getAuditLogs({
        page,
        limit: 20,
        action: actionFilter.trim() || undefined,
        status: statusFilter === 'ALL' ? undefined : statusFilter,
      });
      setLogs(res.data.items || []);
      setTotal(res.data.total || 0);
      setPages(res.data.pages || 1);
    } catch {
      toast.error('Failed to load audit logs.');
    } finally {
      setIsLoading(false);
    }
  }, [page, actionFilter, statusFilter]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            Admin Activity Audit Logs
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Immutable security and administrative mutation trail across the platform.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={fetchLogs}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh (<span className="font-mono">{total}</span>)
        </Button>
      </div>

      {/* Filters */}
      <Card padding="md">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-center">
          <div className="md:col-span-8">
            <Input
              placeholder="Filter by action (e.g. admin_login, user_update, theme_create)..."
              value={actionFilter}
              onChange={(e) => {
                setActionFilter(e.target.value);
                setPage(1);
              }}
              leftAddon={<Search className="h-4 w-4" />}
            />
          </div>
          <div className="md:col-span-4">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as 'ALL' | 'success' | 'failure');
                setPage(1);
              }}
              className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
            >
              <option value="ALL">All Outcomes</option>
              <option value="success">Success</option>
              <option value="failure">Failure</option>
            </select>
          </div>
        </div>
      </Card>

      {/* Logs Table */}
      <Card padding="none">
        {isLoading ? (
          <div className="p-6 space-y-3">
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : logs.length === 0 ? (
          <div className="p-10 text-center text-sm text-[#A5AEC4]">
            No audit log entries match your filter.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                    <th className="py-3.5 px-4">Timestamp</th>
                    <th className="py-3.5 px-4">Admin</th>
                    <th className="py-3.5 px-4">Action</th>
                    <th className="py-3.5 px-4">Target</th>
                    <th className="py-3.5 px-4">Status</th>
                    <th className="py-3.5 px-4">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10 text-xs">
                  {logs.map((log) => (
                    <tr key={log.id} className="hover:bg-white/[0.03] transition-colors">
                      <td className="py-3 px-4 font-mono text-[#A5AEC4] whitespace-nowrap">
                        {formatDateTime(log.created_at)}
                      </td>
                      <td className="py-3 px-4 font-mono text-[#F5F7FF]">
                        {log.admin_email || log.admin_id || '—'}
                      </td>
                      <td className="py-3 px-4 font-mono font-semibold text-[#00F5FF]">
                        {log.action}
                      </td>
                      <td className="py-3 px-4 font-mono text-[#A5AEC4]">
                        {log.target_type}
                        {log.target_id ? ` · ${log.target_id.slice(0, 8)}` : ''}
                      </td>
                      <td className="py-3 px-4 whitespace-nowrap">
                        <Badge variant={log.status === 'success' ? 'success' : 'danger'}>
                          {log.status}
                        </Badge>
                      </td>
                      <td className="py-3 px-4 font-mono text-[#A5AEC4] max-w-xs truncate">
                        {log.details ? JSON.stringify(log.details) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {pages > 1 && (
              <div className="flex items-center justify-between px-4 py-3 border-t border-white/10 bg-[#080B14]/50">
                <p className="text-xs font-mono text-[#A5AEC4]">
                  Page {page} of {pages} ({total} logs)
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={page === 1}
                    onClick={() => setPage((p) => p - 1)}
                    leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                  >
                    Prev
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={page === pages}
                    onClick={() => setPage((p) => p + 1)}
                    rightIcon={<ChevronRight className="h-3.5 w-3.5" />}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
