'use client';

import { useState, useEffect } from 'react';
import { useParams, useRouter } from 'next/navigation';
import toast from 'react-hot-toast';
import { FileText, Sparkles } from 'lucide-react';
import { brief as briefApi } from '@/lib/api';
import { useProject } from '@/hooks/useProject';
import { Card } from '@/components/ui/Card';
import { Skeleton, SkeletonCard } from '@/components/ui/Skeleton';
import { BriefForm, type BriefSubmitPayload } from '@/components/brief/BriefForm';
import { NLPInput } from '@/components/brief/NLPInput';
import { BriefReview } from '@/components/brief/BriefReview';
import { cn } from '@/lib/utils';
import type { BusinessBrief } from '@/types';

export default function BriefAnalyzerPage() {
  const params = useParams();
  const router = useRouter();
  const projectId = params.id as string;

  const { project, brief: existingBrief, isLoading } = useProject(projectId);
  const [activeTab, setActiveTab] = useState<'structured' | 'nlp'>('structured');
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const [extractedBrief, setExtractedBrief] = useState<Partial<BusinessBrief> | null>(null);
  const [followUpQuestions, setFollowUpQuestions] = useState<string[]>([]);
  const [missingFields, setMissingFields] = useState<string[]>([]);
  const [isComplete, setIsComplete] = useState(false);

  useEffect(() => {
    if (existingBrief) {
      setExtractedBrief(existingBrief);
      setIsComplete(true);
    }
  }, [existingBrief]);

  const handleStructuredSubmit = async (data: BriefSubmitPayload) => {
    setIsAnalyzing(true);
    try {
      const res = await briefApi.analyze(projectId, data as unknown as Record<string, unknown>);
      const result = res.data;

      if (result.brief) {
        setExtractedBrief(result.brief);
        if (typeof window !== 'undefined') {
          localStorage.setItem(`wf_brief_${projectId}`, JSON.stringify(result.brief));
        }
      } else {
        setExtractedBrief(data);
      }

      setFollowUpQuestions(result.follow_up_questions || []);
      setMissingFields(result.missing_fields || []);
      setIsComplete(result.status === 'complete');

      if (result.status === 'complete') {
        toast.success('Business brief analyzed and saved!');
      } else {
        toast('Please review the follow-up questions below.', { icon: 'ℹ️' });
      }
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to analyze brief. Please try again.';
      toast.error(msg);
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleNlpSubmit = async (rawInput: string) => {
    setIsAnalyzing(true);
    try {
      const res = await briefApi.analyze(projectId, { raw_input: rawInput });
      const result = res.data;

      if (result.brief) {
        setExtractedBrief(result.brief);
        if (typeof window !== 'undefined') {
          localStorage.setItem(`wf_brief_${projectId}`, JSON.stringify(result.brief));
        }
      }

      setFollowUpQuestions(result.follow_up_questions || []);
      setMissingFields(result.missing_fields || []);
      setIsComplete(result.status === 'complete');

      if (result.status === 'complete') {
        toast.success('Business profile extracted and saved!');
      } else {
        toast('More details requested — see follow-up questions below.', { icon: 'ℹ️' });
      }
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to analyze natural language brief.';
      toast.error(msg);
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleSaveBrief = async () => {
    if (!extractedBrief) return;
    setIsSaving(true);
    try {
      await briefApi.analyze(projectId, extractedBrief as Record<string, unknown>);
      if (typeof window !== 'undefined') {
        localStorage.setItem(`wf_brief_${projectId}`, JSON.stringify(extractedBrief));
      }
      toast.success('Brief saved to project!');
    } catch {
      toast.error('Failed to save brief.');
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="max-w-4xl space-y-6 animate-fade-in">
        <div className="space-y-2">
          <Skeleton className="h-8 w-72" />
          <Skeleton className="h-4 w-96 max-w-full" />
        </div>
        <SkeletonCard className="h-80" />
      </div>
    );
  }

  return (
    <div className="max-w-4xl space-y-6 page-enter">
      <div className="space-y-1.5">
        <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF] tracking-tight">
          Brief Analyzer {project ? <span className="text-[#00F5FF]">· {project.name}</span> : ''}
        </h1>
        <p className="text-sm sm:text-base text-[#A5AEC4]">
          Configure your 7-field business profile or describe your company in natural language for AI extraction.
        </p>
      </div>

      {/* Tabs */}
      <Card padding="none" className="overflow-hidden">
        <div className="flex border-b border-white/10 bg-[#080B14]/60">
          <button
            type="button"
            onClick={() => setActiveTab('structured')}
            className={cn(
              'flex items-center gap-2 px-6 py-3.5 text-sm font-medium border-b-2 transition-all duration-200',
              activeTab === 'structured'
                ? 'border-[#00F5FF] text-[#00F5FF] bg-gradient-to-r from-[#2979FF]/20 to-[#00F5FF]/10'
                : 'border-transparent text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5'
            )}
          >
            <FileText className="h-4 w-4" />
            Structured Form
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('nlp')}
            className={cn(
              'flex items-center gap-2 px-6 py-3.5 text-sm font-medium border-b-2 transition-all duration-200',
              activeTab === 'nlp'
                ? 'border-[#00F5FF] text-[#00F5FF] bg-gradient-to-r from-[#2979FF]/20 to-[#00F5FF]/10'
                : 'border-transparent text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5'
            )}
          >
            <Sparkles className="h-4 w-4" />
            Natural Language
          </button>
        </div>

        <div className="p-6 sm:p-7">
          {activeTab === 'structured' ? (
            <BriefForm
              initialData={extractedBrief}
              onSubmit={handleStructuredSubmit}
              isLoading={isAnalyzing}
            />
          ) : (
            <NLPInput
              initialText={extractedBrief?.raw_input || ''}
              onSubmit={handleNlpSubmit}
              isLoading={isAnalyzing}
            />
          )}
        </div>
      </Card>

      {/* Extracted Brief Review */}
      {(extractedBrief || followUpQuestions.length > 0) && (
        <BriefReview
          brief={extractedBrief || {}}
          followUpQuestions={followUpQuestions}
          missingFields={missingFields}
          isComplete={isComplete}
          isSaving={isSaving}
          onSave={handleSaveBrief}
          onContinue={() => router.push(`/projects/${projectId}/plan`)}
        />
      )}
    </div>
  );
}
