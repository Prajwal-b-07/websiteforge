import Link from 'next/link';
import { FolderOpen, Plus } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { ProjectCard } from './ProjectCard';
import type { Project } from '@/types';

interface ProjectListProps {
  projects: Project[];
  emptyMessage?: string;
}

export function ProjectList({ projects, emptyMessage }: ProjectListProps) {
  if (projects.length === 0) {
    return (
      <div className="text-center py-16 glass-panel rounded-2xl">
        <div className="w-20 h-20 bg-[#101526] border border-white/10 rounded-3xl flex items-center justify-center mx-auto mb-5">
          <FolderOpen className="h-10 w-10 text-[#00F5FF]" />
        </div>
        <h3 className="font-heading text-lg font-semibold text-[#F5F7FF] mb-2">
          {emptyMessage ? 'No matching projects' : 'No projects yet'}
        </h3>
        <p className="text-sm text-[#A5AEC4] mb-6 max-w-md mx-auto">
          {emptyMessage || 'Create your first project and start building with AI.'}
        </p>
        {!emptyMessage && (
          <Link href="/projects/new">
            <Button leftIcon={<Plus className="h-4 w-4" />}>Create New Project</Button>
          </Link>
        )}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
      {projects.map((project) => (
        <ProjectCard key={project.id} project={project} />
      ))}
    </div>
  );
}
