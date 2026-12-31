import Link from 'next/link';
import { formatDate } from '@/lib/utils';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { ArrowRight, Calendar, TrendingUp, Globe } from 'lucide-react';
import type { Project } from '@/types';

interface ProjectCardProps {
  project: Project;
}

const statusVariant: Record<string, 'default' | 'success' | 'info' | 'warning'> = {
  draft: 'default',
  active: 'info',
  published: 'success',
};

export function ProjectCard({ project }: ProjectCardProps) {
  const initial = project.name.trim()[0]?.toUpperCase() || 'W';
  const accentGrad =
    project.status === 'published'
      ? 'from-[#39FF88]/20 via-[#00F5FF]/15 to-[#2979FF]/20'
      : project.status === 'active'
      ? 'from-[#2979FF]/28 via-[#00F5FF]/18 to-[#A855F7]/20'
      : 'from-[#141B2D] via-[#101526] to-[#080B14]';

  return (
    <div className="group bg-[#141B2D]/75 backdrop-blur-xl rounded-xl border border-white/10 shadow-lg shadow-black/30 hover:border-[#00F5FF]/45 hover:shadow-xl hover:shadow-[#2979FF]/15 transition-all duration-200 hover:-translate-y-0.5 flex flex-col overflow-hidden">
      {/* Miniature Website Thumbnail Preview */}
      <div className="bg-[#080B14]/85 border-b border-white/10 p-3">
        <div className="rounded-lg border border-white/10 bg-[#101526]/90 overflow-hidden">
          <div className="h-5 px-2.5 bg-[#080B14] border-b border-white/10 flex items-center justify-between">
            <div className="flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-[#EF4444]/80" />
              <span className="w-1.5 h-1.5 rounded-full bg-[#F59E0B]/80" />
              <span className="w-1.5 h-1.5 rounded-full bg-[#39FF88]/80" />
            </div>
            <span className="font-mono text-[9px] text-[#A5AEC4] truncate max-w-[120px]">
              /{project.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 18)}
            </span>
          </div>
          <div className={`p-3 bg-gradient-to-br ${accentGrad} flex items-center justify-between gap-3`}>
            <div className="space-y-1.5 flex-1 min-w-0">
              <div className="h-2 w-2/3 rounded bg-[#F5F7FF]/30" />
              <div className="h-1.5 w-1/2 rounded bg-[#A5AEC4]/20" />
              <div className="h-3 w-12 rounded bg-gradient-to-r from-[#2979FF]/80 to-[#00F5FF]/80 mt-2" />
            </div>
            <div className="w-9 h-9 rounded-lg bg-[#080B14]/75 border border-white/15 flex items-center justify-center font-heading font-bold text-sm text-[#00F5FF] flex-shrink-0">
              {initial}
            </div>
          </div>
        </div>
      </div>

      {/* Card Content */}
      <div className="p-5 flex flex-col flex-1">
        <div className="flex items-start justify-between mb-2.5 gap-2">
          <h3 className="font-heading font-semibold text-[#F5F7FF] text-sm truncate group-hover:text-[#00F5FF] transition-colors">
            {project.name}
          </h3>
          <div className="flex items-center gap-1.5 flex-shrink-0">
            {project.is_archived && <Badge variant="warning">Archived</Badge>}
            <Badge variant={statusVariant[project.status] || 'default'} dot className="capitalize">
              {project.status}
            </Badge>
          </div>
        </div>

        {project.description && (
          <p className="text-xs text-[#A5AEC4] mb-3.5 line-clamp-2 leading-relaxed">
            {project.description}
          </p>
        )}

        {(project.seo_score !== undefined || project.geo_score !== undefined) && (
          <div className="flex flex-wrap items-center gap-2 mb-3.5">
            {project.seo_score !== undefined && (
              <Badge variant="success" numeric>
                <TrendingUp className="h-3 w-3" />
                SEO {Math.round(project.seo_score)}%
              </Badge>
            )}
            {project.geo_score !== undefined && (
              <Badge variant="info" numeric>
                <Globe className="h-3 w-3" />
                GEO {Math.round(project.geo_score)}%
              </Badge>
            )}
          </div>
        )}

        <div className="flex items-center justify-between mt-auto pt-3 border-t border-white/10">
          <div className="flex items-center gap-1.5 font-mono text-[11px] text-[#A5AEC4]/75">
            <Calendar className="h-3.5 w-3.5" />
            <span>{formatDate(project.updated_at || project.created_at)}</span>
          </div>
          <Link href={`/projects/${project.id}`}>
            <Button size="sm" variant="ghost" rightIcon={<ArrowRight className="h-3.5 w-3.5 text-[#00F5FF]" />}>
              Open
            </Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
