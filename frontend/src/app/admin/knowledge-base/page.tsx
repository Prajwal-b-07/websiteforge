'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import {
  BookOpen,
  Upload,
  Search,
  RefreshCw,
  Trash2,
  Eye,
  Edit3,
  Image as ImageIcon,
  Layers,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  Plus,
} from 'lucide-react';
import { knowledgeApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input, Textarea } from '@/components/ui/Input';
import { Badge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import { formatDateTime } from '@/lib/utils';
import type {
  KnowledgeAnalytics,
  KnowledgeCategoryItem,
  KnowledgeDocumentItem,
  KnowledgeOverview,
} from '@/types';

type TabKey = 'overview' | 'documents' | 'visuals' | 'categories' | 'search';

export default function AdminKnowledgeBasePage() {
  const [activeTab, setActiveTab] = useState<TabKey>('overview');
  const [overview, setOverview] = useState<KnowledgeOverview | null>(null);
  const [analytics, setAnalytics] = useState<KnowledgeAnalytics | null>(null);
  const [categories, setCategories] = useState<KnowledgeCategoryItem[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocumentItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Filters
  const [searchTerm, setSearchTerm] = useState('');
  const [filterCategory, setFilterCategory] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [filterType, setFilterType] = useState('');

  // Upload state
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadCategoryId, setUploadCategoryId] = useState('');
  const [uploadTags, setUploadTags] = useState('');
  const [uploadDesc, setUploadDesc] = useState('');
  const [isUploading, setIsUploading] = useState(false);

  // Visual reference upload state
  const [visFile, setVisFile] = useState<File | null>(null);
  const [visTitle, setVisTitle] = useState('');
  const [visCatId, setVisCatId] = useState('');
  const [visStyle, setVisStyle] = useState('');
  const [visPalette, setVisPalette] = useState('');
  const [visTypo, setVisTypo] = useState('');
  const [visLayout, setVisLayout] = useState('');
  const [visComponents, setVisComponents] = useState('');
  const [visAnimation, setVisAnimation] = useState('');
  const [visRights, setVisRights] = useState('');
  const [visDesc, setVisDesc] = useState('');

  // Category create state
  const [newCatName, setNewCatName] = useState('');
  const [newCatDesc, setNewCatDesc] = useState('');
  const [newCatKind, setNewCatKind] = useState<'document' | 'visual'>('document');

  // Modals
  const [previewDoc, setPreviewDoc] = useState<{ title: string; text: string } | null>(null);
  const [editDoc, setEditDoc] = useState<KnowledgeDocumentItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<KnowledgeDocumentItem | null>(null);

  // RAG Search Tester
  const [ragQuery, setRagQuery] = useState('');
  const [ragCatSlug, setRagCatSlug] = useState('');
  const [ragResults, setRagResults] = useState<
    Array<{
      document_id: string;
      document_title: string;
      category: string;
      relevance_score: number;
      content: string;
    }>
  >([]);
  const [ragSource, setRagSource] = useState<string | null>(null);
  const [isSearchingRag, setIsSearchingRag] = useState(false);

  const loadAll = useCallback(async () => {
    setIsLoading(true);
    try {
      const [ov, an, cats, docs] = await Promise.allSettled([
        knowledgeApi.getOverview(),
        knowledgeApi.getAnalytics(30),
        knowledgeApi.listCategories(),
        knowledgeApi.listDocuments({
          search: searchTerm || undefined,
          category_id: filterCategory || undefined,
          processing_status: filterStatus || undefined,
          file_type: filterType || undefined,
          limit: 50,
        }),
      ]);
      if (ov.status === 'fulfilled') setOverview(ov.value.data);
      if (an.status === 'fulfilled') setAnalytics(an.value.data);
      if (cats.status === 'fulfilled') setCategories(cats.value.data);
      if (docs.status === 'fulfilled') setDocuments(docs.value.data.items);
    } finally {
      setIsLoading(false);
    }
  }, [searchTerm, filterCategory, filterStatus, filterType]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleUploadDocuments = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFiles.length) {
      toast.error('Select one or more files or a ZIP archive.');
      return;
    }
    setIsUploading(true);
    try {
      const fd = new FormData();
      selectedFiles.forEach((f) => fd.append('files', f));
      if (uploadTitle.trim()) fd.append('title', uploadTitle.trim());
      if (uploadCategoryId) fd.append('category_id', uploadCategoryId);
      if (uploadTags.trim()) fd.append('tags', uploadTags.trim());
      if (uploadDesc.trim()) fd.append('description', uploadDesc.trim());
      const res = await knowledgeApi.uploadDocuments(fd);
      toast.success(`Uploaded & processed ${res.data.uploaded} document(s).`);
      setSelectedFiles([]);
      setUploadTitle('');
      setUploadTags('');
      setUploadDesc('');
      await loadAll();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Upload failed.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleUploadVisual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!visFile || !visTitle.trim()) {
      toast.error('Provide an image file and a reference title.');
      return;
    }
    setIsUploading(true);
    try {
      const fd = new FormData();
      fd.append('file', visFile);
      fd.append('title', visTitle.trim());
      if (visCatId) fd.append('category_id', visCatId);
      if (visDesc) fd.append('description', visDesc);
      if (visStyle) fd.append('design_style', visStyle);
      if (visPalette) fd.append('color_palette', visPalette);
      if (visTypo) fd.append('typography', visTypo);
      if (visLayout) fd.append('layout_description', visLayout);
      if (visComponents) fd.append('ui_components', visComponents);
      if (visAnimation) fd.append('animation_details', visAnimation);
      if (visRights) fd.append('usage_rights', visRights);
      await knowledgeApi.uploadVisualReference(fd);
      toast.success('Visual reference indexed into Knowledge Base.');
      setVisFile(null);
      setVisTitle('');
      setVisDesc('');
      setVisStyle('');
      setVisPalette('');
      setVisTypo('');
      setVisLayout('');
      setVisComponents('');
      setVisAnimation('');
      setVisRights('');
      await loadAll();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Visual reference upload failed.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCatName.trim()) return;
    try {
      await knowledgeApi.createCategory({
        name: newCatName.trim(),
        description: newCatDesc.trim() || undefined,
        kind: newCatKind,
      });
      toast.success('Category created.');
      setNewCatName('');
      setNewCatDesc('');
      await loadAll();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Failed to create category.');
    }
  };

  const handlePreview = async (doc: KnowledgeDocumentItem) => {
    try {
      const res = await knowledgeApi.previewDocument(doc.id);
      setPreviewDoc({ title: res.data.title, text: res.data.preview_text });
    } catch {
      toast.error('Preview unavailable for this document.');
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editDoc) return;
    try {
      await knowledgeApi.updateDocument(editDoc.id, {
        title: editDoc.title,
        description: editDoc.description,
        category_id: editDoc.category_id,
        version: editDoc.version,
      });
      toast.success('Document metadata updated.');
      setEditDoc(null);
      await loadAll();
    } catch {
      toast.error('Failed to update metadata.');
    }
  };

  const handleReprocess = async (docId: string) => {
    try {
      await knowledgeApi.reprocessDocument(docId);
      toast.success('Document reprocessed.');
      await loadAll();
    } catch {
      toast.error('Failed to reprocess document.');
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await knowledgeApi.deleteDocument(deleteTarget.id);
      toast.success('Document deleted.');
      setDeleteTarget(null);
      await loadAll();
    } catch {
      toast.error('Failed to delete document.');
    }
  };

  const handleRagSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ragQuery.trim()) return;
    setIsSearchingRag(true);
    try {
      const res = await knowledgeApi.search({
        query: ragQuery.trim(),
        category_slug: ragCatSlug || undefined,
        top_k: 6,
      });
      setRagResults(res.data.items);
      setRagSource(res.data.source);
    } catch {
      toast.error('RAG search failed.');
    } finally {
      setIsSearchingRag(false);
    }
  };

  if (isLoading && !overview) return <AnalysisSkeleton />;

  const docCategories = categories.filter((c) => c.kind === 'document');
  const visualCategories = categories.filter((c) => c.kind === 'visual');
  const visualDocs = documents.filter((d) => d.is_visual_reference);

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-heading font-bold text-[#F5F7FF] flex items-center gap-2.5">
            <BookOpen className="h-6 w-6 text-[#00F5FF]" />
            Shared AI Knowledge Base
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Centralized RAG repository &amp; Visual Reference Library shared across all 5 AI agents.
          </p>
        </div>
        <Button variant="secondary" onClick={loadAll} leftIcon={<RefreshCw className="h-4 w-4" />}>
          Refresh
        </Button>
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-white/10 pb-3">
        {(
          [
            { id: 'overview', label: 'Overview & Analytics', icon: Sparkles },
            { id: 'documents', label: 'Document Library', icon: Upload },
            { id: 'visuals', label: 'Visual Reference Library', icon: ImageIcon },
            { id: 'categories', label: 'Categories', icon: Layers },
            { id: 'search', label: 'RAG Search Tester', icon: Search },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
                active
                  ? 'bg-gradient-to-r from-[#2979FF] to-[#00F5FF] text-[#F5F7FF] shadow-md shadow-[#2979FF]/25'
                  : 'bg-[#141B2D]/70 text-[#A5AEC4] border border-white/10 hover:text-[#F5F7FF]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW & ANALYTICS */}
      {activeTab === 'overview' && overview && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card padding="md">
              <p className="text-xs text-[#A5AEC4]">Total Documents</p>
              <p className="text-3xl font-bold font-mono text-[#F5F7FF] mt-1">
                <AnimatedCounter value={overview.total_documents} />
              </p>
              <p className="text-xs text-[#39FF88] mt-1">
                {overview.indexed_documents} indexed · {overview.failed_documents} failed
              </p>
            </Card>
            <Card padding="md">
              <p className="text-xs text-[#A5AEC4]">Chunks &amp; Vectors</p>
              <p className="text-3xl font-bold font-mono text-[#00F5FF] mt-1">
                <AnimatedCounter value={overview.total_vectors} />
              </p>
              <p className="text-xs text-[#A5AEC4] mt-1">{overview.total_chunks} text chunks</p>
            </Card>
            <Card padding="md">
              <p className="text-xs text-[#A5AEC4]">Visual References</p>
              <p className="text-3xl font-bold font-mono text-[#A855F7] mt-1">
                <AnimatedCounter value={overview.total_visual_references} />
              </p>
              <p className="text-xs text-[#A5AEC4] mt-1">Design inspiration assets</p>
            </Card>
            <Card padding="md">
              <p className="text-xs text-[#A5AEC4]">Knowledge Retrievals</p>
              <p className="text-3xl font-bold font-mono text-[#39FF88] mt-1">
                <AnimatedCounter value={overview.total_retrievals} />
              </p>
              <p className="text-xs text-[#A5AEC4] mt-1">
                Avg {analytics?.avg_retrieval_time_ms ?? 0} ms
              </p>
            </Card>
          </div>

          {analytics && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <Card
                title="Retrievals by AI Agent"
                description={`Processing success: ${analytics.processing_success_rate_pct}% · Empty/Failed: ${analytics.failed_or_empty_retrievals}`}
                className="lg:col-span-7"
              >
                {analytics.retrievals_by_agent.length === 0 ? (
                  <p className="text-sm text-[#A5AEC4] py-10 text-center">
                    No agent retrievals recorded yet.
                  </p>
                ) : (
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.retrievals_by_agent}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                        <XAxis dataKey="agent_name" stroke="#A5AEC4" fontSize={12} />
                        <YAxis stroke="#A5AEC4" fontSize={12} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: '#101526',
                            borderColor: 'rgba(255,255,255,0.15)',
                            color: '#F5F7FF',
                          }}
                        />
                        <Bar dataKey="count" fill="#00F5FF" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Card>

              <Card title="Most Frequently Retrieved" className="lg:col-span-5">
                {overview.most_retrieved_documents.length === 0 ? (
                  <p className="text-sm text-[#A5AEC4] py-8 text-center">
                    Upload documents and run agents to see top retrieved sources.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {overview.most_retrieved_documents.map((d) => (
                      <div
                        key={d.id}
                        className="flex items-center justify-between p-2.5 rounded-lg bg-[#080B14]/70 border border-white/10 text-xs"
                      >
                        <span className="font-medium text-[#F5F7FF] truncate pr-2">{d.title}</span>
                        <Badge variant="info" numeric>
                          {d.retrieval_count} hits
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: DOCUMENT LIBRARY & UPLOAD */}
      {activeTab === 'documents' && (
        <div className="space-y-6">
          <Card
            title="Upload Knowledge Documents"
            description="Supports PDF, DOCX, TXT, MD, HTML, CSS, JS, TS, JSX, TSX, PY, JSON, PNG, JPG, WEBP, SVG, and ZIP archives."
          >
            <form onSubmit={handleUploadDocuments} className="space-y-4">
              <div
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const dropped = Array.from(e.dataTransfer.files || []);
                  if (dropped.length) setSelectedFiles((prev) => [...prev, ...dropped]);
                }}
                className="border-2 border-dashed border-white/15 hover:border-[#00F5FF]/50 rounded-xl p-6 text-center bg-[#080B14]/60 transition-colors"
              >
                <Upload className="h-7 w-7 text-[#00F5FF] mx-auto mb-2" />
                <p className="text-sm text-[#F5F7FF]">
                  Drag &amp; drop files or ZIP archives here, or choose files below
                </p>
                <input
                  type="file"
                  multiple
                  onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
                  className="mt-3 text-xs text-[#A5AEC4]"
                />
                {selectedFiles.length > 0 && (
                  <p className="text-xs text-[#39FF88] mt-2 font-mono">
                    {selectedFiles.length} file(s) selected: {selectedFiles.map((f) => f.name).join(', ')}
                  </p>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <Input
                  label="Title (single file)"
                  value={uploadTitle}
                  onChange={(e) => setUploadTitle(e.target.value)}
                  placeholder="Optional custom title"
                />
                <div>
                  <label className="block text-sm font-medium text-[#A5AEC4] mb-1.5">Category</label>
                  <select
                    value={uploadCategoryId}
                    onChange={(e) => setUploadCategoryId(e.target.value)}
                    className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
                  >
                    <option value="">Auto / General</option>
                    {docCategories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <Input
                  label="Tags (comma-separated)"
                  value={uploadTags}
                  onChange={(e) => setUploadTags(e.target.value)}
                  placeholder="seo, tailwind, accessibility"
                />
              </div>
              <Textarea
                label="Description"
                rows={2}
                value={uploadDesc}
                onChange={(e) => setUploadDesc(e.target.value)}
                placeholder="Brief summary of what this resource teaches the agents..."
              />
              <div className="flex justify-end">
                <Button type="submit" isLoading={isUploading} leftIcon={<Upload className="h-4 w-4" />}>
                  Upload &amp; Index
                </Button>
              </div>
            </form>
          </Card>

          <Card padding="none">
            <div className="p-4 border-b border-white/10 grid grid-cols-1 md:grid-cols-4 gap-3">
              <Input
                placeholder="Search title or filename..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              <select
                value={filterCategory}
                onChange={(e) => setFilterCategory(e.target.value)}
                className="px-3 py-2 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
              >
                <option value="">All Categories</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <select
                value={filterStatus}
                onChange={(e) => setFilterStatus(e.target.value)}
                className="px-3 py-2 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
              >
                <option value="">All Statuses</option>
                <option value="indexed">Indexed</option>
                <option value="processing">Processing</option>
                <option value="failed">Failed</option>
              </select>
              <Input
                placeholder="File type (e.g. md, pdf)"
                value={filterType}
                onChange={(e) => setFilterType(e.target.value)}
              />
            </div>

            {documents.length === 0 ? (
              <p className="p-8 text-center text-sm text-[#A5AEC4]">No knowledge documents found.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-[#080B14]/70 border-b border-white/10 text-[#A5AEC4] uppercase">
                      <th className="py-3 px-3">Title</th>
                      <th className="py-3 px-3">Category</th>
                      <th className="py-3 px-3">Type</th>
                      <th className="py-3 px-3">Status</th>
                      <th className="py-3 px-3">Chunks</th>
                      <th className="py-3 px-3">Hits</th>
                      <th className="py-3 px-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/10">
                    {documents.map((doc) => (
                      <tr key={doc.id} className="hover:bg-white/[0.03]">
                        <td className="py-3 px-3 max-w-[220px]">
                          <p className="font-semibold text-[#F5F7FF] truncate">{doc.title}</p>
                          <p className="text-[11px] font-mono text-[#A5AEC4] truncate">
                            {doc.original_filename} · {formatDateTime(doc.created_at)}
                          </p>
                          {doc.processing_error && (
                            <p className="text-[11px] text-[#EF4444] truncate">{doc.processing_error}</p>
                          )}
                        </td>
                        <td className="py-3 px-3 text-[#CBD5E1]">{doc.category_name || 'General'}</td>
                        <td className="py-3 px-3 font-mono uppercase text-[#00F5FF]">{doc.file_type}</td>
                        <td className="py-3 px-3">
                          <Badge
                            variant={
                              doc.processing_status === 'indexed'
                                ? 'success'
                                : doc.processing_status === 'failed'
                                ? 'danger'
                                : 'warning'
                            }
                          >
                            {doc.processing_status}
                          </Badge>
                        </td>
                        <td className="py-3 px-3 font-mono">{doc.chunk_count}</td>
                        <td className="py-3 px-3 font-mono">{doc.retrieval_count}</td>
                        <td className="py-3 px-3 text-right">
                          <div className="inline-flex flex-wrap justify-end gap-1">
                            <Button size="sm" variant="ghost" onClick={() => handlePreview(doc)}>
                              <Eye className="h-3.5 w-3.5 text-[#00F5FF]" />
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => setEditDoc(doc)}>
                              <Edit3 className="h-3.5 w-3.5 text-[#A855F7]" />
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => handleReprocess(doc.id)}>
                              <RefreshCw className="h-3.5 w-3.5 text-[#39FF88]" />
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => setDeleteTarget(doc)}>
                              <Trash2 className="h-3.5 w-3.5 text-[#EF4444]" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 3: VISUAL REFERENCE LIBRARY */}
      {activeTab === 'visuals' && (
        <div className="space-y-6">
          <Card
            title="Add Visual Design Reference"
            description="Upload website screenshots or UI mockups with structured design tokens so agents can draw layout & color inspiration."
          >
            <form onSubmit={handleUploadVisual} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <Input
                  label="Reference Title"
                  required
                  value={visTitle}
                  onChange={(e) => setVisTitle(e.target.value)}
                  placeholder="e.g., Dark Neon SaaS Hero"
                />
                <div>
                  <label className="block text-sm font-medium text-[#A5AEC4] mb-1.5">Visual Category</label>
                  <select
                    value={visCatId}
                    onChange={(e) => setVisCatId(e.target.value)}
                    className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
                  >
                    <option value="">Select Visual Category</option>
                    {visualCategories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-[#A5AEC4] mb-1.5">
                    Image File (PNG/JPG/WEBP/SVG)
                  </label>
                  <input
                    type="file"
                    accept=".png,.jpg,.jpeg,.webp,.svg"
                    onChange={(e) => setVisFile(e.target.files?.[0] || null)}
                    className="text-xs text-[#A5AEC4] pt-2"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <Input
                  label="Design Style"
                  value={visStyle}
                  onChange={(e) => setVisStyle(e.target.value)}
                  placeholder="Glassmorphic Cyber Dark"
                />
                <Input
                  label="Color Palette"
                  value={visPalette}
                  onChange={(e) => setVisPalette(e.target.value)}
                  placeholder="#080B14, #2979FF, #00F5FF"
                />
                <Input
                  label="Typography"
                  value={visTypo}
                  onChange={(e) => setVisTypo(e.target.value)}
                  placeholder="Space Grotesk + Inter"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <Input
                  label="Layout Description"
                  value={visLayout}
                  onChange={(e) => setVisLayout(e.target.value)}
                  placeholder="Split hero + 3-column bento grid"
                />
                <Input
                  label="UI Components"
                  value={visComponents}
                  onChange={(e) => setVisComponents(e.target.value)}
                  placeholder="Pricing cards, FAQ accordion"
                />
                <Input
                  label="Animation & Usage Rights"
                  value={visAnimation}
                  onChange={(e) => setVisAnimation(e.target.value)}
                  placeholder="Subtle 3D tilt, internal inspiration"
                />
              </div>

              <Textarea
                label="Description"
                rows={2}
                value={visDesc}
                onChange={(e) => setVisDesc(e.target.value)}
                placeholder="Key spacing, contrast, and interaction observations..."
              />

              <div className="flex justify-end">
                <Button type="submit" isLoading={isUploading} leftIcon={<ImageIcon className="h-4 w-4" />}>
                  Save Visual Reference
                </Button>
              </div>
            </form>
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {visualDocs.length === 0 ? (
              <Card className="md:col-span-3 text-center py-8">
                <p className="text-sm text-[#A5AEC4]">No visual references uploaded yet.</p>
              </Card>
            ) : (
              visualDocs.map((v) => (
                <Card key={v.id} padding="md" className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-heading font-semibold text-sm text-[#F5F7FF]">{v.title}</h3>
                    <Badge variant="purple">{v.file_type.toUpperCase()}</Badge>
                  </div>
                  <p className="text-xs text-[#A5AEC4]">{v.description || 'Design reference'}</p>
                  {v.visual_metadata?.color_palette && (
                    <p className="text-[11px] font-mono text-[#00F5FF]">
                      Palette: {String(v.visual_metadata.color_palette)}
                    </p>
                  )}
                  <div className="flex items-center justify-between pt-2">
                    <Badge variant="info">{v.retrieval_count} hits</Badge>
                    <Button size="sm" variant="ghost" onClick={() => setDeleteTarget(v)}>
                      <Trash2 className="h-3.5 w-3.5 text-[#EF4444]" />
                    </Button>
                  </div>
                </Card>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 4: CATEGORIES */}
      {activeTab === 'categories' && (
        <div className="space-y-6">
          <Card title="Create Custom Category">
            <form onSubmit={handleCreateCategory} className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
              <Input
                label="Category Name"
                required
                value={newCatName}
                onChange={(e) => setNewCatName(e.target.value)}
                placeholder="e.g., WebGL Shaders"
              />
              <Input
                label="Description"
                value={newCatDesc}
                onChange={(e) => setNewCatDesc(e.target.value)}
                placeholder="Optional description"
              />
              <div>
                <label className="block text-sm font-medium text-[#A5AEC4] mb-1.5">Kind</label>
                <select
                  value={newCatKind}
                  onChange={(e) => setNewCatKind(e.target.value as 'document' | 'visual')}
                  className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
                >
                  <option value="document">Document</option>
                  <option value="visual">Visual Reference</option>
                </select>
              </div>
              <Button type="submit" leftIcon={<Plus className="h-4 w-4" />}>
                Add Category
              </Button>
            </form>
          </Card>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {categories.map((c) => (
              <Card key={c.id} padding="sm">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm text-[#F5F7FF]">{c.name}</span>
                  <Badge variant={c.kind === 'visual' ? 'purple' : 'info'}>{c.kind}</Badge>
                </div>
                <p className="text-xs text-[#A5AEC4] mt-1">{c.description}</p>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* TAB 5: RAG SEARCH TESTER */}
      {activeTab === 'search' && (
        <Card
          title="RAG Semantic & Hybrid Search Tester"
          description="Test what knowledge chunks the 5 AI agents will retrieve for any query."
        >
          <form onSubmit={handleRagSearch} className="flex flex-col sm:flex-row gap-3 mb-5">
            <input
              type="text"
              value={ragQuery}
              onChange={(e) => setRagQuery(e.target.value)}
              placeholder="e.g., responsive gym pricing cards with neon-green accents and JSON-LD"
              className="flex-1 rounded-xl bg-[#080B14]/80 border border-white/10 px-3.5 py-2.5 text-sm text-[#F5F7FF]"
            />
            <select
              value={ragCatSlug}
              onChange={(e) => setRagCatSlug(e.target.value)}
              className="px-3 py-2.5 text-sm border border-white/10 rounded-xl bg-[#080B14]/85 text-[#F5F7FF]"
            >
              <option value="">All Categories</option>
              {categories.map((c) => (
                <option key={c.id} value={c.slug}>
                  {c.name}
                </option>
              ))}
            </select>
            <Button type="submit" isLoading={isSearchingRag} leftIcon={<Search className="h-4 w-4" />}>
              Retrieve
            </Button>
          </form>

          {ragSource && (
            <div className="mb-3 flex items-center gap-2 text-xs text-[#A5AEC4]">
              {ragSource === 'knowledge_base' ? (
                <CheckCircle2 className="h-4 w-4 text-[#39FF88]" />
              ) : (
                <AlertTriangle className="h-4 w-4 text-[#F59E0B]" />
              )}
              Source: <span className="font-mono text-[#F5F7FF]">{ragSource}</span>
            </div>
          )}

          <div className="space-y-3">
            {ragResults.map((r, idx) => (
              <div
                key={idx}
                className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 space-y-1.5"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-[#00F5FF]">
                    {r.document_title} <span className="text-[#A5AEC4]">({r.category})</span>
                  </span>
                  <Badge variant="success" numeric>
                    score {r.relevance_score}
                  </Badge>
                </div>
                <p className="text-xs text-[#CBD5E1] whitespace-pre-wrap">{r.content}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Preview Modal */}
      <Modal
        isOpen={Boolean(previewDoc)}
        onClose={() => setPreviewDoc(null)}
        title={previewDoc?.title || 'Document Preview'}
      >
        <pre className="p-3 rounded-lg bg-[#080B14] border border-white/10 text-xs text-[#CBD5E1] max-h-96 overflow-auto whitespace-pre-wrap">
          {previewDoc?.text}
        </pre>
      </Modal>

      {/* Edit Metadata Modal */}
      <Modal
        isOpen={Boolean(editDoc)}
        onClose={() => setEditDoc(null)}
        title="Edit Document Metadata"
      >
        {editDoc && (
          <form onSubmit={handleSaveEdit} className="space-y-4">
            <Input
              label="Title"
              value={editDoc.title}
              onChange={(e) => setEditDoc({ ...editDoc, title: e.target.value })}
              required
            />
            <Input
              label="Version"
              value={editDoc.version}
              onChange={(e) => setEditDoc({ ...editDoc, version: e.target.value })}
            />
            <Textarea
              label="Description"
              rows={3}
              value={editDoc.description || ''}
              onChange={(e) => setEditDoc({ ...editDoc, description: e.target.value })}
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setEditDoc(null)}>
                Cancel
              </Button>
              <Button type="submit">Save Metadata</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete Knowledge Document"
      >
        <div className="space-y-4">
          <p className="text-sm text-[#CBD5E1]">
            Are you sure you want to permanently delete{' '}
            <span className="font-semibold text-[#F5F7FF]">{deleteTarget?.title}</span> and all its
            indexed chunks and embeddings?
          </p>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={handleDelete}>
              Delete Permanently
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
