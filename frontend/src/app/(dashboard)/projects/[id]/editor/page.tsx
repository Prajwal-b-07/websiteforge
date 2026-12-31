'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import toast from 'react-hot-toast';
import {
  Save,
  History,
  RotateCcw,
  ChevronDown,
  ChevronUp,
  GitCompare,
  Download,
  Rocket,
} from 'lucide-react';
import { pages as pagesApi, exportApi } from '@/lib/api';
import { useProject } from '@/hooks/useProject';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { Skeleton, SkeletonCard } from '@/components/ui/Skeleton';
import { DeviceToggle, type DeviceType } from '@/components/editor/DeviceToggle';
import { WebsitePreview } from '@/components/editor/WebsitePreview';
import { MetadataEditor } from '@/components/editor/MetadataEditor';
import { PageEditor } from '@/components/editor/PageEditor';
import { AiChatEditor } from '@/components/editor/AiChatEditor';
import { cn, formatDateTime } from '@/lib/utils';
import type { Page, PageVersion, VersionCompareResponse } from '@/types';

const PAGE_SLUGS = ['home', 'about', 'services', 'contact', 'faq'];

function DiffLines({ diff }: { diff: string }) {
  const lines = diff.split('\n');
  return (
    <pre className="p-3 bg-[#080B14] border border-white/10 text-[#A5AEC4] rounded-lg overflow-auto max-h-64 font-mono text-[11px] leading-relaxed">
      {lines.map((line, idx) => {
        const isAdd = line.startsWith('+') && !line.startsWith('+++');
        const isDel = line.startsWith('-') && !line.startsWith('---');
        const isHunk = line.startsWith('@@');
        return (
          <div
            key={idx}
            className={cn(
              'px-1.5 rounded-sm whitespace-pre font-mono',
              isAdd && 'text-[#39FF88] bg-[#39FF88]/10',
              isDel && 'text-[#EF4444] bg-[#EF4444]/10',
              isHunk && 'text-[#00F5FF] bg-[#00F5FF]/10 font-semibold'
            )}
          >
            {line || ' '}
          </div>
        );
      })}
    </pre>
  );
}

export default function WebsiteEditorPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { project, pages: loadedPages, isLoading, refetch } = useProject(projectId);

  const [selectedSlug, setSelectedSlug] = useState('home');
  const [currentPage, setCurrentPage] = useState<Page | null>(null);
  const [metaTitle, setMetaTitle] = useState('');
  const [metaDescription, setMetaDescription] = useState('');
  const [htmlContent, setHtmlContent] = useState('');
  const [cssContent, setCssContent] = useState('');

  const [versions, setVersions] = useState<PageVersion[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [compareVersion, setCompareVersion] = useState<PageVersion | null>(null);
  const [compareDiff, setCompareDiff] = useState<VersionCompareResponse | null>(null);
  const [isLoadingDiff, setIsLoadingDiff] = useState(false);

  const [device, setDevice] = useState<DeviceType>('desktop');
  const [isSaving, setIsSaving] = useState(false);
  const [isRestoring, setIsRestoring] = useState(false);
  const [isLoadingPage, setIsLoadingPage] = useState(false);

  const availableSlugs = loadedPages.length > 0
    ? loadedPages.map((p) => p.slug)
    : PAGE_SLUGS;

  const loadPage = useCallback(
    async (slug: string) => {
      setIsLoadingPage(true);
      try {
        const res = await pagesApi.get(projectId, slug);
        const page = res.data;
        setCurrentPage(page);
        setMetaTitle(page.meta_title || '');
        setMetaDescription(page.meta_description || '');
        setHtmlContent(page.html_content || '');
        setCssContent(page.css_content || '');

        try {
          const verRes = await pagesApi.listVersions(projectId, slug);
          setVersions(verRes.data);
        } catch {
          setVersions([]);
        }
      } catch {
        setCurrentPage(null);
      } finally {
        setIsLoadingPage(false);
      }
    },
    [projectId]
  );

  useEffect(() => {
    if (loadedPages.length > 0 && !loadedPages.some((p) => p.slug === selectedSlug)) {
      setSelectedSlug(loadedPages[0].slug);
    }
  }, [loadedPages, selectedSlug]);

  useEffect(() => {
    loadPage(selectedSlug);
  }, [selectedSlug, loadPage]);

  const handleSaveChanges = async () => {
    if (!currentPage) return;
    setIsSaving(true);
    try {
      const res = await pagesApi.update(projectId, selectedSlug, {
        meta_title: metaTitle,
        meta_description: metaDescription,
        html_content: htmlContent,
        css_content: cssContent,
        change_description: 'Manual edit via Website Editor',
      });
      setCurrentPage(res.data);
      const verRes = await pagesApi.listVersions(projectId, selectedSlug);
      setVersions(verRes.data);
      toast.success(`Saved! Page updated to v${res.data.version_number}.`);
    } catch {
      toast.error('Failed to save page changes.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleOpenCompare = async (ver: PageVersion) => {
    setCompareVersion(ver);
    setCompareDiff(null);
    if (!currentPage) return;
    setIsLoadingDiff(true);
    try {
      const res = await pagesApi.compareVersions(
        projectId,
        selectedSlug,
        ver.version_number,
        currentPage.version_number
      );
      setCompareDiff(res.data);
    } catch {
      setCompareDiff(null);
    } finally {
      setIsLoadingDiff(false);
    }
  };

  const handleRestoreVersion = async (versionId: string) => {
    setIsRestoring(true);
    try {
      const res = await pagesApi.restoreVersion(projectId, selectedSlug, versionId);
      setCurrentPage(res.data);
      setMetaTitle(res.data.meta_title || '');
      setMetaDescription(res.data.meta_description || '');
      setHtmlContent(res.data.html_content || '');
      setCssContent(res.data.css_content || '');
      const verRes = await pagesApi.listVersions(projectId, selectedSlug);
      setVersions(verRes.data);
      setCompareVersion(null);
      toast.success(`Restored! Now at v${res.data.version_number}.`);
    } catch {
      toast.error('Failed to restore version.');
    } finally {
      setIsRestoring(false);
    }
  };

  const handleExport = async () => {
    try {
      const res = await exportApi.downloadZip(projectId);
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${project?.name || 'website'}_export.zip`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      toast.success('ZIP exported!');
    } catch {
      toast.error('Failed to export ZIP.');
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-4 animate-fade-in">
        <Skeleton className="h-16 w-full rounded-xl" />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-4 space-y-4">
            <SkeletonCard className="h-16" />
            <SkeletonCard className="h-48" />
            <SkeletonCard className="h-64" />
          </div>
          <div className="lg:col-span-8">
            <Skeleton className="h-[680px] w-full rounded-xl" />
          </div>
        </div>
      </div>
    );
  }

  if (loadedPages.length === 0 && !currentPage && !isLoadingPage) {
    return (
      <Card padding="lg" className="text-center max-w-xl mx-auto">
        <div className="py-8 space-y-4">
          <div className="w-14 h-14 bg-[#2979FF]/20 border border-[#00F5FF]/30 rounded-2xl flex items-center justify-center mx-auto">
            <Rocket className="h-7 w-7 text-[#00F5FF]" />
          </div>
          <h2 className="text-xl font-heading font-bold text-[#F5F7FF]">No Generated Pages Yet</h2>
          <p className="text-sm text-[#A5AEC4]">
            Generate your website from the Content Plan page first to edit and preview your pages here.
          </p>
          <div className="flex justify-center gap-3">
            <Link href={`/projects/${projectId}/plan`}>
              <Button variant="primary">Go to Content Plan</Button>
            </Link>
            <Button variant="secondary" onClick={refetch}>
              Refresh
            </Button>
          </div>
        </div>
      </Card>
    );
  }

  return (
    <div className="space-y-4 page-enter">
      {/* Top Toolbar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[#101526]/85 backdrop-blur-xl border border-white/10 rounded-xl px-4 py-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-heading font-bold text-[#F5F7FF]">Website Editor</h1>
            {currentPage && (
              <Badge variant="info" numeric>
                v{currentPage.version_number}
              </Badge>
            )}
          </div>
          <p className="text-xs text-[#A5AEC4] mt-0.5">
            Edit metadata, copy, and HTML while previewing changes live across devices.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <DeviceToggle device={device} onChange={setDevice} />
          <Button
            variant="secondary"
            size="sm"
            onClick={handleExport}
            leftIcon={<Download className="h-4 w-4" />}
          >
            Export ZIP
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={handleSaveChanges}
            isLoading={isSaving}
            disabled={!currentPage}
            leftIcon={<Save className="h-4 w-4" />}
          >
            Save Changes
          </Button>
        </div>
      </div>

      {/* Split Layout: 1/3 Left Editor, 2/3 Right Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* LEFT PANEL (1/3 width -> 4 cols) */}
        <div className="lg:col-span-4 space-y-4">
          {/* Page Selector Tabs */}
          <Card padding="sm">
            <div className="flex flex-wrap gap-1.5">
              {availableSlugs.map((slug) => (
                <button
                  key={slug}
                  type="button"
                  onClick={() => setSelectedSlug(slug)}
                  className={cn(
                    'px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition-all',
                    selectedSlug === slug
                      ? 'bg-gradient-to-r from-[var(--primary-blue)] to-[var(--electric-cyan)] text-[#F5F7FF] shadow-sm shadow-[#2979FF]/25'
                      : 'bg-[#080B14]/80 text-[#A5AEC4] border border-white/10 hover:text-[#F5F7FF] hover:border-[#00F5FF]/40'
                  )}
                >
                  {slug}
                </button>
              ))}
            </div>
          </Card>

          {isLoadingPage ? (
            <div className="space-y-4">
              <SkeletonCard className="h-44" />
              <SkeletonCard className="h-64" />
            </div>
          ) : currentPage ? (
            <>
              {/* Conversational AI Website Editor */}
              <Card padding="md">
                <AiChatEditor
                  projectId={projectId}
                  activeSlug={selectedSlug}
                  onApplied={(payload) => {
                    if (payload.targetSlug !== selectedSlug) {
                      setSelectedSlug(payload.targetSlug);
                    }
                    setHtmlContent(payload.htmlContent);
                    setCssContent(payload.cssContent);
                    if (payload.metaTitle !== undefined && payload.metaTitle !== null) {
                      setMetaTitle(payload.metaTitle);
                    }
                    if (payload.metaDescription !== undefined && payload.metaDescription !== null) {
                      setMetaDescription(payload.metaDescription);
                    }
                    refetch();
                    loadPage(payload.targetSlug);
                  }}
                />
              </Card>

              {/* Metadata Editor */}
              <Card title="SEO Metadata" padding="md">
                <MetadataEditor
                  metaTitle={metaTitle}
                  metaDescription={metaDescription}
                  onMetaTitleChange={setMetaTitle}
                  onMetaDescriptionChange={setMetaDescription}
                />
              </Card>

              {/* Sections / HTML Editor */}
              <Card padding="md">
                <PageEditor htmlContent={htmlContent} onChange={setHtmlContent} />
              </Card>

              {/* Version History Accordion */}
              <Card padding="none">
                <button
                  type="button"
                  onClick={() => setHistoryOpen(!historyOpen)}
                  className="w-full flex items-center justify-between px-5 py-4 text-left hover:bg-white/5 transition-colors rounded-xl"
                >
                  <div className="flex items-center gap-2">
                    <History className="h-4 w-4 text-[#00F5FF]" />
                    <span className="text-sm font-heading font-semibold text-[#F5F7FF]">
                      Version History (<span className="font-mono">{versions.length}</span>)
                    </span>
                  </div>
                  {historyOpen ? (
                    <ChevronUp className="h-4 w-4 text-[#A5AEC4]" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-[#A5AEC4]" />
                  )}
                </button>

                {historyOpen && (
                  <div className="px-5 pb-4 space-y-2.5 border-t border-white/10 pt-3 max-h-64 overflow-y-auto">
                    {versions.length === 0 ? (
                      <p className="text-xs text-[#A5AEC4]">
                        No previous versions yet. Saving changes creates a version snapshot.
                      </p>
                    ) : (
                      versions.map((ver) => (
                        <div
                          key={ver.id}
                          className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10 flex items-start justify-between gap-2"
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <Badge variant="default" numeric>
                                v{ver.version_number}
                              </Badge>
                              <span className="text-[11px] font-mono text-[#A5AEC4]">
                                {formatDateTime(ver.created_at)}
                              </span>
                            </div>
                            <p className="text-xs text-[#A5AEC4] mt-1 truncate">
                              {ver.change_description || 'Snapshot'}
                            </p>
                          </div>
                          <div className="flex items-center gap-1 flex-shrink-0">
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => handleOpenCompare(ver)}
                              title="Compare with current"
                              leftIcon={<GitCompare className="h-3.5 w-3.5" />}
                            >
                              Diff
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              isLoading={isRestoring}
                              onClick={() => handleRestoreVersion(ver.id)}
                              leftIcon={<RotateCcw className="h-3 w-3" />}
                            >
                              Restore
                            </Button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </Card>
            </>
          ) : (
            <Card padding="md" className="text-sm text-[#A5AEC4]">
              Page &quot;/{selectedSlug}&quot; was not found in this project.
            </Card>
          )}
        </div>

        {/* RIGHT PANEL (2/3 width -> 8 cols) */}
        <div className="lg:col-span-8">
          <WebsitePreview
            htmlContent={htmlContent}
            cssContent={cssContent}
            device={device}
            title={`/${selectedSlug} — ${metaTitle || project?.name || 'Preview'}`}
          />
        </div>
      </div>

      {/* Version Compare Modal */}
      <Modal
        isOpen={!!compareVersion}
        onClose={() => {
          setCompareVersion(null);
          setCompareDiff(null);
        }}
        title={`Compare v${compareVersion?.version_number} vs Current (v${currentPage?.version_number})`}
        size="xl"
        footer={
          compareVersion && (
            <>
              <Button
                variant="secondary"
                onClick={() => {
                  setCompareVersion(null);
                  setCompareDiff(null);
                }}
              >
                Close
              </Button>
              <Button
                variant="primary"
                isLoading={isRestoring}
                onClick={() => handleRestoreVersion(compareVersion.id)}
                leftIcon={<RotateCcw className="h-4 w-4" />}
              >
                Restore v{compareVersion.version_number}
              </Button>
            </>
          )
        }
      >
        {compareVersion && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-3 bg-[#080B14]/85 rounded-lg border border-white/10">
                <p className="font-heading font-semibold text-[#A5AEC4] mb-1.5">
                  Historical (<span className="font-mono">v{compareVersion.version_number}</span>)
                </p>
                <p className="text-[#A5AEC4]/75">Meta Title:</p>
                <p className="font-medium text-[#F5F7FF]">
                  {compareDiff?.v1?.meta_title ?? compareVersion.meta_title ?? '—'}
                </p>
                <p className="text-[#A5AEC4]/75 mt-2">Meta Description:</p>
                <p className="text-[#A5AEC4]">
                  {compareDiff?.v1?.meta_description ?? compareVersion.meta_description ?? '—'}
                </p>
              </div>
              <div className="p-3 bg-[#141B2D]/80 rounded-lg border border-[#00F5FF]/30">
                <p className="font-heading font-semibold text-[#00F5FF] mb-1.5">
                  Current (<span className="font-mono">v{currentPage?.version_number}</span>)
                </p>
                <p className="text-[#A5AEC4]/75">Meta Title:</p>
                <p className="font-medium text-[#F5F7FF]">
                  {compareDiff?.v2?.meta_title ?? metaTitle ?? '—'}
                </p>
                <p className="text-[#A5AEC4]/75 mt-2">Meta Description:</p>
                <p className="text-[#A5AEC4]">
                  {compareDiff?.v2?.meta_description ?? metaDescription ?? '—'}
                </p>
              </div>
            </div>

            {isLoadingDiff ? (
              <p className="text-[#A5AEC4] py-4 text-center">Computing unified HTML diff...</p>
            ) : compareDiff ? (
              <div className="space-y-1.5">
                <p className="font-heading font-semibold text-[#F5F7FF]">
                  Unified HTML Diff {compareDiff.has_changes ? '' : '(No HTML changes)'}
                </p>
                {compareDiff.html_diff ? (
                  <DiffLines diff={compareDiff.html_diff} />
                ) : (
                  <pre className="p-3 bg-[#080B14] border border-white/10 text-[#A5AEC4] rounded-lg font-mono text-[11px]">
                    No differences in HTML content.
                  </pre>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <pre className="p-3 bg-[#080B14] border border-white/10 text-[#A5AEC4] rounded-lg overflow-auto max-h-60 font-mono text-[11px]">
                  {compareVersion.html_content}
                </pre>
                <pre className="p-3 bg-[#080B14] border border-white/10 text-[#A5AEC4] rounded-lg overflow-auto max-h-60 font-mono text-[11px]">
                  {htmlContent}
                </pre>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
