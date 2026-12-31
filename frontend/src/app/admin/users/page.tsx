'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import {
  Search,
  Eye,
  Shield,
  UserCheck,
  UserX,
  Trash2,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
} from 'lucide-react';
import { adminApi } from '@/lib/api';
import { useAuth } from '@/hooks/useAuth';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Modal, ConfirmModal } from '@/components/ui/Modal';
import { SkeletonCard } from '@/components/ui/Skeleton';
import { formatDate, formatDateTime } from '@/lib/utils';
import type { AdminUser } from '@/types';

interface BackendUserDetail {
  user: AdminUser;
  projects: Array<{
    id: string;
    name: string;
    status: string;
    is_archived?: boolean;
    created_at: string;
  }>;
  analysis_reports: Array<{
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

export default function AdminUsersPage() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState<'ALL' | 'USER' | 'ADMIN'>('ALL');
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'ACTIVE' | 'INACTIVE'>('ALL');
  const [isLoading, setIsLoading] = useState(true);

  const [detailUser, setDetailUser] = useState<BackendUserDetail | null>(null);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);
  const [confirmAction, setConfirmAction] = useState<{
    type: 'toggleActive' | 'toggleRole' | 'delete';
    target: AdminUser;
  } | null>(null);
  const [isMutating, setIsMutating] = useState(false);

  const fetchUsers = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await adminApi.getUsers({
        page,
        limit: 12,
        search: search.trim() || undefined,
        role: roleFilter === 'ALL' ? undefined : roleFilter,
        is_active:
          statusFilter === 'ALL' ? undefined : statusFilter === 'ACTIVE' ? true : false,
      });
      setUsers(res.data.items || []);
      setTotal(res.data.total || 0);
      setPages(res.data.pages || 1);
    } catch {
      toast.error('Failed to load users.');
    } finally {
      setIsLoading(false);
    }
  }, [page, search, roleFilter, statusFilter]);

  useEffect(() => {
    fetchUsers();
  }, [fetchUsers]);

  const handleOpenDetail = async (userId: string) => {
    setIsLoadingDetail(true);
    setDetailUser(null);
    try {
      const res = await adminApi.getUser(userId);
      setDetailUser(res.data as unknown as BackendUserDetail);
    } catch {
      toast.error('Failed to load user details.');
    } finally {
      setIsLoadingDetail(false);
    }
  };

  const handleConfirmMutation = async () => {
    if (!confirmAction) return;
    setIsMutating(true);
    const { type, target } = confirmAction;
    try {
      if (type === 'toggleActive') {
        await adminApi.updateUser(target.id, { is_active: !target.is_active });
        toast.success(
          `User ${target.email} ${target.is_active ? 'deactivated' : 'activated'}.`
        );
      } else if (type === 'toggleRole') {
        const nextRole = target.role === 'ADMIN' ? 'USER' : 'ADMIN';
        await adminApi.updateUser(target.id, { role: nextRole });
        toast.success(`Updated ${target.email} role to ${nextRole}.`);
      } else if (type === 'delete') {
        await adminApi.deleteUser(target.id);
        toast.success(`Deleted user ${target.email}.`);
      }
      setConfirmAction(null);
      await fetchUsers();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Operation failed.';
      toast.error(msg);
    } finally {
      setIsMutating(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            User Management
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Inspect accounts, manage activation and roles, and enforce last-admin safeguards.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={fetchUsers}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh (<span className="font-mono">{total}</span>)
        </Button>
      </div>

      {/* Filters */}
      <Card padding="md">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-center">
          <div className="md:col-span-6">
            <Input
              placeholder="Search by name or email..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              leftAddon={<Search className="h-4 w-4" />}
            />
          </div>
          <div className="md:col-span-3">
            <select
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value as 'ALL' | 'USER' | 'ADMIN');
                setPage(1);
              }}
              className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
            >
              <option value="ALL">All Roles</option>
              <option value="USER">USER</option>
              <option value="ADMIN">ADMIN</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as 'ALL' | 'ACTIVE' | 'INACTIVE');
                setPage(1);
              }}
              className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
            >
              <option value="ALL">All Statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="INACTIVE">Inactive</option>
            </select>
          </div>
        </div>
      </Card>

      {/* Users Table */}
      <Card padding="none">
        {isLoading ? (
          <div className="p-6 space-y-3">
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : users.length === 0 ? (
          <div className="p-10 text-center text-sm text-[#A5AEC4]">
            No users match your current filters.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                    <th className="py-3.5 px-3">User</th>
                    <th className="py-3.5 px-3">Role</th>
                    <th className="py-3.5 px-3">Status</th>
                    <th className="py-3.5 px-3">Sites</th>
                    <th className="py-3.5 px-3 hidden xl:table-cell">Last Login</th>
                    <th className="py-3.5 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10 text-sm">
                  {users.map((u) => {
                    const isSelf = currentUser?.id === u.id;
                    return (
                      <tr key={u.id} className="hover:bg-white/[0.03] transition-colors">
                        <td className="py-3.5 px-3 max-w-[210px]">
                          <div className="flex items-center gap-2">
                            <p className="font-medium text-[#F5F7FF] truncate">{u.full_name}</p>
                            {isSelf && <Badge variant="info">You</Badge>}
                          </div>
                          <p className="text-xs font-mono text-[#A5AEC4] truncate" title={u.email}>
                            {u.email}
                          </p>
                        </td>
                        <td className="py-3.5 px-3 whitespace-nowrap">
                          <Badge variant={u.role === 'ADMIN' ? 'purple' : 'default'}>
                            {u.role}
                          </Badge>
                        </td>
                        <td className="py-3.5 px-3 whitespace-nowrap">
                          <Badge variant={u.is_active ? 'success' : 'danger'} dot>
                            {u.is_active ? 'Active' : 'Inactive'}
                          </Badge>
                        </td>
                        <td className="py-3.5 px-3 font-mono text-xs text-[#F5F7FF]">
                          {u.projects_count ?? 0}
                        </td>
                        <td className="py-3.5 px-3 font-mono text-xs text-[#A5AEC4] whitespace-nowrap hidden xl:table-cell">
                          {u.last_login_at ? formatDateTime(u.last_login_at) : 'Never'}
                        </td>
                        <td className="py-3.5 px-3 text-right">
                          <div className="inline-flex flex-wrap justify-end items-center gap-1.5">
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => handleOpenDetail(u.id)}
                              title="View user detail"
                              leftIcon={<Eye className="h-3.5 w-3.5 text-[#00F5FF]" />}
                            >
                              View
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={isSelf}
                              onClick={() => setConfirmAction({ type: 'toggleActive', target: u })}
                              title={isSelf ? 'Cannot deactivate yourself' : undefined}
                              leftIcon={
                                u.is_active ? (
                                  <UserX className="h-3.5 w-3.5 text-[#F59E0B]" />
                                ) : (
                                  <UserCheck className="h-3.5 w-3.5 text-[#39FF88]" />
                                )
                              }
                            >
                              {u.is_active ? 'Deactivate' : 'Activate'}
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={isSelf}
                              onClick={() => setConfirmAction({ type: 'toggleRole', target: u })}
                              title={isSelf ? 'Cannot change your own role' : undefined}
                              leftIcon={<Shield className="h-3.5 w-3.5 text-[#A855F7]" />}
                            >
                              {u.role === 'ADMIN' ? 'Revoke Admin' : 'Make Admin'}
                            </Button>
                            <Button
                              size="sm"
                              variant="danger"
                              disabled={isSelf}
                              onClick={() => setConfirmAction({ type: 'delete', target: u })}
                              title={isSelf ? 'Cannot delete yourself' : 'Delete user'}
                              leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                            >
                              Delete
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {pages > 1 && (
              <div className="flex items-center justify-between px-4 py-3 border-t border-white/10 bg-[#080B14]/50">
                <p className="text-xs font-mono text-[#A5AEC4]">
                  Page {page} of {pages} ({total} users)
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

      {/* User Detail Modal */}
      <Modal
        isOpen={isLoadingDetail || !!detailUser}
        onClose={() => {
          setDetailUser(null);
          setIsLoadingDetail(false);
        }}
        title={detailUser ? `User Profile · ${detailUser.user.full_name}` : 'Loading User...'}
        size="xl"
      >
        {isLoadingDetail ? (
          <SkeletonCard />
        ) : detailUser ? (
          <div className="space-y-5 text-xs">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Email</p>
                <p className="font-mono text-[#F5F7FF] mt-0.5 truncate">{detailUser.user.email}</p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Role &amp; Status</p>
                <div className="flex items-center gap-1.5 mt-1">
                  <Badge variant={detailUser.user.role === 'ADMIN' ? 'purple' : 'default'}>
                    {detailUser.user.role}
                  </Badge>
                  <Badge variant={detailUser.user.is_active ? 'success' : 'danger'}>
                    {detailUser.user.is_active ? 'Active' : 'Inactive'}
                  </Badge>
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Created</p>
                <p className="font-mono text-[#F5F7FF] mt-0.5">
                  {formatDate(detailUser.user.created_at)}
                </p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Last Login</p>
                <p className="font-mono text-[#F5F7FF] mt-0.5">
                  {detailUser.user.last_login_at
                    ? formatDateTime(detailUser.user.last_login_at)
                    : 'Never'}
                </p>
              </div>
            </div>

            <div>
              <h4 className="font-heading text-sm font-semibold text-[#F5F7FF] mb-2">
                Generated Websites ({detailUser.projects.length})
              </h4>
              {detailUser.projects.length === 0 ? (
                <p className="text-[#A5AEC4]">No projects created yet.</p>
              ) : (
                <div className="space-y-1.5 max-h-40 overflow-y-auto">
                  {detailUser.projects.map((p) => (
                    <div
                      key={p.id}
                      className="px-3 py-2 rounded-lg bg-[#080B14]/70 border border-white/10 flex items-center justify-between"
                    >
                      <span className="font-medium text-[#F5F7FF]">{p.name}</span>
                      <div className="flex items-center gap-2">
                        <Badge variant={p.status === 'published' ? 'success' : 'info'}>
                          {p.status}
                        </Badge>
                        {p.is_archived && <Badge variant="warning">Archived</Badge>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h4 className="font-heading text-sm font-semibold text-[#F5F7FF] mb-2">
                Recent SEO / GEO Analysis Reports ({detailUser.analysis_reports.length})
              </h4>
              {detailUser.analysis_reports.length === 0 ? (
                <p className="text-[#A5AEC4]">No analysis reports yet.</p>
              ) : (
                <div className="space-y-1.5 max-h-40 overflow-y-auto">
                  {detailUser.analysis_reports.map((r) => (
                    <div
                      key={r.id}
                      className="px-3 py-2 rounded-lg bg-[#080B14]/70 border border-white/10 flex items-center justify-between"
                    >
                      <span className="font-mono uppercase text-[#00F5FF]">{r.report_type}</span>
                      <span className="font-mono text-[#F5F7FF]">
                        SEO {r.seo_score ?? '—'}% · GEO {r.geo_score ?? '—'}% · {r.total_issues} issues
                      </span>
                      <span className="font-mono text-[#A5AEC4]">
                        {formatDateTime(r.created_at)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : null}
      </Modal>

      {/* Action Confirmation Modal */}
      <ConfirmModal
        isOpen={!!confirmAction}
        onClose={() => setConfirmAction(null)}
        onConfirm={handleConfirmMutation}
        title={
          confirmAction?.type === 'delete'
            ? 'Delete User Account?'
            : confirmAction?.type === 'toggleRole'
            ? 'Change Administrator Role?'
            : confirmAction?.target.is_active
            ? 'Deactivate User Account?'
            : 'Activate User Account?'
        }
        description={
          confirmAction?.type === 'delete'
            ? `This permanently deletes "${confirmAction.target.email}" and all their projects. Last-admin protection applies.`
            : confirmAction?.type === 'toggleRole'
            ? `Change role for "${confirmAction.target.email}" to ${
                confirmAction.target.role === 'ADMIN' ? 'USER' : 'ADMIN'
              }?`
            : confirmAction
            ? `${confirmAction.target.is_active ? 'Deactivate' : 'Activate'} account "${
                confirmAction.target.email
              }"?`
            : ''
        }
        confirmLabel={
          confirmAction?.type === 'delete' ? 'Delete User' : 'Confirm Update'
        }
        confirmVariant={confirmAction?.type === 'delete' ? 'danger' : 'primary'}
        isLoading={isMutating}
      />
    </div>
  );
}
