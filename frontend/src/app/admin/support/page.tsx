'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import {
  Search,
  MessageSquare,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Save,
} from 'lucide-react';
import { adminApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Input, Textarea } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { SkeletonCard } from '@/components/ui/Skeleton';
import { cn, formatDateTime } from '@/lib/utils';
import type { SupportTicket } from '@/types';

const STATUS_TABS: Array<{ value: 'ALL' | SupportTicket['status']; label: string }> = [
  { value: 'ALL', label: 'All' },
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
];

export default function AdminSupportPage() {
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'ALL' | SupportTicket['status']>('ALL');
  const [isLoading, setIsLoading] = useState(true);

  const [selected, setSelected] = useState<SupportTicket | null>(null);
  const [editStatus, setEditStatus] = useState<SupportTicket['status']>('open');
  const [editPriority, setEditPriority] = useState<SupportTicket['priority']>('medium');
  const [editNotes, setEditNotes] = useState('');
  const [isSaving, setIsSaving] = useState(false);

  const fetchTickets = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await adminApi.getSupportTickets({
        page,
        limit: 12,
        search: search.trim() || undefined,
        status: statusFilter === 'ALL' ? undefined : statusFilter,
      });
      setTickets(res.data.items || []);
      setTotal(res.data.total || 0);
      setPages(res.data.pages || 1);
    } catch {
      toast.error('Failed to load support tickets.');
    } finally {
      setIsLoading(false);
    }
  }, [page, search, statusFilter]);

  useEffect(() => {
    fetchTickets();
  }, [fetchTickets]);

  const openTicketModal = (t: SupportTicket) => {
    setSelected(t);
    setEditStatus(t.status);
    setEditPriority(t.priority);
    setEditNotes(t.admin_notes || '');
  };

  const handleUpdateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setIsSaving(true);
    try {
      await adminApi.updateSupportTicket(selected.id, {
        status: editStatus,
        priority: editPriority,
        admin_notes: editNotes,
      });
      toast.success('Support ticket updated.');
      setSelected(null);
      await fetchTickets();
    } catch {
      toast.error('Failed to update ticket.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            Support Ticket Management
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Triage user support requests, update ticket status/priority, and record internal admin notes.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={fetchTickets}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh (<span className="font-mono">{total}</span>)
        </Button>
      </div>

      {/* Search & Status Tabs */}
      <Card padding="md">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex flex-wrap gap-1.5">
            {STATUS_TABS.map((tab) => (
              <button
                key={tab.value}
                type="button"
                onClick={() => {
                  setStatusFilter(tab.value);
                  setPage(1);
                }}
                className={cn(
                  'px-3 py-1.5 rounded-lg text-xs font-medium transition-all',
                  statusFilter === tab.value
                    ? 'bg-gradient-to-r from-[#2979FF] to-[#00F5FF] text-[#F5F7FF]'
                    : 'bg-[#080B14]/80 text-[#A5AEC4] border border-white/10 hover:text-[#F5F7FF]'
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="w-full lg:w-80">
            <Input
              placeholder="Search subject or message..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              leftAddon={<Search className="h-4 w-4" />}
            />
          </div>
        </div>
      </Card>

      {/* Tickets Table */}
      <Card padding="none">
        {isLoading ? (
          <div className="p-6 space-y-3">
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : tickets.length === 0 ? (
          <div className="p-10 text-center text-sm text-[#A5AEC4]">
            No support tickets match the selected filters.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                    <th className="py-3.5 px-4">Subject</th>
                    <th className="py-3.5 px-4">User</th>
                    <th className="py-3.5 px-4">Category</th>
                    <th className="py-3.5 px-4">Priority</th>
                    <th className="py-3.5 px-4">Status</th>
                    <th className="py-3.5 px-4">Updated</th>
                    <th className="py-3.5 px-4 text-right">Manage</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10 text-sm">
                  {tickets.map((t) => (
                    <tr key={t.id} className="hover:bg-white/[0.03] transition-colors">
                      <td className="py-3.5 px-4 max-w-xs">
                        <p className="font-medium text-[#F5F7FF] truncate">{t.subject}</p>
                        <p className="text-xs text-[#A5AEC4] truncate">{t.message}</p>
                      </td>
                      <td className="py-3.5 px-4 font-mono text-xs text-[#A5AEC4]">
                        {t.user_email || t.user_id}
                      </td>
                      <td className="py-3.5 px-4 text-xs capitalize text-[#F5F7FF]">
                        {t.category}
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <Badge
                          variant={
                            t.priority === 'high'
                              ? 'danger'
                              : t.priority === 'medium'
                              ? 'warning'
                              : 'info'
                          }
                          className="capitalize"
                        >
                          {t.priority}
                        </Badge>
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <Badge
                          variant={
                            t.status === 'resolved' || t.status === 'closed'
                              ? 'success'
                              : t.status === 'in_progress'
                              ? 'info'
                              : 'warning'
                          }
                          className="capitalize"
                        >
                          {t.status.replace('_', ' ')}
                        </Badge>
                      </td>
                      <td className="py-3.5 px-4 font-mono text-xs text-[#A5AEC4] whitespace-nowrap">
                        {formatDateTime(t.updated_at)}
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => openTicketModal(t)}
                          leftIcon={<MessageSquare className="h-3.5 w-3.5 text-[#00F5FF]" />}
                        >
                          Inspect
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {pages > 1 && (
              <div className="flex items-center justify-between px-4 py-3 border-t border-white/10 bg-[#080B14]/50">
                <p className="text-xs font-mono text-[#A5AEC4]">
                  Page {page} of {pages} ({total} tickets)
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

      {/* Ticket Detail & Triage Modal */}
      <Modal
        isOpen={!!selected}
        onClose={() => setSelected(null)}
        title={selected ? `Ticket · ${selected.subject}` : 'Ticket'}
        size="lg"
      >
        {selected && (
          <form onSubmit={handleUpdateTicket} className="space-y-4">
            <div className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[#A5AEC4]">
                <span>
                  From:{' '}
                  <span className="font-mono text-[#00F5FF]">
                    {selected.user_email || selected.user_id}
                  </span>
                </span>
                <span className="font-mono">{formatDateTime(selected.created_at)}</span>
              </div>
              <p className="text-sm text-[#F5F7FF] whitespace-pre-wrap leading-relaxed">
                {selected.message}
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-[#A5AEC4] mb-1.5">
                  Ticket Status
                </label>
                <select
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value as SupportTicket['status'])}
                  className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
                >
                  <option value="open">Open</option>
                  <option value="in_progress">In Progress</option>
                  <option value="resolved">Resolved</option>
                  <option value="closed">Closed</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-[#A5AEC4] mb-1.5">
                  Priority
                </label>
                <select
                  value={editPriority}
                  onChange={(e) => setEditPriority(e.target.value as SupportTicket['priority'])}
                  className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </div>
            </div>

            <Textarea
              label="Internal Admin Notes"
              rows={3}
              placeholder="Document investigation steps or resolution notes..."
              value={editNotes}
              onChange={(e) => setEditNotes(e.target.value)}
            />

            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setSelected(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                variant="primary"
                isLoading={isSaving}
                leftIcon={<Save className="h-4 w-4" />}
              >
                Update Ticket
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
