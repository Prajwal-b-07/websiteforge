import axios, { type AxiosResponse } from 'axios';
import { getToken, removeToken } from './auth';
import type {
  User,
  Project,
  ProjectListResponse,
  AuditHistoryItem,
  BusinessBrief,
  BriefAnalysisResponse,
  Page,
  PageVersion,
  VersionCompareResponse,
  AnalysisReport,
  ApprovalResponse,
  ContentPlan,
  AuthToken,
  LoginRequest,
  RegisterRequest,
  PaginatedResponse,
  AdminStats,
  AdminUser,
  AdminUserDetail,
  AdminWebsite,
  AdminWebsiteDetail,
  AiMonitoringData,
  SeoGeoMonitoringData,
  PlatformTheme,
  SystemSettings,
  SystemHealth,
  AdminActivityLogItem,
  SupportTicket,
  ActiveThemeResponse,
  UsageSummary,
  AgentExecutionItem,
  AiEditMessageItem,
  AiEditResponse,
  QualityTestReport,
  AdminAgentsOverview,
  KnowledgeCategoryItem,
  KnowledgeDocumentItem,
  KnowledgeOverview,
  KnowledgeAnalytics,
} from '@/types';

const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000',
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor: attach JWT token
apiClient.interceptors.request.use(
  (config) => {
    const token = getToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor: handle 401
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      removeToken();
      if (typeof window !== 'undefined') {
        const path = window.location.pathname;
        const isAuthRoute =
          path.startsWith('/login') ||
          path.startsWith('/register') ||
          path.startsWith('/forgot-password') ||
          path.startsWith('/reset-password') ||
          path.startsWith('/admin/login');
        if (!isAuthRoute) {
          window.location.href = path.startsWith('/admin') ? '/admin/login' : '/login';
        }
      }
    }
    return Promise.reject(error);
  }
);

// Auth API
export const auth = {
  register: (data: RegisterRequest) =>
    apiClient.post<User | AuthToken>('/auth/register', data),
  login: (data: LoginRequest) =>
    apiClient.post<AuthToken>('/auth/login', data),
  adminLogin: (data: LoginRequest) =>
    apiClient.post<AuthToken>('/auth/admin/login', data),
  adminLogout: () =>
    apiClient.post<{ message: string }>('/auth/admin/logout').catch(() => undefined),
  logout: () =>
    apiClient.post('/auth/logout').catch(() => undefined),
  me: () =>
    apiClient.get<User>('/auth/me'),
  updateProfile: (data: { full_name?: string; email?: string }) =>
    apiClient.put<User>('/auth/me', data),
  changePassword: (data: { current_password: string; new_password: string }) =>
    apiClient.post<{ message: string }>('/auth/change-password', data),
  deleteAccount: () =>
    apiClient.delete('/auth/me'),
  forgotPassword: (email: string) =>
    apiClient.post<{ message: string; reset_token?: string; expires_in_minutes?: number }>(
      '/auth/forgot-password',
      { email }
    ),
  resetPassword: (data: { token: string; new_password: string }) =>
    apiClient.post<{ message: string }>('/auth/reset-password', data),
  updatePreferences: (preferences: Record<string, unknown>) =>
    apiClient.put<User>('/auth/preferences', { preferences }),
};

// Projects API
export const projects = {
  list: async () => {
    const res = await apiClient.get<ProjectListResponse | Project[]>('/projects');
    const items = Array.isArray(res.data) ? res.data : res.data.projects || [];
    return { ...res, data: items };
  },
  create: (data: { name: string; description?: string }) =>
    apiClient.post<Project>('/projects', data),
  get: (id: string) =>
    apiClient.get<Project>(`/projects/${id}`),
  update: (id: string, data: Partial<Project>) =>
    apiClient.put<Project>(`/projects/${id}`, data),
  delete: (id: string) =>
    apiClient.delete(`/projects/${id}`),
  publish: (id: string) =>
    apiClient.post<Project>(`/projects/${id}/publish`),
  getAuditHistory: (id: string) =>
    apiClient.get<AuditHistoryItem[]>(`/projects/${id}/audit`),
};

// Brief API
export const brief = {
  analyze: (projectId: string, data: Record<string, unknown>) =>
    apiClient.post<BriefAnalysisResponse>(`/projects/${projectId}/brief`, data),
  getByProject: (projectId: string) =>
    apiClient.get<BusinessBrief>(`/projects/${projectId}/brief`),
};

// Content Plan API
export const content = {
  generatePlan: (projectId: string) =>
    apiClient.post<ContentPlan>(`/projects/${projectId}/plan`),
  getPlan: (projectId: string) =>
    apiClient.get<ContentPlan>(`/projects/${projectId}/content/plan`),
};

// Website Generation API
export const generate = {
  generateWebsite: (projectId: string, prompt?: string) =>
    apiClient.post<{ status: string; message: string; project_id: string; job_id?: string }>(
      `/projects/${projectId}/generate`,
      prompt ? { prompt } : undefined
    ),
  resumeGeneration: (projectId: string) =>
    apiClient.post<{ status: string; message: string; job_id?: string }>(
      `/projects/${projectId}/generate/resume`
    ),
  getJobStatus: (jobId: string) =>
    apiClient.get<{
      status: string;
      stage?: string;
      progress_pct?: number;
      progress?: number;
      current_agent?: string | null;
      completed_tasks?: string[];
      pending_tasks?: string[];
      completion_status?: string | null;
      message?: string;
      error?: string | null;
      result?: Record<string, unknown> | null;
    }>(`/jobs/${jobId}`),
};

// Agentic AI, Usage & Testing API
export const agenticApi = {
  getMyUsage: () => apiClient.get<UsageSummary>('/usage/me'),
  listAgentExecutions: (limit = 10, workflowType?: string) =>
    apiClient.get<AgentExecutionItem[]>('/agent-executions', {
      params: workflowType ? { limit, workflow_type: workflowType } : { limit },
    }),
  listProjectExecutions: (projectId: string) =>
    apiClient.get<AgentExecutionItem[]>(`/projects/${projectId}/agent-executions`),
  getAiEditHistory: (projectId: string) =>
    apiClient.get<AiEditMessageItem[]>(`/projects/${projectId}/ai-edit/history`),
  aiEdit: (
    projectId: string,
    data: { instruction: string; target_slug?: string; run_playwright?: boolean }
  ) => apiClient.post<AiEditResponse>(`/projects/${projectId}/ai-edit`, data),
  undoAiEdit: (projectId: string, target_slug: string) =>
    apiClient.post<{ message: string; version_number: number; html_content: string; css_content: string }>(
      `/projects/${projectId}/ai-edit/undo`,
      { target_slug }
    ),
  runPlaywrightTest: (projectId: string) =>
    apiClient.post<QualityTestReport>(`/projects/${projectId}/test`),
  retryExecution: (executionId: string) =>
    apiClient.post<AgentExecutionItem>(`/agent-executions/${executionId}/retry`),
  cancelJob: (projectId: string, jobId: string) =>
    apiClient.post(`/projects/${projectId}/jobs/${jobId}/cancel`),
};

const DEFAULT_SLUGS = ['home', 'about', 'services', 'contact', 'faq'];

// Pages API
export const pages = {
  list: async (projectId: string) => {
    try {
      const res = await apiClient.get<Page[]>(`/projects/${projectId}/pages`);
      return res.data;
    } catch {
      const results = await Promise.allSettled(
        DEFAULT_SLUGS.map((slug) =>
          apiClient.get<Page>(`/projects/${projectId}/pages/${slug}`)
        )
      );
      return results
        .filter(
          (r): r is PromiseFulfilledResult<AxiosResponse<Page>> =>
            r.status === 'fulfilled'
        )
        .map((r) => r.value.data);
    }
  },
  get: (projectId: string, pageSlug: string) =>
    apiClient.get<Page>(`/projects/${projectId}/pages/${pageSlug}`),
  update: (projectId: string, pageSlug: string, data: Partial<Page> & { change_description?: string }) =>
    apiClient.put<Page>(`/projects/${projectId}/pages/${pageSlug}`, data),
  listVersions: (projectId: string, pageSlug: string) =>
    apiClient.get<PageVersion[]>(
      `/projects/${projectId}/pages/${pageSlug}/versions`
    ),
  compareVersions: (projectId: string, pageSlug: string, v1: number, v2: number) =>
    apiClient.get<VersionCompareResponse>(
      `/projects/${projectId}/pages/${pageSlug}/versions/compare`,
      { params: { v1, v2 } }
    ),
  restoreVersion: (projectId: string, pageSlug: string, versionId: string) =>
    apiClient.post<Page>(
      `/projects/${projectId}/pages/${pageSlug}/versions/${versionId}/restore`
    ),
};

// Analysis API
export const analysis = {
  analyze: (projectId: string, reportType: 'seo' | 'geo' | 'quality' = 'quality') =>
    apiClient.post<AnalysisReport>(`/projects/${projectId}/analysis/${reportType}`),
  getReport: async (projectId: string, reportType?: 'seo' | 'geo' | 'quality') => {
    if (reportType) {
      try {
        return await apiClient.get<AnalysisReport>(
          `/projects/${projectId}/analysis/${reportType}`
        );
      } catch {
        // Fallback to latest report from /reports
      }
    }
    const res = await apiClient.get<AnalysisReport | AnalysisReport[]>(
      `/projects/${projectId}/reports`
    );
    const report = Array.isArray(res.data) ? res.data[0] : res.data;
    return { ...res, data: report };
  },
  getAllReports: (projectId: string) =>
    apiClient.get<AnalysisReport[]>(`/projects/${projectId}/reports`),
};

// Issues API
export const issues = {
  approve: (issueId: string) =>
    apiClient.post<ApprovalResponse>(`/issues/${issueId}/approve`),
  reject: (issueId: string) =>
    apiClient.post<ApprovalResponse>(`/issues/${issueId}/reject`),
};

// Export API
export const exportApi = {
  downloadZip: (projectId: string) =>
    apiClient.get(`/projects/${projectId}/export`, {
      responseType: 'blob',
    }),
};

// Public Themes & Config API
export const themesApi = {
  getActive: () =>
    apiClient.get<ActiveThemeResponse>('/themes/active'),
};

// Support Tickets API
export const supportApi = {
  create: (data: {
    subject: string;
    message: string;
    category?: string;
    priority?: 'low' | 'medium' | 'high';
  }) => apiClient.post<SupportTicket>('/support', data),
  myTickets: () => apiClient.get<SupportTicket[]>('/support/my'),
};

// Admin Control Panel API
export const adminApi = {
  login: (data: LoginRequest) =>
    apiClient.post<AuthToken>('/admin/login', data),
  logout: () =>
    apiClient.post<{ message: string }>('/admin/logout').catch(() => undefined),
  getStats: () =>
    apiClient.get<AdminStats>('/admin/stats'),
  getUsers: (params?: {
    page?: number;
    limit?: number;
    search?: string;
    role?: string;
    is_active?: boolean;
  }) => apiClient.get<PaginatedResponse<AdminUser>>('/admin/users', { params }),
  getUser: (userId: string) =>
    apiClient.get<AdminUserDetail>(`/admin/users/${userId}`),
  updateUser: (userId: string, data: { is_active?: boolean; role?: 'USER' | 'ADMIN' }) =>
    apiClient.patch<AdminUser>(`/admin/users/${userId}`, data),
  deleteUser: (userId: string) =>
    apiClient.delete(`/admin/users/${userId}`),
  getWebsites: (params?: {
    page?: number;
    limit?: number;
    search?: string;
    status?: string;
    archived?: boolean;
  }) => apiClient.get<PaginatedResponse<AdminWebsite>>('/admin/websites', { params }),
  getWebsite: (projectId: string) =>
    apiClient.get<AdminWebsiteDetail>(`/admin/websites/${projectId}`),
  updateWebsite: (projectId: string, data: { is_archived?: boolean; status?: string }) =>
    apiClient.patch<AdminWebsite>(`/admin/websites/${projectId}`, data),
  deleteWebsite: (projectId: string) =>
    apiClient.delete(`/admin/websites/${projectId}`),
  getAiMonitoring: () =>
    apiClient.get<AiMonitoringData>('/admin/ai-monitoring'),
  getSeoGeoMonitoring: (params?: {
    date_from?: string;
    date_to?: string;
    user_id?: string;
  }) => apiClient.get<SeoGeoMonitoringData>('/admin/seo-geo-monitoring', { params }),
  getThemes: () =>
    apiClient.get<PlatformTheme[]>('/admin/themes'),
  createTheme: (data: {
    name: string;
    description?: string;
    palette: Record<string, unknown>;
    fonts?: Record<string, string>;
  }) => apiClient.post<PlatformTheme>('/admin/themes', data),
  updateTheme: (
    themeId: string,
    data: {
      name?: string;
      description?: string;
      palette?: Record<string, unknown>;
      fonts?: Record<string, string>;
    }
  ) => apiClient.put<PlatformTheme>(`/admin/themes/${themeId}`, data),
  deleteTheme: (themeId: string) =>
    apiClient.delete(`/admin/themes/${themeId}`),
  setDefaultTheme: (themeId: string) =>
    apiClient.post<PlatformTheme>(`/admin/themes/${themeId}/default`),
  getSettings: () =>
    apiClient.get<SystemSettings>('/admin/settings'),
  updateSettings: (data: Partial<SystemSettings>) =>
    apiClient.put<SystemSettings>('/admin/settings', data),
  getSystemHealth: () =>
    apiClient.get<SystemHealth>('/admin/system-health'),
  getAuditLogs: (params?: {
    page?: number;
    limit?: number;
    action?: string;
    status?: string;
  }) => apiClient.get<PaginatedResponse<AdminActivityLogItem>>('/admin/audit-logs', { params }),
  getSupportTickets: (params?: {
    page?: number;
    limit?: number;
    search?: string;
    status?: string;
  }) => apiClient.get<PaginatedResponse<SupportTicket>>('/admin/support', { params }),
  updateSupportTicket: (
    ticketId: string,
    data: {
      status?: 'open' | 'in_progress' | 'resolved' | 'closed';
      priority?: 'low' | 'medium' | 'high';
      admin_notes?: string;
      assigned_admin_id?: string | null;
    }
  ) => apiClient.patch<SupportTicket>(`/admin/support/${ticketId}`, data),
  getAgents: () => apiClient.get<AdminAgentsOverview>('/admin/agents'),
  updateAgentConfigs: (configs: Record<string, boolean>) =>
    apiClient.patch<{ agent_configs: Record<string, boolean> }>('/admin/agents/config', configs),
  runEvaluations: () =>
    apiClient.post<{ cases_evaluated: number; results: Array<Record<string, unknown>> }>('/admin/evaluations/run'),
  getAiProviders: () =>
    apiClient.get<Record<string, unknown>>('/admin/ai-providers'),
  updateAiProviders: (data: Record<string, unknown>) =>
    apiClient.put<{ config: Record<string, unknown> }>('/admin/ai-providers', data),
  testAiProviders: () =>
    apiClient.post<Record<string, unknown>>('/admin/ai-providers/test'),
};

// Admin Shared Knowledge Base API
export const knowledgeApi = {
  getOverview: () => apiClient.get<KnowledgeOverview>('/admin/knowledge/overview'),
  getAnalytics: (days = 30) =>
    apiClient.get<KnowledgeAnalytics>('/admin/knowledge/analytics', { params: { days } }),
  listCategories: (kind?: string) =>
    apiClient.get<KnowledgeCategoryItem[]>('/admin/knowledge/categories', { params: kind ? { kind } : undefined }),
  createCategory: (data: { name: string; description?: string; kind?: string }) =>
    apiClient.post<KnowledgeCategoryItem>('/admin/knowledge/categories', data),
  listDocuments: (params?: {
    search?: string;
    category_id?: string;
    file_type?: string;
    processing_status?: string;
    is_visual_reference?: boolean;
    page?: number;
    limit?: number;
  }) => apiClient.get<{ items: KnowledgeDocumentItem[]; total: number }>('/admin/knowledge/documents', { params }),
  uploadDocuments: (formData: FormData) =>
    apiClient.post<{ uploaded: number; documents: KnowledgeDocumentItem[] }>(
      '/admin/knowledge/documents/upload',
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    ),
  uploadVisualReference: (formData: FormData) =>
    apiClient.post<KnowledgeDocumentItem>('/admin/knowledge/visual-references', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }),
  previewDocument: (docId: string) =>
    apiClient.get<{ id: string; title: string; file_type: string; preview_text: string }>(
      `/admin/knowledge/documents/${docId}/preview`
    ),
  updateDocument: (docId: string, data: Partial<KnowledgeDocumentItem>) =>
    apiClient.patch<KnowledgeDocumentItem>(`/admin/knowledge/documents/${docId}`, data),
  reprocessDocument: (docId: string) =>
    apiClient.post<KnowledgeDocumentItem>(`/admin/knowledge/documents/${docId}/reprocess`),
  deleteDocument: (docId: string) =>
    apiClient.delete(`/admin/knowledge/documents/${docId}`),
  search: (data: { query: string; category_slug?: string; top_k?: number; min_score?: number }) =>
    apiClient.post<{
      source: string;
      context_text: string;
      items: Array<{
        document_id: string;
        document_title: string;
        chunk_id: string;
        heading?: string | null;
        page_number?: number | null;
        category: string;
        relevance_score: number;
        content: string;
      }>;
    }>('/admin/knowledge/search', data),
};

// Admin AI Infrastructure (Multi-Key Manager, Budget Controller, Failover, Analytics)
export const aiInfraApi = {
  getOverview: () => apiClient.get<Record<string, unknown>>('/admin/ai-infrastructure/overview'),
  listKeys: () => apiClient.get<{ items: Array<Record<string, unknown>> }>('/admin/ai-infrastructure/keys'),
  addKey: (data: {
    label: string;
    api_key: string;
    project_identifier: string;
    project_display_name?: string;
    priority?: number;
    preferred_model?: string;
    is_enabled?: boolean;
  }) => apiClient.post<Record<string, unknown>>('/admin/ai-infrastructure/keys', data),
  updateKey: (keyId: string, data: { label?: string; priority?: number; preferred_model?: string; is_enabled?: boolean }) =>
    apiClient.patch<Record<string, unknown>>(`/admin/ai-infrastructure/keys/${keyId}`, data),
  deleteKey: (keyId: string) => apiClient.delete(`/admin/ai-infrastructure/keys/${keyId}`),
  testKey: (keyId: string) => apiClient.post<{ ok: boolean; status: string; message: string }>(`/admin/ai-infrastructure/keys/${keyId}/test`),
  rotateMasterKeys: () => apiClient.post<{ rotated_count: number }>('/admin/ai-infrastructure/keys/rotate-master'),
  listProjects: () => apiClient.get<{ items: Array<Record<string, unknown>> }>('/admin/ai-infrastructure/projects'),
  updateProject: (projectId: string, data: { is_enabled?: boolean; priority?: number; preferred_model?: string }) =>
    apiClient.patch<Record<string, unknown>>(`/admin/ai-infrastructure/projects/${projectId}`, data),
  resetProjectCooldown: (projectId: string) =>
    apiClient.post<Record<string, unknown>>(`/admin/ai-infrastructure/projects/${projectId}/reset-cooldown`),
  getBudget: () => apiClient.get<Record<string, unknown>>('/admin/ai-infrastructure/budget'),
  updateBudget: (data: Record<string, unknown>) => apiClient.put<Record<string, unknown>>('/admin/ai-infrastructure/budget', data),
  getAnalytics: (period: 'daily' | 'weekly' | 'monthly' = 'weekly') =>
    apiClient.get<Record<string, unknown>>('/admin/ai-infrastructure/analytics', { params: { period } }),
  exportAnalyticsCsv: (period: 'daily' | 'weekly' | 'monthly' = 'monthly') =>
    apiClient.get<Blob>('/admin/ai-infrastructure/analytics/export', { params: { period }, responseType: 'blob' }),
  listFailoverEvents: (limit = 50) =>
    apiClient.get<{ items: Array<Record<string, unknown>> }>('/admin/ai-infrastructure/failover-events', { params: { limit } }),
};

export default apiClient;
