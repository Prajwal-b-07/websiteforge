'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import {
  Sparkles,
  Send,
  RotateCcw,
  ShieldCheck,
  Bot,
  User as UserIcon,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import { agenticApi } from '@/lib/api';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import type { AiEditMessageItem, QualityTestReport } from '@/types';

const SUGGESTED_PROMPTS = [
  'Change my website to a dark neon theme',
  'Add a pricing section',
  'Change heading font to Space Grotesk',
  'Add smooth animations',
  'Improve SEO and canonical tags',
  'Add a new Careers page',
];

interface AiChatEditorProps {
  projectId: string;
  activeSlug: string;
  onApplied: (payload: {
    targetSlug: string;
    htmlContent: string;
    cssContent: string;
    metaTitle?: string | null;
    metaDescription?: string | null;
    versionNumber: number;
  }) => void;
}

export function AiChatEditor({ projectId, activeSlug, onApplied }: AiChatEditorProps) {
  const [messages, setMessages] = useState<AiEditMessageItem[]>([]);
  const [instruction, setInstruction] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [testReport, setTestReport] = useState<QualityTestReport | null>(null);

  const loadHistory = useCallback(async () => {
    try {
      const res = await agenticApi.getAiEditHistory(projectId);
      setMessages(res.data || []);
    } catch {
      // Ignore initial history load failure
    }
  }, [projectId]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleSend = async (promptText?: string) => {
    const text = (promptText ?? instruction).trim();
    if (!text || isSending) return;

    setIsSending(true);
    try {
      const res = await agenticApi.aiEdit(projectId, {
        instruction: text,
        target_slug: activeSlug,
        run_playwright: true,
      });
      const data = res.data;
      setInstruction('');
      if (data.test_report) {
        setTestReport(data.test_report);
      }
      onApplied({
        targetSlug: data.target_slug,
        htmlContent: data.html_content,
        cssContent: data.css_content,
        metaTitle: data.meta_title,
        metaDescription: data.meta_description,
        versionNumber: data.version_number,
      });
      await loadHistory();
      toast.success(`AI edit applied to /${data.target_slug} (v${data.version_number})`);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Failed to apply AI edit.');
    } finally {
      setIsSending(false);
    }
  };

  const handleUndo = async () => {
    setIsSending(true);
    try {
      const res = await agenticApi.undoAiEdit(projectId, activeSlug);
      onApplied({
        targetSlug: activeSlug,
        htmlContent: res.data.html_content,
        cssContent: res.data.css_content,
        versionNumber: res.data.version_number,
      });
      await loadHistory();
      toast.success(res.data.message);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Nothing to undo.');
    } finally {
      setIsSending(false);
    }
  };

  const handleRunPlaywright = async () => {
    setIsTesting(true);
    try {
      const res = await agenticApi.runPlaywrightTest(projectId);
      setTestReport(res.data);
      if (res.data.actually_executed && res.data.passed) {
        toast.success(`Playwright passed all checks (${res.data.pages_tested} pages)!`);
      } else {
        toast.error(`Playwright detected ${res.data.total_issues} issue(s).`);
      }
    } catch {
      toast.error('Failed to run Playwright quality test.');
    } finally {
      setIsTesting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[#00F5FF]" />
          <h3 className="font-heading text-sm font-semibold text-[#F5F7FF]">
            AI Website Editor <span className="text-xs font-mono text-[#A5AEC4]">(/{activeSlug})</span>
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            onClick={handleUndo}
            disabled={isSending}
            leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
          >
            Undo
          </Button>
          <Button
            size="sm"
            variant="secondary"
            isLoading={isTesting}
            onClick={handleRunPlaywright}
            leftIcon={<ShieldCheck className="h-3.5 w-3.5 text-[#39FF88]" />}
          >
            Playwright Test
          </Button>
        </div>
      </div>

      {/* Suggested prompts */}
      <div className="flex flex-wrap gap-1.5">
        {SUGGESTED_PROMPTS.map((p) => (
          <button
            key={p}
            type="button"
            disabled={isSending}
            onClick={() => handleSend(p)}
            className="text-[11px] px-2.5 py-1 rounded-full bg-[#080B14]/70 border border-white/10 text-[#A5AEC4] hover:text-[#00F5FF] hover:border-[#00F5FF]/40 transition-colors"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Chat history */}
      <div className="bg-[#080B14]/80 border border-white/10 rounded-xl p-3 max-h-64 overflow-y-auto space-y-2.5">
        {messages.length === 0 ? (
          <p className="text-xs text-[#A5AEC4] text-center py-6">
            Describe any design, layout, section, or SEO change in natural language. Existing pages and versions are preserved.
          </p>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`flex items-start gap-2.5 text-xs p-2.5 rounded-lg ${
                m.role === 'user'
                  ? 'bg-[#2979FF]/15 border border-[#2979FF]/30 text-[#F5F7FF]'
                  : 'bg-[#141B2D]/80 border border-white/10 text-[#CBD5E1]'
              }`}
            >
              {m.role === 'user' ? (
                <UserIcon className="h-4 w-4 text-[#00F5FF] flex-shrink-0 mt-0.5" />
              ) : (
                <Bot className="h-4 w-4 text-[#A855F7] flex-shrink-0 mt-0.5" />
              )}
              <div className="flex-1 min-w-0 space-y-1">
                <p>{m.content}</p>
                {m.modified_components?.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-0.5">
                    {m.modified_components.map((comp) => (
                      <Badge key={comp} variant="info">
                        {comp}
                      </Badge>
                    ))}
                    {m.version_created && (
                      <Badge variant="success">v{m.version_created}</Badge>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))
        )}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSend();
        }}
        className="flex gap-2"
      >
        <input
          type="text"
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="e.g. Change hero background to dark neon and add a pricing section..."
          className="flex-1 rounded-xl bg-[#080B14]/80 border border-white/10 px-3.5 py-2.5 text-sm text-[#F5F7FF] placeholder-[#A5AEC4] focus:outline-none focus:ring-2 focus:ring-[#00F5FF]/50"
        />
        <Button
          type="submit"
          isLoading={isSending}
          disabled={!instruction.trim()}
          leftIcon={<Send className="h-4 w-4" />}
        >
          Apply
        </Button>
      </form>

      {/* Playwright Test Report */}
      {testReport && (
        <div
          className={`p-3 rounded-xl border text-xs space-y-1.5 ${
            testReport.actually_executed && testReport.passed
              ? 'bg-[#39FF88]/10 border-[#39FF88]/30 text-[#F5F7FF]'
              : 'bg-[#F59E0B]/10 border-[#F59E0B]/30 text-[#F5F7FF]'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="font-semibold flex items-center gap-1.5">
              {testReport.actually_executed && testReport.passed ? (
                <CheckCircle2 className="h-4 w-4 text-[#39FF88]" />
              ) : (
                <AlertTriangle className="h-4 w-4 text-[#F59E0B]" />
              )}
              Playwright Quality Report ({testReport.pages_tested} page(s))
            </span>
            <Badge variant={testReport.passed ? 'success' : 'warning'}>
              {testReport.passed ? 'Passed' : `${testReport.total_issues} Issue(s)`}
            </Badge>
          </div>
          {testReport.issues.slice(0, 4).map((iss, idx) => (
            <p key={idx} className="text-[#CBD5E1]">
              • [{iss.page_slug}/{iss.viewport}] {iss.description}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
