'use client';

import { useState, useCallback } from 'react';
import { analysis as analysisApi } from '@/lib/api';
import type { AnalysisReport } from '@/types';
import toast from 'react-hot-toast';

export function useAnalysis(projectId: string) {
  const [seoReport, setSeoReport] = useState<AnalysisReport | null>(null);
  const [geoReport, setGeoReport] = useState<AnalysisReport | null>(null);
  const [qualityReport, setQualityReport] = useState<AnalysisReport | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchReports = useCallback(async () => {
    if (!projectId) return;
    try {
      const [seoRes, geoRes, qualRes] = await Promise.allSettled([
        analysisApi.getReport(projectId, 'seo'),
        analysisApi.getReport(projectId, 'geo'),
        analysisApi.getReport(projectId, 'quality'),
      ]);
      if (seoRes.status === 'fulfilled' && seoRes.value.data) setSeoReport(seoRes.value.data);
      if (geoRes.status === 'fulfilled' && geoRes.value.data) setGeoReport(geoRes.value.data);
      if (qualRes.status === 'fulfilled' && qualRes.value.data) setQualityReport(qualRes.value.data);
    } catch {
      // Reports may not exist yet
    }
  }, [projectId]);

  const runAnalysis = useCallback(
    async (type: 'seo' | 'geo' | 'quality' = 'quality') => {
      setIsAnalyzing(true);
      setError(null);
      try {
        const res = await analysisApi.analyze(projectId, type);
        if (type === 'seo') setSeoReport(res.data);
        else if (type === 'geo') setGeoReport(res.data);
        else {
          setQualityReport(res.data);
          setSeoReport(res.data);
          setGeoReport(res.data);
        }
        toast.success(`${type.toUpperCase()} analysis complete!`);
        return res.data;
      } catch (err: unknown) {
        const msg =
          (err as { response?: { data?: { detail?: string } } })?.response?.data
            ?.detail || 'Analysis failed. Please make sure pages are generated first.';
        setError(msg);
        toast.error(msg);
        return null;
      } finally {
        setIsAnalyzing(false);
      }
    },
    [projectId]
  );

  const latestReport = qualityReport || seoReport || geoReport;
  const qualityScore =
    latestReport?.quality_score ??
    Math.round(
      ((latestReport?.seo_score ?? 0) + (latestReport?.geo_score ?? 0)) /
        (latestReport?.seo_score !== undefined && latestReport?.geo_score !== undefined ? 2 : 1)
    );

  return {
    seoReport,
    geoReport,
    qualityReport,
    latestReport,
    qualityScore,
    isAnalyzing,
    error,
    fetchReports,
    runAnalysis,
    setQualityReport,
    setSeoReport,
    setGeoReport,
  };
}
