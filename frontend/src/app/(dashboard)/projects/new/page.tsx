'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { ArrowLeft, ArrowRight, FolderPlus, Sparkles } from 'lucide-react';
import { projects as projectsApi, generate as generateApi } from '@/lib/api';
import { Button } from '@/components/ui/Button';
import { Input, Textarea } from '@/components/ui/Input';
import { Card } from '@/components/ui/Card';

const createProjectSchema = z.object({
  name: z.string().min(2, 'Project name must be at least 2 characters').max(100),
  description: z.string().max(500, 'Description must be 500 characters or fewer').optional(),
});

type CreateProjectForm = z.infer<typeof createProjectSchema>;

export default function NewProjectPage() {
  const router = useRouter();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [autonomousPrompt, setAutonomousPrompt] = useState('');
  const [isAutonomousBuilding, setIsAutonomousBuilding] = useState(false);

  const {
    register,
    handleSubmit,
    getValues,
    formState: { errors },
  } = useForm<CreateProjectForm>({
    resolver: zodResolver(createProjectSchema),
  });

  const handleAutonomousBuild = async () => {
    const promptText = autonomousPrompt.trim();
    if (promptText.length < 15) {
      toast.error('Describe your website in at least 15 characters for autonomous build.');
      return;
    }
    setIsAutonomousBuilding(true);
    try {
      const name = getValues('name')?.trim() || promptText.slice(0, 40).trim();
      const projRes = await projectsApi.create({
        name,
        description: promptText.slice(0, 480),
      });
      const genRes = await generateApi.generateWebsite(projRes.data.id, promptText);
      toast.success('Autonomous AI agents started building your website!');
      router.push(`/projects/${projRes.data.id}/plan?job_id=${genRes.data.job_id || ''}`);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Autonomous build failed to start.';
      toast.error(msg);
    } finally {
      setIsAutonomousBuilding(false);
    }
  };

  const onSubmit = async (data: CreateProjectForm) => {
    setIsSubmitting(true);
    try {
      const res = await projectsApi.create({
        name: data.name.trim(),
        description: data.description?.trim() || undefined,
      });
      toast.success('Project created! Next, tell us about your business.');
      router.push(`/projects/${res.data.id}/brief`);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to create project. Please try again.';
      toast.error(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <Link
        href="/projects"
        className="inline-flex items-center gap-1.5 text-sm text-[#A5AEC4] hover:text-[#00F5FF] transition-colors"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Projects
      </Link>

      <Card
        title="Create New Website Project"
        description="Give your project a name and brief description to begin the AI generation workflow."
        headerAction={
          <div className="w-10 h-10 bg-[#2979FF]/20 border border-[#2979FF]/35 rounded-xl flex items-center justify-center">
            <FolderPlus className="h-5 w-5 text-[#00F5FF]" />
          </div>
        }
      >
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
          <Input
            label="Project Name"
            placeholder="e.g., Apex Consulting Website"
            error={errors.name?.message}
            {...register('name')}
          />

          <Textarea
            label="Description (Optional)"
            rows={4}
            placeholder="Short summary of this website project or client..."
            error={errors.description?.message}
            {...register('description')}
          />

          <div className="flex items-center justify-end gap-3 pt-2">
            <Link href="/projects">
              <Button type="button" variant="secondary">
                Cancel
              </Button>
            </Link>
            <Button
              type="submit"
              variant="primary"
              isLoading={isSubmitting}
              rightIcon={<ArrowRight className="h-4 w-4" />}
            >
              Create &amp; Continue
            </Button>
          </div>
        </form>
      </Card>

      {/* Autonomous Multi-Agent Prompt Build */}
      <Card
        title="Or Build Autonomously from a Single Prompt"
        description="Describe your website in natural language. Our Planning, Builder, Playwright Testing, and SEO/GEO agents will handle everything."
        headerAction={
          <div className="w-10 h-10 bg-[#A855F7]/20 border border-[#A855F7]/35 rounded-xl flex items-center justify-center">
            <Sparkles className="h-5 w-5 text-[#A855F7]" />
          </div>
        }
      >
        <div className="space-y-4">
          <Textarea
            label="Natural-Language Website Prompt"
            rows={4}
            value={autonomousPrompt}
            onChange={(e) => setAutonomousPrompt(e.target.value)}
            placeholder='e.g., "Create a premium gym website with a dark black and neon-green theme, 3D animations, membership plans, trainer profiles, testimonials and a contact page."'
          />
          <div className="flex justify-end">
            <Button
              type="button"
              variant="primary"
              isLoading={isAutonomousBuilding}
              onClick={handleAutonomousBuild}
              leftIcon={<Sparkles className="h-4 w-4" />}
            >
              Launch Autonomous AI Build
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
