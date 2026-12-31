'use client';

import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Sparkles } from 'lucide-react';
import { Input, Textarea } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import type { BusinessBrief } from '@/types';

const briefFormSchema = z.object({
  business_name: z.string().min(2, 'Business name is required'),
  niche: z.string().min(2, 'Business niche/industry is required'),
  target_audience: z.string().min(3, 'Target audience is required'),
  location: z.string().min(2, 'Business location is required'),
  services_text: z.string().min(2, 'Please list at least one service or product'),
  brand_tone: z.enum(['professional', 'friendly', 'casual', 'luxury', 'technical']),
  goals_text: z.string().min(3, 'Please describe your website goals'),
});

type BriefFormValues = z.infer<typeof briefFormSchema>;

export interface BriefSubmitPayload {
  business_name: string;
  niche: string;
  target_audience: string;
  location: string;
  services: string[];
  brand_tone: 'professional' | 'friendly' | 'casual' | 'luxury' | 'technical';
  goals: string[];
}

interface BriefFormProps {
  initialData?: Partial<BusinessBrief> | null;
  onSubmit: (data: BriefSubmitPayload) => Promise<void>;
  isLoading?: boolean;
}

const brandToneOptions = [
  { value: 'professional', label: 'Professional & Trustworthy' },
  { value: 'friendly', label: 'Friendly & Approachable' },
  { value: 'casual', label: 'Casual & Conversational' },
  { value: 'luxury', label: 'Luxury & Exclusive' },
  { value: 'technical', label: 'Technical & Authoritative' },
] as const;

export function BriefForm({ initialData, onSubmit, isLoading = false }: BriefFormProps) {
  const validTone = (tone?: string): BriefFormValues['brand_tone'] => {
    const allowed: BriefFormValues['brand_tone'][] = [
      'professional',
      'friendly',
      'casual',
      'luxury',
      'technical',
    ];
    return allowed.includes(tone as BriefFormValues['brand_tone'])
      ? (tone as BriefFormValues['brand_tone'])
      : 'professional';
  };

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<BriefFormValues>({
    resolver: zodResolver(briefFormSchema),
    defaultValues: {
      business_name: initialData?.business_name || '',
      niche: initialData?.niche || '',
      target_audience: initialData?.target_audience || '',
      location: initialData?.location || '',
      services_text: initialData?.services?.join(', ') || '',
      brand_tone: validTone(initialData?.brand_tone),
      goals_text: initialData?.goals?.join(', ') || '',
    },
  });

  useEffect(() => {
    if (initialData) {
      reset({
        business_name: initialData.business_name || '',
        niche: initialData.niche || '',
        target_audience: initialData.target_audience || '',
        location: initialData.location || '',
        services_text: Array.isArray(initialData.services) ? initialData.services.join(', ') : '',
        brand_tone: validTone(initialData.brand_tone),
        goals_text: Array.isArray(initialData.goals) ? initialData.goals.join(', ') : '',
      });
    }
  }, [initialData, reset]);

  const handleFormSubmit = async (values: BriefFormValues) => {
    const services = values.services_text
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    const goals = values.goals_text
      .split(/[,\n]/)
      .map((g) => g.trim())
      .filter(Boolean);

    await onSubmit({
      business_name: values.business_name.trim(),
      niche: values.niche.trim(),
      target_audience: values.target_audience.trim(),
      location: values.location.trim(),
      services,
      brand_tone: values.brand_tone,
      goals,
    });
  };

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-6 animate-fade-in">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <Input
          label="Business Name"
          placeholder="e.g., Summit Dental Studio"
          error={errors.business_name?.message}
          {...register('business_name')}
        />
        <Input
          label="Business Niche / Industry"
          placeholder="e.g., Cosmetic & Family Dentistry"
          error={errors.niche?.message}
          {...register('niche')}
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <Input
          label="Target Audience"
          placeholder="e.g., Families and young professionals"
          error={errors.target_audience?.message}
          {...register('target_audience')}
        />
        <Input
          label="Business Location"
          placeholder="e.g., Austin, TX (or Global / Online)"
          error={errors.location?.message}
          {...register('location')}
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <Input
          label="Services / Products"
          placeholder="e.g., Teeth Whitening, Implants, Invisalign"
          helperText="Separate multiple services with commas"
          error={errors.services_text?.message}
          {...register('services_text')}
        />

        <div>
          <label
            htmlFor="brand-tone"
            className="block text-sm font-medium text-[#A5AEC4] mb-1.5"
          >
            Brand Tone
          </label>
          <select
            id="brand-tone"
            className="w-full px-3.5 py-2.5 text-sm border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF] hover:border-white/25 focus:outline-none focus:ring-2 focus:ring-[#00F5FF]/25 focus:border-[#00F5FF] transition-all duration-200"
            {...register('brand_tone')}
          >
            {brandToneOptions.map((opt) => (
              <option key={opt.value} value={opt.value} className="bg-[#101526] text-[#F5F7FF]">
                {opt.label}
              </option>
            ))}
          </select>
          {errors.brand_tone && (
            <p className="mt-1.5 text-xs text-[#EF4444]">{errors.brand_tone.message}</p>
          )}
        </div>
      </div>

      <Textarea
        label="Business Goals"
        rows={4}
        placeholder="e.g., Increase online appointment bookings, build local trust, rank for emergency dental care"
        helperText="Separate multiple goals with commas or new lines"
        error={errors.goals_text?.message}
        {...register('goals_text')}
      />

      <div className="flex justify-end pt-2 border-t border-white/10">
        <Button
          type="submit"
          variant="primary"
          size="lg"
          isLoading={isLoading}
          leftIcon={<Sparkles className="h-4 w-4" />}
        >
          {isLoading ? 'Analyzing Brief...' : 'Analyze Business Brief'}
        </Button>
      </div>
    </form>
  );
}
