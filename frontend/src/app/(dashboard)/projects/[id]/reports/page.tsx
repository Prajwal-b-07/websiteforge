'use client';

import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import toast from 'react-hot-toast';
import { issues as issuesApi, exportApi } from '@/lib/api';
import { useProject } from '@/hooks/useProject';
import { useAnalysis } from '@/hooks/useAnalysis';
import { AnalysisSkeleton } from '@/components/ui/Skeleton';
import { QualityDashboard } from '@/components/analysis/QualityDashboard';

export default function QualityReportsPage() {
  const params = useParams();
  const projectId = params.id as string;

  const { project, isLoading } = useProject(projectId);
  const {
    latestReport,
    qualityScore,
    isAnalyzing,
    fetchReports,
    runAnalysis,
    setQualityReport,
    setSeoReport,
    setGeoReport,
  } = useAnalysis(projectId);
  const [isExporting, setIsExporting] = useState(false);

  useEffect(() => {
    fetchReports();
  }, [fetchReports]);

  const handleApproveIssue = async (issueId: string) => {
    try {
      const res = await issuesApi.approve(issueId);
      if (latestReport) {
        const updated = {
          ...latestReport,
          issues: latestReport.issues.map((i) =>
            i.id === issueId ? { ...i, status: 'approved' as const } : i
          ),
        };
        setQualityReport(updated);
        setSeoReport(updated);
        setGeoReport(updated);
      }
      toast.success(
        res.data.page_version != null
          ? `Fix applied, new version v${res.data.page_version} created`
          : res.data.message || 'Issue approved'
      );
    } catch {
      toast.error('Failed to approve fix.');
    }
  };

  const handleRejectIssue = async (issueId: string) => {
    try {
      await issuesApi.reject(issueId);
      if (latestReport) {
        const updated = {
          ...latestReport,
          issues: latestReport.issues.map((i) =>
            i.id === issueId ? { ...i, status: 'rejected' as const } : i
          ),
        };
        setQualityReport(updated);
        setSeoReport(updated);
        setGeoReport(updated);
      }
      toast.success('Issue rejected.');
    } catch {
      toast.error('Failed to reject issue.');
    }
  };

  const handleExportZip = async () => {
    setIsExporting(true);
    try {
      const res = await exportApi.downloadZip(projectId);
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${project?.name || 'website'}_export.zip`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      toast.success('Website ZIP exported!');
    } catch {
      toast.error('Export failed. Ensure website pages are generated.');
    } finally {
      setIsExporting(false);
    }
  };

  if (isLoading) return <AnalysisSkeleton />;

  return (
    <div className="page-enter text-[#F5F7FF]">
      <QualityDashboard
        report={latestReport}
        seoScore={latestReport?.seo_score ?? 0}
        geoScore={latestReport?.geo_score ?? 0}
        qualityScore={qualityScore}
        onRunAnalysis={async () => {
          await runAnalysis('quality');
        }}
        onApproveIssue={handleApproveIssue}
        onRejectIssue={handleRejectIssue}
        onExportZip={handleExportZip}
        isAnalyzing={isAnalyzing}
        isExporting={isExporting}
      />
    </div>
  );
}
