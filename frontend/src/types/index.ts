// Core entity types
export interface User {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
  is_active: boolean;
  role?: 'USER' | 'ADMIN';
  last_login_at?: string | null;
  preferences?: Record<string, unknown> | null;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  description?: string;
  status: 'draft' | 'active' | 'published';
  is_archived?: boolean;
  created_at: string;
  updated_at: string;
  seo_score?: number;
  geo_score?: number;
}

export interface ProjectListResponse {
  projects: Project[];
  total: number;
}

export interface AuditHistoryItem {
  id: string;
  project_id: string;
  user_id?: string | null;
  action: string;
  entity_type: string;
  entity_id?: string | null;
  old_value?: Record<string, unknown> | null;
  new_value?: Record<string, unknown> | null;
  created_at: string;
}

export interface BusinessBrief {
  id?: string;
  project_id?: string;
  business_name: string;
  niche: string;
  target_audience: string;
  location: string;
  services: string[];
  brand_tone: 'professional' | 'friendly' | 'casual' | 'luxury' | 'technical' | string;
  goals: string[];
  raw_input?: string;
  structured_data?: Record<string, unknown>;
  follow_up_questions?: string[];
  created_at?: string;
}

export interface BriefAnalysisResponse {
  status: 'complete' | 'incomplete';
  brief?: BusinessBrief;
  follow_up_questions?: string[];
  missing_fields?: string[];
}

export interface Page {
  id: string;
  project_id: string;
  slug: string;
  title: string;
  html_content: string;
  css_content?: string;
  meta_title: string;
  meta_description: string;
  keywords: string[];
  structured_data_json?: string;
  version_number: number;
  created_at: string;
  updated_at: string;
}

export interface PageVersion {
  id: string;
  page_id: string;
  version_number: number;
  html_content: string;
  css_content?: string;
  meta_title: string;
  meta_description: string;
  change_description?: string;
  created_by?: string;
  created_at: string;
}

export interface Issue {
  id: string;
  report_id: string;
  page_slug: string;
  rule_id: string;
  description: string;
  severity: 'high' | 'medium' | 'low';
  why_it_matters?: string;
  recommended_fix?: string;
  suggested_correction?: string;
  status: 'pending' | 'approved' | 'rejected';
  created_at: string;
}

export interface AnalysisReport {
  id: string;
  project_id: string;
  report_type: 'seo' | 'geo' | 'quality';
  seo_score?: number;
  geo_score?: number;
  quality_score?: number;
  total_issues: number;
  high_priority: number;
  medium_priority: number;
  low_priority: number;
  issues: Issue[];
  created_at: string;
}

export interface VersionCompareResponse {
  page_slug: string;
  v1: { version_number: number; meta_title?: string; meta_description?: string };
  v2: { version_number: number; meta_title?: string; meta_description?: string };
  html_diff: string;
  has_changes: boolean;
}

export interface ApprovalResponse {
  issue_id: string;
  status: string;
  message: string;
  page_version?: number;
}

export interface FAQItem {
  question: string;
  answer: string;
}

export interface PagePlan {
  slug: string;
  title: string;
  sections: string[];
  headings?: string[];
  primary_question: string;
  keywords: string[];
  faq_items?: FAQItem[];
}

export interface ContentPlan {
  id?: string;
  project_id?: string;
  pages: PagePlan[];
  total_pages?: number;
  created_at?: string;
}

// API response types
export interface ApiResponse<T> {
  data: T;
  message?: string;
  success: boolean;
}

export interface AuthToken {
  access_token: string;
  token_type: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  limit?: number;
  per_page?: number;
  pages: number;
}

// Admin, Telemetry, Theme & Support Types
export interface TimeSeriesBucket {
  date: string;
  registrations: number;
  websites: number;
  analyses: number;
  ai_requests: number;
}

export interface AdminActivityLogItem {
  id: string;
  admin_id?: string | null;
  admin_email?: string | null;
  action: string;
  target_type: string;
  target_id?: string | null;
  details?: Record<string, unknown> | null;
  status: 'success' | 'failure' | string;
  ip_address?: string | null;
  created_at: string;
}

export interface AdminStats {
  total_users: number;
  active_users: number;
  total_projects: number;
  published_projects: number;
  archived_projects: number;
  total_pages: number;
  total_analyses: number;
  total_ai_requests: number;
  failed_ai_requests: number;
  open_support_tickets: number;
  avg_seo_score: number;
  avg_geo_score: number;
  avg_quality_score: number;
  timeseries_14d: TimeSeriesBucket[];
  recent_registrations: AdminUser[];
  recent_activity: AdminActivityLogItem[];
}

export interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  role: 'USER' | 'ADMIN';
  is_active: boolean;
  failed_login_attempts?: number;
  locked_until?: string | null;
  last_login_at?: string | null;
  projects_count?: number;
  created_at: string;
}

export interface AdminUserDetail {
  user: AdminUser;
  projects: Project[];
  analysis_reports: AnalysisReport[];
}

export interface AdminWebsite {
  id: string;
  name: string;
  description?: string | null;
  status: 'draft' | 'active' | 'published';
  is_archived: boolean;
  owner_id: string;
  owner_email?: string | null;
  pages_count?: number;
  seo_score?: number | null;
  geo_score?: number | null;
  created_at: string;
  updated_at: string;
}

export interface AdminWebsiteDetail {
  website: AdminWebsite;
  pages: Array<{
    id: string;
    slug: string;
    title: string;
    meta_title?: string | null;
    version_number: number;
    updated_at: string;
    html_content?: string | null;
  }>;
  versions_count: number;
}

export interface AiOperationStat {
  operation: string;
  total: number;
  success: number;
  failed: number;
  avg_response_time_ms: number;
}

export interface AiTelemetryErrorItem {
  id: string;
  operation: string;
  model: string;
  response_time_ms?: number | null;
  error_message?: string | null;
  created_at: string;
}

export interface AiMonitoringData {
  total_requests: number;
  success_count: number;
  failed_count: number;
  error_rate_pct: number;
  avg_response_time_ms: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  by_operation: AiOperationStat[];
  recent_errors: AiTelemetryErrorItem[];
  limits: {
    ai_model: string;
    api_rate_limit_per_hour: number;
    ai_alert_threshold_pct: number;
    alert_triggered: boolean;
  };
}

export interface RuleFailureStat {
  rule_id: string;
  count: number;
}

export interface SeoGeoMonitoringData {
  total_analyses: number;
  seo_analyses: number;
  geo_analyses: number;
  quality_analyses: number;
  avg_seo_score: number;
  avg_geo_score: number;
  avg_quality_score: number;
  top_failing_seo_rules: RuleFailureStat[];
  top_failing_geo_rules: RuleFailureStat[];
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

export interface ThemePalette {
  bg_main?: string;
  bg_secondary?: string;
  bg_card?: string;
  primary: string;
  secondary?: string;
  electric?: string;
  accent: string;
  glow_intensity?: number;
}

export interface PlatformTheme {
  id: string;
  name: string;
  description?: string | null;
  palette: ThemePalette;
  fonts?: {
    heading?: string;
    body?: string;
    sans?: string;
    mono?: string;
  } | null;
  is_default: boolean;
  is_system: boolean;
  created_by?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SystemSettings {
  id?: number;
  app_name: string;
  maintenance_mode: boolean;
  registration_enabled: boolean;
  ai_model: string;
  api_rate_limit_per_hour: number;
  max_projects_per_user: number;
  max_upload_mb: number;
  default_theme_id?: string | null;
  default_typography?: Record<string, string> | null;
  ai_alert_threshold_pct: number;
  daily_generation_limit?: number;
  daily_edit_limit?: number;
  agent_configs?: Record<string, boolean> | null;
  updated_at?: string;
}

export interface UsageSummary {
  usage_date_ist: string;
  reset_at_ist: string;
  generations_used: number;
  daily_generation_limit: number;
  generations_remaining: number;
  edits_used: number;
  daily_edit_limit: number;
  edits_remaining: number;
}

export type AgentLifecycleStatus =
  | 'idle'
  | 'waiting'
  | 'running'
  | 'completed'
  | 'failed'
  | 'skipped';

export interface AgentSummaryItem {
  agent_name: string;
  label: string;
  status: AgentLifecycleStatus;
  step_order?: number | null;
  duration_ms: number;
  retry_count: number;
  output_summary?: string | null;
  error_message?: string | null;
  error_details?: QualityTestIssueItem[];
  timestamp?: string | null;
}

export interface AgentExecutionStepItem {
  agent_name: string;
  step_order: number;
  status: string;
  input_summary?: string | null;
  output_summary?: string | null;
  error_message?: string | null;
  duration_ms: number;
  retry_count: number;
  created_at?: string | null;
}

export interface AgentExecutionItem {
  id: string;
  project_id?: string | null;
  project_name?: string | null;
  workflow_type: string;
  status: string;
  completion_status?: string | null;
  current_agent?: string | null;
  progress_pct?: number;
  duration_ms?: number;
  retry_available?: boolean;
  retry_mode?: 'retry_tester' | 'resume_generation' | null;
  input_prompt?: string | null;
  result_summary?: Record<string, unknown> | null;
  error_message?: string | null;
  started_at: string;
  completed_at?: string | null;
  agents_summary?: AgentSummaryItem[];
  steps: AgentExecutionStepItem[];
}

export interface AiEditMessageItem {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  target_slug?: string | null;
  modified_components: string[];
  version_created?: number | null;
  status: string;
  created_at: string;
}

export interface QualityTestIssueItem {
  page_slug: string;
  category: string;
  severity: string;
  viewport: string;
  description: string;
  recommended_fix: string;
}

export interface QualityTestReport {
  actually_executed: boolean;
  passed: boolean;
  pages_tested: number;
  total_issues: number;
  high_issues: number;
  issues: QualityTestIssueItem[];
}

export interface AiEditResponse {
  message: string;
  target_slug: string;
  version_number: number;
  modified_components: string[];
  html_content: string;
  css_content: string;
  meta_title?: string | null;
  meta_description?: string | null;
  test_report?: QualityTestReport | null;
}

export interface AdminAgentsOverview {
  agent_configs: Record<string, boolean>;
  daily_generation_limit: number;
  daily_edit_limit: number;
  total_executions: number;
  failed_executions: number;
  total_generations_recorded: number;
  total_edits_recorded: number;
  per_agent_stats: Array<{
    agent_name: string;
    total_runs: number;
    avg_duration_ms: number;
  }>;
  recent_executions: Array<{
    id: string;
    project_id?: string | null;
    user_id?: string | null;
    workflow_type: string;
    status: string;
    current_agent?: string | null;
    input_prompt?: string | null;
    error_message?: string | null;
    created_at: string;
  }>;
  evaluations: Array<{
    id: string;
    category: string;
    success: boolean;
    code_valid: boolean;
    responsive_ok: boolean;
    seo_score?: number | null;
    geo_score?: number | null;
    test_passed: boolean;
    edit_accuracy_score?: number | null;
    duration_ms: number;
    created_at: string;
  }>;
}

export interface KnowledgeCategoryItem {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  kind: 'document' | 'visual';
  is_system: boolean;
}

export interface KnowledgeDocumentItem {
  id: string;
  title: string;
  description?: string | null;
  category_id?: string | null;
  category_name?: string | null;
  tags: string[];
  file_type: string;
  original_filename: string;
  file_size_bytes: number;
  source?: string | null;
  version: string;
  visibility: string;
  is_visual_reference: boolean;
  visual_metadata: Record<string, string | null | undefined>;
  extracted_text_preview?: string | null;
  processing_status: 'pending' | 'processing' | 'indexed' | 'failed';
  processing_error?: string | null;
  chunk_count: number;
  retrieval_count: number;
  last_retrieved_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeOverview {
  total_documents: number;
  indexed_documents: number;
  failed_documents: number;
  processing_documents: number;
  total_chunks: number;
  total_vectors: number;
  total_visual_references: number;
  total_retrievals: number;
  most_retrieved_documents: KnowledgeDocumentItem[];
  latest_documents: KnowledgeDocumentItem[];
}

export interface KnowledgeAnalytics {
  days: number;
  processing_success_rate_pct: number;
  avg_retrieval_time_ms: number;
  failed_or_empty_retrievals: number;
  retrievals_by_agent: Array<{ agent_name: string; count: number; avg_ms: number }>;
  never_retrieved_documents: KnowledgeDocumentItem[];
  top_visual_references: KnowledgeDocumentItem[];
  recent_retrieval_logs: Array<{
    id: string;
    agent_name: string;
    query_text: string;
    category_filter?: string | null;
    document_id?: string | null;
    relevance_score: number;
    retrieval_time_ms: number;
    status: string;
    created_at: string;
  }>;
}

export interface SystemHealth {
  status: string;
  db_connected: boolean;
  db_latency_ms?: number | null;
  gemini_key_configured: boolean;
  debug_mode: boolean;
  app_version: string;
  maintenance_mode?: boolean;
  registration_enabled?: boolean;
}

export interface SupportTicket {
  id: string;
  user_id: string;
  user_email?: string | null;
  subject: string;
  message: string;
  category: string;
  priority: 'low' | 'medium' | 'high';
  status: 'open' | 'in_progress' | 'resolved' | 'closed';
  admin_notes?: string | null;
  assigned_admin_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PublicConfig {
  app_name: string;
  maintenance_mode: boolean;
  registration_enabled: boolean;
}

export interface ActiveThemeResponse {
  default_theme?: PlatformTheme | null;
  presets: PlatformTheme[];
  public_config: PublicConfig;
}
