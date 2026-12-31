'use client';

import {
  Building2,
  Tag,
  Users,
  MapPin,
  Wrench,
  MessageSquareQuote,
  Target,
  AlertCircle,
  CheckCircle2,
  ArrowRight,
  Save,
} from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import type { BusinessBrief } from '@/types';

interface BriefReviewProps {
  brief: Partial<BusinessBrief>;
  followUpQuestions?: string[];
  missingFields?: string[];
  onSave?: () => void;
  onContinue?: () => void;
  isSaving?: boolean;
  isComplete?: boolean;
}

export function BriefReview({
  brief,
  followUpQuestions,
  missingFields,
  onSave,
  onContinue,
  isSaving = false,
  isComplete = true,
}: BriefReviewProps) {
  const hasQuestions = followUpQuestions && followUpQuestions.length > 0;

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Follow-up questions banner if incomplete */}
      {hasQuestions && (
        <div className="bg-[#F59E0B]/10 border border-[#F59E0B]/30 rounded-xl p-5 backdrop-blur-md">
          <div className="flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-[#F59E0B] flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <h3 className="text-sm font-heading font-semibold text-[#F5F7FF]">
                Please provide more information
              </h3>
              <p className="text-xs text-[#A5AEC4] mt-1">
                Our AI needs a bit more detail to generate the best possible website for your business.
                Update your brief using the form or add these details to your description:
              </p>
              <ul className="mt-3 space-y-1.5">
                {followUpQuestions.map((q, idx) => (
                  <li key={idx} className="text-sm text-[#F5F7FF] flex items-start gap-2">
                    <span className="font-mono font-semibold text-[#F59E0B]">{idx + 1}.</span>
                    <span>{q}</span>
                  </li>
                ))}
              </ul>
              {missingFields && missingFields.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {missingFields.map((field) => (
                    <Badge key={field} variant="warning">
                      Missing: {field.replace(/_/g, ' ')}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Extracted Business Profile */}
      <Card
        title="Extracted Business Profile"
        description="Review the structured details extracted from your business brief."
        headerAction={
          isComplete && !hasQuestions ? (
            <Badge variant="success" dot>
              Profile Complete
            </Badge>
          ) : (
            <Badge variant="warning" dot>
              Needs Details
            </Badge>
          )
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/35 transition-colors">
            <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4] mb-1">
              <Building2 className="h-3.5 w-3.5 text-[#00F5FF]" />
              Business Name
            </div>
            <p className="text-sm font-heading font-semibold text-[#F5F7FF]">
              {brief.business_name || <span className="text-[#A5AEC4]/60 italic font-normal">Not provided</span>}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/35 transition-colors">
            <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4] mb-1">
              <Tag className="h-3.5 w-3.5 text-[#00F5FF]" />
              Business Niche
            </div>
            <p className="text-sm font-heading font-semibold text-[#F5F7FF]">
              {brief.niche || <span className="text-[#A5AEC4]/60 italic font-normal">Not provided</span>}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/35 transition-colors">
            <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4] mb-1">
              <Users className="h-3.5 w-3.5 text-[#00F5FF]" />
              Target Audience
            </div>
            <p className="text-sm text-[#F5F7FF]">
              {brief.target_audience || <span className="text-[#A5AEC4]/60 italic">Not provided</span>}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/35 transition-colors">
            <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4] mb-1">
              <MapPin className="h-3.5 w-3.5 text-[#00F5FF]" />
              Location
            </div>
            <p className="text-sm text-[#F5F7FF]">
              {brief.location || <span className="text-[#A5AEC4]/60 italic">Not provided</span>}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/35 transition-colors">
            <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4] mb-1">
              <MessageSquareQuote className="h-3.5 w-3.5 text-[#00F5FF]" />
              Brand Tone
            </div>
            <p className="text-sm font-medium text-[#00F5FF] capitalize">
              {brief.brand_tone || <span className="text-[#A5AEC4]/60 italic font-normal">Not provided</span>}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/35 transition-colors">
            <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4] mb-1.5">
              <Wrench className="h-3.5 w-3.5 text-[#00F5FF]" />
              Services ({brief.services?.length ?? 0})
            </div>
            {brief.services && brief.services.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {brief.services.map((service, i) => (
                  <Badge key={i} variant="info">
                    {service}
                  </Badge>
                ))}
              </div>
            ) : (
              <span className="text-sm text-[#A5AEC4]/60 italic">None specified</span>
            )}
          </div>

          <div className="md:col-span-2 p-3.5 rounded-xl bg-[#080B14]/75 border border-white/10 hover:border-[#00F5FF]/35 transition-colors">
            <div className="flex items-center gap-2 text-xs font-medium text-[#A5AEC4] mb-1.5">
              <Target className="h-3.5 w-3.5 text-[#00F5FF]" />
              Business Goals ({brief.goals?.length ?? 0})
            </div>
            {brief.goals && brief.goals.length > 0 ? (
              <ul className="space-y-1.5">
                {brief.goals.map((goal, i) => (
                  <li key={i} className="text-sm text-[#A5AEC4] flex items-center gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-[#39FF88] flex-shrink-0" />
                    {goal}
                  </li>
                ))}
              </ul>
            ) : (
              <span className="text-sm text-[#A5AEC4]/60 italic">None specified</span>
            )}
          </div>
        </div>

        {(onSave || onContinue) && (
          <div className="flex flex-wrap items-center justify-end gap-3 mt-6 pt-4 border-t border-white/10">
            {onSave && (
              <Button
                variant="secondary"
                onClick={onSave}
                isLoading={isSaving}
                leftIcon={<Save className="h-4 w-4" />}
              >
                Save Brief
              </Button>
            )}
            {onContinue && isComplete && !hasQuestions && (
              <Button
                variant="primary"
                onClick={onContinue}
                rightIcon={<ArrowRight className="h-4 w-4" />}
              >
                Proceed to Content Plan
              </Button>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
