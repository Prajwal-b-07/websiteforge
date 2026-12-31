'use client';

import { useEffect, useState, useMemo } from 'react';
import Link from 'next/link';
import { Plus, Search, ArrowUpDown } from 'lucide-react';
import { projects as projectsApi } from '@/lib/api';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { ProjectGridSkeleton } from '@/components/ui/Skeleton';
import { ProjectList } from '@/components/projects/ProjectList';
import { cn } from '@/lib/utils';
import type { Project } from '@/types';

type StatusFilter = 'all' | 'draft' | 'active' | 'published' | 'archived';
type SortKey = 'newest' | 'oldest' | 'name' | 'seo';

export default function ProjectsPage() {
  const [projectList, setProjectList] = useState<Project[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [sortKey, setSortKey] = useState<SortKey>('newest');
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    projectsApi
      .list()
      .then((res) => setProjectList(res.data))
      .catch(() => {})
      .finally(() => setIsLoading(false));
  }, []);

  const statusCounts = useMemo(
    () => ({
      all: projectList.length,
      draft: projectList.filter((p) => p.status === 'draft' && !p.is_archived).length,
      active: projectList.filter((p) => p.status === 'active' && !p.is_archived).length,
      published: projectList.filter((p) => p.status === 'published' && !p.is_archived).length,
      archived: projectList.filter((p) => !!p.is_archived).length,
    }),
    [projectList]
  );

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return projectList
      .filter((p) => {
        const matchesStatus =
          statusFilter === 'all'
            ? true
            : statusFilter === 'archived'
            ? !!p.is_archived
            : p.status === statusFilter && !p.is_archived;
        const matchesQuery =
          !q ||
          p.name.toLowerCase().includes(q) ||
          (p.description || '').toLowerCase().includes(q);
        return matchesStatus && matchesQuery;
      })
      .sort((a, b) => {
        if (sortKey === 'oldest') {
          return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
        }
        if (sortKey === 'name') {
          return a.name.localeCompare(b.name);
        }
        if (sortKey === 'seo') {
          return (b.seo_score ?? -1) - (a.seo_score ?? -1);
        }
        return (
          new Date(b.updated_at || b.created_at).getTime() -
          new Date(a.updated_at || a.created_at).getTime()
        );
      });
  }, [projectList, searchQuery, statusFilter, sortKey]);

  const filterTabs: { id: StatusFilter; label: string }[] = [
    { id: 'all', label: 'All' },
    { id: 'draft', label: 'Draft' },
    { id: 'active', label: 'Active' },
    { id: 'published', label: 'Published' },
    { id: 'archived', label: 'Archived' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#F5F7FF]">
            My Projects
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1.5">
            Manage your AI-generated business websites and optimization reports.
          </p>
        </div>

        <Link href="/projects/new">
          <Button leftIcon={<Plus className="h-4 w-4" />}>Create New Project</Button>
        </Link>
      </div>

      {!isLoading && projectList.length > 0 && (
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 glass-panel rounded-xl p-3.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {filterTabs.map((tab) => {
              const active = statusFilter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setStatusFilter(tab.id)}
                  className={cn(
                    'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all',
                    active
                      ? 'bg-gradient-to-r from-[var(--primary-blue)] to-[var(--electric-cyan)] text-[#F5F7FF] shadow-sm shadow-[#2979FF]/25'
                      : 'text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5'
                  )}
                >
                  <span>{tab.label}</span>
                  <span
                    className={cn(
                      'font-mono text-[11px] px-1.5 py-0.2 rounded-full',
                      active ? 'bg-[#080B14]/45 text-[#F5F7FF]' : 'bg-[#080B14]/80 text-[#A5AEC4]'
                    )}
                  >
                    {statusCounts[tab.id]}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
            <div className="sm:w-64">
              <Input
                placeholder="Search by name or description..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                leftAddon={<Search className="h-4 w-4" />}
              />
            </div>
            <div className="relative flex items-center">
              <ArrowUpDown className="h-3.5 w-3.5 text-[#A5AEC4] absolute left-3 pointer-events-none" />
              <select
                aria-label="Sort projects"
                value={sortKey}
                onChange={(e) => setSortKey(e.target.value as SortKey)}
                className="pl-8 pr-4 py-2.5 text-xs font-medium bg-[#080B14]/85 border border-white/10 rounded-lg text-[#F5F7FF] focus:outline-none focus:border-[#00F5FF]"
              >
                <option value="newest">Sort: Newest</option>
                <option value="oldest">Sort: Oldest</option>
                <option value="name">Sort: Name A–Z</option>
                <option value="seo">Sort: Highest SEO</option>
              </select>
            </div>
          </div>
        </div>
      )}

      {isLoading ? (
        <ProjectGridSkeleton count={6} />
      ) : (
        <ProjectList
          projects={filtered}
          emptyMessage={
            projectList.length > 0
              ? 'No projects match your current search or status filter.'
              : undefined
          }
        />
      )}
    </div>
  );
}
