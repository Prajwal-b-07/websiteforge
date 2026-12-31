'use client';

import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import Link from 'next/link';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import toast from 'react-hot-toast';
import {
  Map,
  Sparkles,
  Rocket,
  Layers,
  HelpCircle,
  Hash,
  ArrowRight,
  AlertCircle,
  CheckCircle2,
  PenSquare,
  Search,
  Bot,
  Cpu,
  Globe,
  Target,
  Users,
  Wrench,
} from 'lucide-react';
import { content as contentApi, generate as generateApi, agenticApi } from '@/lib/api';
import { useProject } from '@/hooks/useProject';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Progress } from '@/components/ui/Progress';
import { Skeleton, SkeletonCard } from '@/components/ui/Skeleton';
import { DeviceToggle, type DeviceType } from '@/components/editor/DeviceToggle';
import { WebsitePreview } from '@/components/editor/WebsitePreview';
import { cn } from '@/lib/utils';
import type { ContentPlan } from '@/types';

const PLAN_STEPS = [
  'Analyzing business brief',
  'Structuring multi-page sitemap',
  'Mapping keywords & FAQ intents',
];

const SITE_STEPS = [
  'Preparing content architecture',
  'Composing semantic HTML & CSS',
  'Embedding JSON-LD & SEO signals',
  'Finalizing responsive pages',
];

export default function ContentPlanPage() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const projectId = params.id as string;
  const queryJobId = searchParams.get('job_id');

  const { project, brief, pages: generatedPages, isLoading, refetch } = useProject(projectId);
  const [plan, setPlan] = useState<ContentPlan | null>(null);
  const [isGeneratingPlan, setIsGeneratingPlan] = useState(false);
  const [isGeneratingSite, setIsGeneratingSite] = useState(false);
  const [generationProgress, setGenerationProgress] = useState(0);
  const [generationStage, setGenerationStage] = useState('');
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [jobOutcome, setJobOutcome] = useState<'idle' | 'running' | 'completed' | 'partially_complete' | 'failed' | 'cancelled' | 'still_running'>('idle');
  const [jobError, setJobError] = useState<string | null>(null);
  const [completedTasks, setCompletedTasks] = useState<string[]>([]);
  const [pendingTasks, setPendingTasks] = useState<string[]>([]);
  const pollCancelledRef = useRef(false);

  const [previewSlug, setPreviewSlug] = useState('home');
  const [previewDevice, setPreviewDevice] = useState<DeviceType>('desktop');

  useEffect(() => {
    if (generatedPages.length > 0 && !generatedPages.some((p) => p.slug === previewSlug)) {
      setPreviewSlug(generatedPages[0].slug);
    }
  }, [generatedPages, previewSlug]);

  const activePreviewPage = useMemo(
    () => generatedPages.find((p) => p.slug === previewSlug) || generatedPages[0] || null,
    [generatedPages, previewSlug]
  );

  useEffect(() => {
    contentApi
      .getPlan(projectId)
      .then((res) => {
        setPlan(res.data);
        if (typeof window !== 'undefined') {
          localStorage.setItem(`wf_plan_${projectId}`, JSON.stringify(res.data));
        }
      })
      .catch(() => {
        if (typeof window !== 'undefined') {
          const cached = localStorage.getItem(`wf_plan_${projectId}`);
          if (cached) {
            try {
              setPlan(JSON.parse(cached));
            } catch {
              // ignore
            }
          }
        }
      });
  }, [projectId]);

  useEffect(() => {
    if (!isGeneratingPlan) return;
    setGenerationProgress(22);
    setGenerationStage(PLAN_STEPS[0]);
    const t1 = setTimeout(() => {
      setGenerationProgress(58);
      setGenerationStage(PLAN_STEPS[1]);
    }, 900);
    const t2 = setTimeout(() => {
      setGenerationProgress(86);
      setGenerationStage(PLAN_STEPS[2]);
    }, 2000);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [isGeneratingPlan]);

  const handleGeneratePlan = async () => {
    setIsGeneratingPlan(true);
    try {
      const res = await contentApi.generatePlan(projectId);
      setGenerationProgress(100);
      setPlan(res.data);
      if (typeof window !== 'undefined') {
        localStorage.setItem(`wf_plan_${projectId}`, JSON.stringify(res.data));
      }
      toast.success('Content plan generated!');
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to generate content plan. Submit a business brief first.';
      toast.error(msg);
    } finally {
      setIsGeneratingPlan(false);
    }
  };

  const pollJobUntilTerminal = useCallback(
    async (jobId: string) => {
      pollCancelledRef.current = false;
      setActiveJobId(jobId);
      setIsGeneratingSite(true);
      setJobOutcome('running');
      setJobError(null);

      // Poll up to 150 times at 2s intervals (5 minutes) — never navigates prematurely on timeout
      const MAX_POLLS = 150;
      for (let i = 0; i < MAX_POLLS; i++) {
        if (pollCancelledRef.current) return;
        try {
          const jobRes = await generateApi.getJobStatus(jobId);
          const job = jobRes.data;
          if (typeof job.progress_pct === 'number') {
            setGenerationProgress(job.progress_pct);
          }
          if (job.message) {
            setGenerationStage(job.message);
          }
          if (Array.isArray(job.completed_tasks)) setCompletedTasks(job.completed_tasks);
          if (Array.isArray(job.pending_tasks)) setPendingTasks(job.pending_tasks);

          if (job.status === 'failed') {
            setIsGeneratingSite(false);
            setJobOutcome('failed');
            setJobError(job.error || job.message || 'Website generation failed.');
            toast.error(job.error || job.message || 'Website generation failed.');
            return;
          }
          if (job.status === 'cancelled') {
            setIsGeneratingSite(false);
            setJobOutcome('cancelled');
            setJobError('Generation job was cancelled.');
            toast.error('Generation job cancelled.');
            return;
          }
          if (job.status === 'completed') {
            setGenerationProgress(100);
            setIsGeneratingSite(false);
            const cStatus = job.completion_status || 'completed';
            await refetch();
            if (cStatus === 'partially_complete') {
              setJobOutcome('partially_complete');
              toast('Website built with partial QA warnings. Review before publishing.', { icon: '⚠️' });
            } else {
              setJobOutcome('completed');
              toast.success('Website generated and verified!');
              router.push(`/projects/${projectId}/editor`);
            }
            return;
          }
        } catch {
          // Transient poll network error: keep waiting rather than falsely navigating
        }
        await new Promise((r) => setTimeout(r, 2000));
      }

      // If still running after 5 minutes, do NOT prematurely navigate to editor
      setIsGeneratingSite(false);
      setJobOutcome('still_running');
      toast('Generation is still running in the background. Click Refresh Status to check progress.', { icon: '⏳' });
    },
    [projectId, refetch, router]
  );

  useEffect(() => {
    if (queryJobId && !activeJobId) {
      pollJobUntilTerminal(queryJobId);
    }
    return () => {
      pollCancelledRef.current = true;
    };
  }, [queryJobId, activeJobId, pollJobUntilTerminal]);

  const handleGenerateWebsite = async () => {
    setIsGeneratingSite(true);
    setGenerationProgress(5);
    setGenerationStage('Queuing autonomous multi-agent generation...');
    setJobOutcome('running');
    setJobError(null);
    try {
      const genRes = await generateApi.generateWebsite(projectId);
      const jobId = genRes.data.job_id;
      if (!jobId) {
        setIsGeneratingSite(false);
        setJobOutcome('failed');
        setJobError('Backend did not return a job ID.');
        toast.error('Backend did not return a job ID.');
        return;
      }
      toast.success('Website generation started!');
      await pollJobUntilTerminal(jobId);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Website generation failed to start.';
      setIsGeneratingSite(false);
      setJobOutcome('failed');
      setJobError(msg);
      toast.error(msg);
    }
  };

  const handleResumeJob = async () => {
    try {
      const res = await generateApi.resumeGeneration(projectId);
      if (res.data.job_id) {
        toast.success('Resuming from saved checkpoint...');
        await pollJobUntilTerminal(res.data.job_id);
      }
    } catch {
      toast.error('Failed to resume generation.');
    }
  };

  const handleCancelJob = async () => {
    if (!activeJobId) return;
    pollCancelledRef.current = true;
    try {
      await agenticApi.cancelJob(projectId, activeJobId);
      setIsGeneratingSite(false);
      setJobOutcome('cancelled');
      toast.success('Generation cancelled.');
    } catch {
      toast.error('Failed to cancel generation.');
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-6 animate-fade-in">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-2">
            <Skeleton className="h-8 w-72" />
            <Skeleton className="h-4 w-96 max-w-full" />
          </div>
          <div className="flex gap-2">
            <Skeleton className="h-10 w-40 rounded-lg" />
            <Skeleton className="h-10 w-40 rounded-lg" />
          </div>
        </div>
        <SkeletonCard className="h-40" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {Array.from({ length: 3 }).map((_, i) => (
            <SkeletonCard key={i} className="h-64" />
          ))}
        </div>
      </div>
    );
  }

  const activeSteps = isGeneratingSite ? SITE_STEPS : PLAN_STEPS;
  const currentStepIndex = isGeneratingSite
    ? generationProgress >= 85
      ? 3
      : generationProgress >= 60
      ? 2
      : generationProgress >= 35
      ? 1
      : 0
    : generationProgress >= 80
    ? 2
    : generationProgress >= 50
    ? 1
    : 0;

  return (
    <div className="space-y-6 page-enter">
      {/* Studio Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF] tracking-tight">
              AI Website Studio {project ? <span className="text-[#00F5FF]">· {project.name}</span> : ''}
            </h1>
            {generatedPages.length > 0 && (
              <Badge variant="success" dot numeric>
                {generatedPages.length} Pages Built
              </Badge>
            )}
          </div>
          <p className="text-sm sm:text-base text-[#A5AEC4]">
            Configure your brief context, architect the AI sitemap, and synthesize responsive semantic pages.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant={plan ? 'secondary' : 'primary'}
            size="md"
            onClick={handleGeneratePlan}
            isLoading={isGeneratingPlan}
            disabled={isGeneratingSite}
            leftIcon={<Sparkles className="h-4 w-4" />}
          >
            {plan ? 'Regenerate Plan' : 'Generate Plan'}
          </Button>
          {plan && plan.pages && plan.pages.length > 0 && (
            <Button
              variant="primary"
              size="md"
              onClick={handleGenerateWebsite}
              isLoading={isGeneratingSite}
              disabled={isGeneratingPlan}
              leftIcon={<Rocket className="h-4 w-4" />}
            >
              {isGeneratingSite ? 'Generating Website...' : 'Generate Website'}
            </Button>
          )}
        </div>
      </div>

      {/* Honest Status / Recovery Banner when job is still running, failed, cancelled, or partially complete */}
      {!isGeneratingSite && jobOutcome !== 'idle' && jobOutcome !== 'completed' && (
        <Card
          padding="md"
          className={cn(
            'border',
            jobOutcome === 'failed'
              ? 'border-[#EF4444]/40 bg-[#EF4444]/10'
              : 'border-[#F59E0B]/40 bg-[#F59E0B]/10'
          )}
        >
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="space-y-1">
              <p className="text-sm font-heading font-semibold text-[var(--text-main)]">
                {jobOutcome === 'still_running'
                  ? 'Generation Still Running on Server'
                  : jobOutcome === 'partially_complete'
                  ? 'Website Built with Partial QA Warnings'
                  : jobOutcome === 'cancelled'
                  ? 'Generation Cancelled'
                  : 'Generation Did Not Complete'}
              </p>
              <p className="text-xs text-[var(--text-secondary)]">
                {jobError || generationStage || 'You can resume from the last saved checkpoint or inspect generated pages.'}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {activeJobId && jobOutcome === 'still_running' && (
                <Button size="sm" variant="primary" onClick={() => pollJobUntilTerminal(activeJobId)}>
                  Refresh Status
                </Button>
              )}
              {(jobOutcome === 'failed' || jobOutcome === 'cancelled') && (
                <Button size="sm" variant="primary" onClick={handleResumeJob}>
                  Resume from Checkpoint
                </Button>
              )}
              {jobOutcome === 'partially_complete' && (
                <Link href={`/projects/${projectId}/editor`}>
                  <Button size="sm" variant="primary">
                    Open Editor
                  </Button>
                </Link>
              )}
            </div>
          </div>
        </Card>
      )}

      {/* Animated Generation Progress & Skeleton Preview */}
      {(isGeneratingPlan || isGeneratingSite) && (
        <div className="space-y-4 animate-fade-in">
          <Card
            padding="md"
            className="border-[#00F5FF]/40 bg-gradient-to-r from-[#101526]/95 via-[#141B2D]/90 to-[#101526]/95 shadow-lg shadow-[#2979FF]/20"
          >
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-[var(--primary-blue)] to-[var(--electric-cyan)] flex items-center justify-center shadow-md shadow-[#2979FF]/30 animate-pulse">
                    <Cpu className="h-5 w-5 text-[#F5F7FF]" />
                  </div>
                  <div>
                    <h3 className="text-sm font-heading font-semibold text-[#F5F7FF]">
                      {isGeneratingSite
                        ? 'Synthesizing Multi-Page Website...'
                        : 'Generating AI Content Plan...'}
                    </h3>
                    <p className="text-xs text-[#00F5FF]">{generationStage}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="info" dot numeric>
                    {Math.round(generationProgress)}%
                  </Badge>
                  {isGeneratingSite && activeJobId && (
                    <Button size="sm" variant="danger" onClick={handleCancelJob}>
                      Cancel
                    </Button>
                  )}
                </div>
              </div>

              <Progress value={generationProgress} size="md" color="primary" animated />

              {(completedTasks.length > 0 || pendingTasks.length > 0) && (
                <div className="flex flex-wrap gap-2 text-[11px] font-mono text-[var(--text-secondary)]">
                  {completedTasks.length > 0 && <span>Done: {completedTasks.join(', ')}</span>}
                  {pendingTasks.length > 0 && <span>Pending: {pendingTasks.join(', ')}</span>}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-4 gap-2.5 pt-1">
                {activeSteps.map((step, idx) => {
                  const done = idx < currentStepIndex;
                  const active = idx === currentStepIndex;
                  return (
                    <div
                      key={step}
                      className={cn(
                        'flex items-center gap-2 px-3 py-2 rounded-lg border text-xs transition-all',
                        done
                          ? 'bg-[#39FF88]/10 border-[#39FF88]/30 text-[#39FF88]'
                          : active
                          ? 'bg-[#2979FF]/20 border-[#00F5FF]/50 text-[#F5F7FF] shadow-sm shadow-[#00F5FF]/15'
                          : 'bg-[#080B14]/70 border-white/10 text-[#A5AEC4]'
                      )}
                    >
                      {done ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#39FF88] flex-shrink-0" />
                      ) : (
                        <span
                          className={cn(
                            'w-2 h-2 rounded-full flex-shrink-0',
                            active ? 'bg-[#00F5FF] animate-ping' : 'bg-white/20'
                          )}
                        />
                      )}
                      <span className="truncate">{step}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <SkeletonCard className="h-44" />
            <SkeletonCard className="h-44" />
            <SkeletonCard className="h-44 hidden md:block" />
          </div>
        </div>
      )}

      {/* Settings & Brief Configuration Summary Card */}
      {brief ? (
        <Card
          title="Settings & Brief Configuration"
          description="Structured brand parameters guiding sitemap architecture, copy tone, and schema generation."
          padding="md"
          headerAction={
            <Link href={`/projects/${projectId}/brief`}>
              <Button size="sm" variant="ghost" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
                Edit Brief
              </Button>
            </Link>
          }
        >
          <div className="space-y-4">
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 text-sm">
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-xs text-[#A5AEC4]">Business Name</p>
                <p className="font-heading font-semibold text-[#F5F7FF] mt-0.5 truncate">
                  {brief.business_name}
                </p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-xs text-[#A5AEC4]">Niche</p>
                <p className="font-medium text-[#F5F7FF] mt-0.5 truncate">{brief.niche}</p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-xs text-[#A5AEC4] flex items-center gap-1">
                  <Users className="h-3 w-3 text-[#00F5FF]" /> Audience
                </p>
                <p className="font-medium text-[#A5AEC4] mt-0.5 truncate">
                  {brief.target_audience || 'General'}
                </p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-xs text-[#A5AEC4]">Location</p>
                <p className="font-medium text-[#F5F7FF] mt-0.5 truncate">{brief.location}</p>
              </div>
              <div className="p-3 rounded-lg bg-[#080B14]/75 border border-white/10">
                <p className="text-xs text-[#A5AEC4]">Brand Tone</p>
                <p className="font-medium text-[#00F5FF] capitalize mt-0.5">{brief.brand_tone}</p>
              </div>
            </div>

            {(brief.services?.length || brief.goals?.length) ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                {brief.services && brief.services.length > 0 && (
                  <div className="p-3 rounded-lg bg-[#080B14]/60 border border-white/10">
                    <p className="text-xs font-medium text-[#A5AEC4] flex items-center gap-1.5 mb-2">
                      <Wrench className="h-3.5 w-3.5 text-[#00F5FF]" />
                      Core Services ({brief.services.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {brief.services.map((svc, idx) => (
                        <Badge key={idx} variant="info">
                          {svc}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}
                {brief.goals && brief.goals.length > 0 && (
                  <div className="p-3 rounded-lg bg-[#080B14]/60 border border-white/10">
                    <p className="text-xs font-medium text-[#A5AEC4] flex items-center gap-1.5 mb-2">
                      <Target className="h-3.5 w-3.5 text-[#39FF88]" />
                      Website Goals ({brief.goals.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {brief.goals.map((goal, idx) => (
                        <Badge key={idx} variant="default">
                          {goal}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </Card>
      ) : (
        <div className="bg-[#F59E0B]/10 border border-[#F59E0B]/30 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <AlertCircle className="h-5 w-5 text-[#F59E0B] flex-shrink-0" />
            <p className="text-sm text-[#F5F7FF]">
              No business brief found yet. Complete the Brief Analyzer before generating your content plan.
            </p>
          </div>
          <Link href={`/projects/${projectId}/brief`}>
            <Button size="sm" variant="secondary" rightIcon={<ArrowRight className="h-3.5 w-3.5" />}>
              Go to Brief
            </Button>
          </Link>
        </div>
      )}

      {/* Interactive Live Website Preview Panel */}
      {generatedPages.length > 0 && activePreviewPage && (
        <Card
          title="Live Website Preview"
          description="Inspect your generated multi-page website across desktop, tablet, and mobile viewports."
          padding="md"
          headerAction={
            <div className="flex flex-wrap items-center gap-2">
              <DeviceToggle device={previewDevice} onChange={setPreviewDevice} />
              <Link href={`/projects/${projectId}/editor`}>
                <Button size="sm" variant="secondary" leftIcon={<PenSquare className="h-3.5 w-3.5 text-[#00F5FF]" />}>
                  Editor
                </Button>
              </Link>
              <Link href={`/projects/${projectId}/seo`}>
                <Button size="sm" variant="secondary" leftIcon={<Search className="h-3.5 w-3.5 text-[#00F5FF]" />}>
                  SEO
                </Button>
              </Link>
              <Link href={`/projects/${projectId}/geo`}>
                <Button size="sm" variant="secondary" leftIcon={<Bot className="h-3.5 w-3.5 text-[#00F5FF]" />}>
                  GEO
                </Button>
              </Link>
            </div>
          }
        >
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-1.5">
                {generatedPages.map((pg) => (
                  <button
                    key={pg.slug}
                    type="button"
                    onClick={() => setPreviewSlug(pg.slug)}
                    className={cn(
                      'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition-all',
                      activePreviewPage.slug === pg.slug
                        ? 'bg-gradient-to-r from-[var(--primary-blue)] to-[var(--electric-cyan)] text-[#F5F7FF] shadow-sm shadow-[#2979FF]/25'
                        : 'bg-[#080B14]/80 text-[#A5AEC4] border border-white/10 hover:text-[#F5F7FF] hover:border-[#00F5FF]/40'
                    )}
                  >
                    <Globe className="h-3 w-3" />
                    {pg.slug}
                  </button>
                ))}
              </div>
              <Badge variant="info" numeric>
                v{activePreviewPage.version_number}
              </Badge>
            </div>

            <WebsitePreview
              htmlContent={activePreviewPage.html_content}
              cssContent={activePreviewPage.css_content}
              device={previewDevice}
              title={`/${activePreviewPage.slug} — ${activePreviewPage.meta_title || activePreviewPage.title}`}
            />
          </div>
        </Card>
      )}

      {/* Sitemap & Page Preview Cards */}
      {plan && plan.pages && plan.pages.length > 0 ? (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {plan.pages.map((pagePlan) => {
              const builtPage = generatedPages.find((p) => p.slug === pagePlan.slug);
              return (
                <Card
                  key={pagePlan.slug}
                  padding="md"
                  className="flex flex-col justify-between card-hover"
                >
                  <div className="space-y-4">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-mono text-[#00F5FF] bg-[#00F5FF]/10 border border-[#00F5FF]/30 px-2 py-0.5 rounded">
                            /{pagePlan.slug}
                          </span>
                          {builtPage && (
                            <Badge variant="success" numeric>
                              v{builtPage.version_number}
                            </Badge>
                          )}
                        </div>
                        <h3 className="text-base font-heading font-semibold text-[#F5F7FF] mt-2">
                          {pagePlan.title}
                        </h3>
                      </div>
                      <Map className="h-4 w-4 text-[#A5AEC4] flex-shrink-0 mt-1" />
                    </div>

                    {/* Primary Question */}
                    {pagePlan.primary_question && (
                      <div className="bg-[#080B14]/75 rounded-lg p-3 border border-white/10">
                        <div className="flex items-center gap-1.5 text-xs font-medium text-[#00F5FF] mb-1">
                          <HelpCircle className="h-3.5 w-3.5" />
                          Primary Question
                        </div>
                        <p className="text-xs text-[#A5AEC4] leading-relaxed">
                          {pagePlan.primary_question}
                        </p>
                      </div>
                    )}

                    {/* Sections */}
                    <div>
                      <div className="flex items-center gap-1.5 text-xs font-medium text-[#A5AEC4] mb-2">
                        <Layers className="h-3.5 w-3.5 text-[#2979FF]" />
                        Sections (<span className="font-mono">{pagePlan.sections.length}</span>)
                      </div>
                      <ul className="space-y-1.5">
                        {pagePlan.sections.map((sec, idx) => (
                          <li key={idx} className="text-xs text-[#A5AEC4] flex items-center gap-2">
                            <span className="w-1.5 h-1.5 rounded-full bg-[#00F5FF] flex-shrink-0" />
                            {sec}
                          </li>
                        ))}
                      </ul>
                    </div>

                    {/* Keywords */}
                    {pagePlan.keywords && pagePlan.keywords.length > 0 && (
                      <div>
                        <div className="flex items-center gap-1.5 text-xs font-medium text-[#A5AEC4] mb-2">
                          <Hash className="h-3.5 w-3.5 text-[#39FF88]" />
                          Target Keywords
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {pagePlan.keywords.map((kw, idx) => (
                            <Badge key={idx} variant="info">
                              {kw}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Quick Links Footer */}
                  <div className="mt-5 pt-3 border-t border-white/10 flex items-center justify-between gap-2 text-xs">
                    <Link
                      href={`/projects/${projectId}/editor`}
                      className="inline-flex items-center gap-1 text-[#00F5FF] hover:text-[#67E8F9] font-medium transition-colors"
                    >
                      <PenSquare className="h-3.5 w-3.5" />
                      Editor
                    </Link>
                    <div className="flex items-center gap-3">
                      <Link
                        href={`/projects/${projectId}/seo`}
                        className="inline-flex items-center gap-1 text-[#A5AEC4] hover:text-[#F5F7FF] transition-colors"
                      >
                        <Search className="h-3 w-3" />
                        SEO
                      </Link>
                      <Link
                        href={`/projects/${projectId}/geo`}
                        className="inline-flex items-center gap-1 text-[#A5AEC4] hover:text-[#F5F7FF] transition-colors"
                      >
                        <Bot className="h-3 w-3" />
                        GEO
                      </Link>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>

          {/* Bottom Generate Website CTA */}
          <Card
            padding="md"
            className="bg-gradient-to-r from-[#141B2D]/90 via-[#101526]/95 to-[#141B2D]/90 border-[#00F5FF]/30"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h3 className="font-heading font-semibold text-[#F5F7FF]">
                  Ready to build your website?
                </h3>
                <p className="text-sm text-[#A5AEC4] mt-0.5">
                  Generate all <span className="font-mono text-[#00F5FF]">{plan.pages.length}</span> pages with semantic HTML, responsive CSS, and JSON-LD structured data.
                </p>
              </div>
              <Button
                variant="primary"
                size="lg"
                onClick={handleGenerateWebsite}
                isLoading={isGeneratingSite}
                leftIcon={<Rocket className="h-4 w-4" />}
              >
                {isGeneratingSite ? 'Generating Website...' : 'Generate Website'}
              </Button>
            </div>
          </Card>
        </>
      ) : (
        <Card padding="lg" className="text-center">
          <div className="py-10 max-w-md mx-auto space-y-4">
            <div className="w-14 h-14 bg-[#2979FF]/20 border border-[#00F5FF]/30 rounded-2xl flex items-center justify-center mx-auto">
              <Map className="h-7 w-7 text-[#00F5FF]" />
            </div>
            <h3 className="text-lg font-heading font-semibold text-[#F5F7FF]">
              No Content Plan Yet
            </h3>
            <p className="text-sm text-[#A5AEC4]">
              Click &quot;Generate Plan&quot; above to let AI design your website&apos;s sitemap,
              sections, FAQs, and target keywords.
            </p>
            <Button
              variant="primary"
              onClick={handleGeneratePlan}
              isLoading={isGeneratingPlan}
              leftIcon={<Sparkles className="h-4 w-4" />}
            >
              Generate Plan
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
}
