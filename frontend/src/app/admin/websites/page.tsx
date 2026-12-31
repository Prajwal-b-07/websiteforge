'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import {
  Search,
  Eye,
  Archive,
  ArchiveRestore,
  Trash2,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Globe,
} from 'lucide-react';
import { adminApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Modal, ConfirmModal } from '@/components/ui/Modal';
import { SkeletonCard } from '@/components/ui/Skeleton';
import { WebsitePreview } from '@/components/editor/WebsitePreview';
import { cn, formatDateTime } from '@/lib/utils';
import type { AdminWebsite } from '@/types';

interface WebsitePageSummary {
  id: string;
  slug: string;
  title: string;
  meta_title?: string;
  html_content?: string;
  css_content?: string;
  version_number: number;
  updated_at: string;
}

interface BackendWebsiteDetail {
  website: AdminWebsite;
  pages: WebsitePageSummary[];
  versions_count: number;
}

export default function AdminWebsitesPage() {
  const [websites, setWebsites] = useState<AdminWebsite[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'draft' | 'active' | 'published'>('ALL');
  const [archivedFilter, setArchivedFilter] = useState<'ALL' | 'ACTIVE' | 'ARCHIVED'>('ALL');
  const [isLoading, setIsLoading] = useState(true);

  const [detail, setDetail] = useState<BackendWebsiteDetail | null>(null);
  const [selectedSlug, setSelectedSlug] = useState<string>('');
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);

  const [confirmDelete, setConfirmDelete] = useState<AdminWebsite | null>(null);
  const [isMutating, setIsMutating] = useState(false);

  const fetchWebsites = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await adminApi.getWebsites({
        page,
        limit: 12,
        search: search.trim() || undefined,
        status: statusFilter === 'ALL' ? undefined : statusFilter,
        archived:
          archivedFilter === 'ALL' ? undefined : archivedFilter === 'ARCHIVED' ? true : false,
      });
      setWebsites(res.data.items || []);
      setTotal(res.data.total || 0);
      setPages(res.data.pages || 1);
    } catch {
      toast.error('Failed to load websites.');
    } finally {
      setIsLoading(false);
    }
  }, [page, search, statusFilter, archivedFilter]);

  useEffect(() => {
    fetchWebsites();
  }, [fetchWebsites]);

  const handleViewWebsite = async (projectId: string) => {
    setIsLoadingDetail(true);
    setDetail(null);
    try {
      const res = await adminApi.getWebsite(projectId);
      const data = res.data as unknown as BackendWebsiteDetail;
      setDetail(data);
      setSelectedSlug(data.pages[0]?.slug || '');
    } catch {
      toast.error('Failed to load website details.');
    } finally {
      setIsLoadingDetail(false);
    }
  };

  const handleToggleArchive = async (site: AdminWebsite) => {
    setIsMutating(true);
    try {
      await adminApi.updateWebsite(site.id, { is_archived: !site.is_archived });
      toast.success(
        `${site.name} ${site.is_archived ? 'unarchived' : 'archived'}.`
      );
      await fetchWebsites();
    } catch {
      toast.error('Failed to update website.');
    } finally {
      setIsMutating(false);
    }
  };

  const handleDeleteWebsite = async () => {
    if (!confirmDelete) return;
    setIsMutating(true);
    try {
      await adminApi.deleteWebsite(confirmDelete.id);
      toast.success(`Deleted "${confirmDelete.name}".`);
      setConfirmDelete(null);
      await fetchWebsites();
    } catch {
      toast.error('Failed to delete website.');
    } finally {
      setIsMutating(false);
    }
  };

  const activePage = detail?.pages.find((p) => p.slug === selectedSlug) || detail?.pages[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            Website Management
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Inspect all platform websites, preview generated pages, archive inactive sites, or moderate projects.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={fetchWebsites}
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
              placeholder="Search websites by name or description..."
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
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as 'ALL' | 'draft' | 'active' | 'published');
                setPage(1);
              }}
              className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
            >
              <option value="ALL">All Statuses</option>
              <option value="draft">Draft</option>
              <option value="active">Active</option>
              <option value="published">Published</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <select
              value={archivedFilter}
              onChange={(e) => {
                setArchivedFilter(e.target.value as 'ALL' | 'ACTIVE' | 'ARCHIVED');
                setPage(1);
              }}
              className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
            >
              <option value="ALL">All Visibility</option>
              <option value="ACTIVE">Unarchived Only</option>
              <option value="ARCHIVED">Archived Only</option>
            </select>
          </div>
        </div>
      </Card>

      {/* Websites Table */}
      <Card padding="none">
        {isLoading ? (
          <div className="p-6 space-y-3">
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : websites.length === 0 ? (
          <div className="p-10 text-center text-sm text-[#A5AEC4]">
            No websites found matching your filters.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#080B14]/70 border-b border-white/10 text-xs font-semibold text-[#A5AEC4] uppercase tracking-wider">
                    <th className="py-3.5 px-3">Website</th>
                    <th className="py-3.5 px-3">Owner</th>
                    <th className="py-3.5 px-3">Status</th>
                    <th className="py-3.5 px-3">Scores</th>
                    <th className="py-3.5 px-3 hidden xl:table-cell">Updated</th>
                    <th className="py-3.5 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10 text-sm">
                  {websites.map((site) => (
                    <tr key={site.id} className="hover:bg-white/[0.03] transition-colors">
                      <td className="py-3.5 px-3 max-w-[180px]">
                        <p className="font-medium text-[#F5F7FF] truncate">{site.name}</p>
                        <p className="text-xs font-mono text-[#A5AEC4]">
                          {site.pages_count ?? 0} page(s)
                        </p>
                      </td>
                      <td
                        className="py-3.5 px-3 font-mono text-xs text-[#A5AEC4] max-w-[180px] truncate"
                        title={site.owner_email || site.owner_id}
                      >
                        {site.owner_email || site.owner_id}
                      </td>
                      <td className="py-3.5 px-3 whitespace-nowrap">
                        <div className="flex items-center gap-1.5">
                          <Badge
                            variant={
                              site.status === 'published'
                                ? 'success'
                                : site.status === 'active'
                                ? 'info'
                                : 'default'
                            }
                            className="capitalize"
                          >
                            {site.status}
                          </Badge>
                          {site.is_archived && <Badge variant="warning">Archived</Badge>}
                        </div>
                      </td>
                      <td className="py-3.5 px-3 font-mono text-xs whitespace-nowrap">
                        <span className="text-[#00F5FF]">
                          SEO {site.seo_score != null ? `${Math.round(site.seo_score)}%` : '—'}
                        </span>
                        <span className="mx-1.5 text-[#A5AEC4]">·</span>
                        <span className="text-[#A855F7]">
                          GEO {site.geo_score != null ? `${Math.round(site.geo_score)}%` : '—'}
                        </span>
                      </td>
                      <td className="py-3.5 px-3 font-mono text-xs text-[#A5AEC4] whitespace-nowrap hidden xl:table-cell">
                        {formatDateTime(site.updated_at)}
                      </td>
                      <td className="py-3.5 px-3 text-right">
                        <div className="inline-flex flex-wrap justify-end items-center gap-1.5">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleViewWebsite(site.id)}
                            leftIcon={<Eye className="h-3.5 w-3.5 text-[#00F5FF]" />}
                          >
                            Preview
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={isMutating}
                            onClick={() => handleToggleArchive(site)}
                            leftIcon={
                              site.is_archived ? (
                                <ArchiveRestore className="h-3.5 w-3.5 text-[#39FF88]" />
                              ) : (
                                <Archive className="h-3.5 w-3.5 text-[#F59E0B]" />
                              )
                            }
                          >
                            {site.is_archived ? 'Unarchive' : 'Archive'}
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            onClick={() => setConfirmDelete(site)}
                            leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                          >
                            Delete
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {pages > 1 && (
              <div className="flex items-center justify-between px-4 py-3 border-t border-white/10 bg-[#080B14]/50">
                <p className="text-xs font-mono text-[#A5AEC4]">
                  Page {page} of {pages} ({total} websites)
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

      {/* Website Detail & Preview Modal */}
      <Modal
        isOpen={isLoadingDetail || !!detail}
        onClose={() => {
          setDetail(null);
          setIsLoadingDetail(false);
        }}
        title={detail ? `Website Inspector · ${detail.website.name}` : 'Loading Website...'}
        size="xl"
      >
        {isLoadingDetail ? (
          <SkeletonCard />
        ) : detail ? (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Owner</p>
                <p className="font-mono text-[#F5F7FF] mt-0.5 truncate">
                  {detail.website.owner_email || detail.website.owner_id}
                </p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Status</p>
                <p className="font-semibold text-[#00F5FF] capitalize mt-0.5">
                  {detail.website.status} {detail.website.is_archived ? '(Archived)' : ''}
                </p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Pages</p>
                <p className="font-mono text-[#F5F7FF] mt-0.5">{detail.pages.length}</p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-[#A5AEC4]">Total Versions</p>
                <p className="font-mono text-[#F5F7FF] mt-0.5">{detail.versions_count}</p>
              </div>
            </div>

            {detail.pages.length > 0 ? (
              <div className="space-y-3">
                <div className="flex flex-wrap gap-1.5">
                  {detail.pages.map((pg) => (
                    <button
                      key={pg.id}
                      type="button"
                      onClick={() => setSelectedSlug(pg.slug)}
                      className={cn(
                        'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition-all',
                        activePage?.slug === pg.slug
                          ? 'bg-gradient-to-r from-[#2979FF] to-[#00F5FF] text-[#F5F7FF]'
                          : 'bg-[#080B14]/80 text-[#A5AEC4] border border-white/10 hover:text-[#F5F7FF]'
                      )}
                    >
                      <Globe className="h-3 w-3" />
                      /{pg.slug} (v{pg.version_number})
                    </button>
                  ))}
                </div>

                {activePage &&
                  (activePage.html_content ? (
                    <WebsitePreview
                      htmlContent={activePage.html_content}
                      cssContent={activePage.css_content}
                      device="desktop"
                      title={`/${activePage.slug} — ${activePage.meta_title || activePage.title}`}
                    />
                  ) : (
                    <div className="rounded-xl border border-white/10 bg-[#080B14]/85 overflow-hidden">
                      <div className="h-8 bg-[#101526] border-b border-white/10 px-3 flex items-center gap-1.5">
                        <span className="w-2.5 h-2.5 rounded-full bg-[#EF4444]" />
                        <span className="w-2.5 h-2.5 rounded-full bg-[#F59E0B]" />
                        <span className="w-2.5 h-2.5 rounded-full bg-[#39FF88]" />
                        <span className="ml-2 text-[11px] font-mono text-[#A5AEC4]">
                          /{activePage.slug} · v{activePage.version_number}
                        </span>
                      </div>
                      <div className="p-5 space-y-2">
                        <h4 className="font-heading text-base font-semibold text-[#F5F7FF]">
                          {activePage.title}
                        </h4>
                        <p className="text-xs text-[#A5AEC4]">
                          Meta Title:{' '}
                          <span className="text-[#F5F7FF]">{activePage.meta_title || '—'}</span>
                        </p>
                        <p className="text-xs font-mono text-[#A5AEC4]">
                          Last Updated: {formatDateTime(activePage.updated_at)}
                        </p>
                      </div>
                    </div>
                  ))}
              </div>
            ) : (
              <p className="text-[#A5AEC4] py-4 text-center">
                No pages have been generated for this website yet.
              </p>
            )}
          </div>
        ) : null}
      </Modal>

      <ConfirmModal
        isOpen={!!confirmDelete}
        onClose={() => setConfirmDelete(null)}
        onConfirm={handleDeleteWebsite}
        title="Delete Website?"
        description={
          confirmDelete
            ? `Permanently delete "${confirmDelete.name}" and all generated pages, versions, and reports?`
            : ''
        }
        confirmLabel="Delete Website"
        confirmVariant="danger"
        isLoading={isMutating}
      />
    </div>
  );
}
