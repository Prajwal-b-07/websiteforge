'use client';

import { useState, useEffect, useCallback } from 'react';
import { projects as projectsApi, brief as briefApi, pages as pagesApi } from '@/lib/api';
import type { Project, BusinessBrief, Page } from '@/types';

export function useProject(projectId: string) {
  const [project, setProject] = useState<Project | null>(null);
  const [brief, setBrief] = useState<BusinessBrief | null>(null);
  const [pages, setPages] = useState<Page[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchProject = useCallback(async () => {
    if (!projectId) return;
    setIsLoading(true);
    setError(null);
    try {
      const [projRes, briefRes, pagesRes] = await Promise.allSettled([
        projectsApi.get(projectId),
        briefApi.getByProject(projectId),
        pagesApi.list(projectId),
      ]);

      if (projRes.status === 'fulfilled') setProject(projRes.value.data);
      else setError('Failed to load project');

      if (briefRes.status === 'fulfilled') {
        setBrief(briefRes.value.data);
      } else if (typeof window !== 'undefined') {
        const cached = localStorage.getItem(`wf_brief_${projectId}`);
        if (cached) {
          try {
            setBrief(JSON.parse(cached));
          } catch {
            // ignore
          }
        }
      }

      if (pagesRes.status === 'fulfilled') setPages(pagesRes.value);
    } catch {
      setError('Failed to load project data');
    } finally {
      setIsLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    fetchProject();
  }, [fetchProject]);

  return { project, brief, pages, isLoading, error, refetch: fetchProject };
}
