'use client';

import { useMemo, useState } from 'react';
import { Maximize2, Minimize2, RotateCw } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { DeviceType } from './DeviceToggle';

interface WebsitePreviewProps {
  htmlContent: string;
  cssContent?: string;
  device: DeviceType;
  title?: string;
}

export function WebsitePreview({
  htmlContent,
  cssContent,
  device,
  title = 'Website Preview',
}: WebsitePreviewProps) {
  const [refreshTick, setRefreshTick] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const srcDoc = useMemo(() => {
    if (!htmlContent) {
      return `<!DOCTYPE html><html><body style="font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;background:#080B14;color:#A5AEC4;margin:0;">No preview content available.</body></html>`;
    }

    if (!cssContent) return htmlContent;

    if (htmlContent.includes('</head>')) {
      return htmlContent.replace('</head>', `<style>${cssContent}</style></head>`);
    }
    return `<!DOCTYPE html><html><head><style>${cssContent}</style></head><body>${htmlContent}</body></html>`;
  }, [htmlContent, cssContent]);

  const widthClass =
    device === 'mobile'
      ? 'w-[375px]'
      : device === 'tablet'
      ? 'w-[768px]'
      : 'w-full max-w-[1200px]';

  return (
    <div
      className={cn(
        'w-full flex justify-center overflow-auto bg-[var(--bg-secondary)] p-4 rounded-xl border border-[var(--border-subtle)] shadow-inner transition-all',
        isFullscreen ? 'fixed inset-4 z-50 h-auto shadow-2xl' : 'h-full'
      )}
    >
      <div
        className={cn(
          'rounded-xl shadow-2xl shadow-black/25 border border-[var(--border-subtle)] overflow-hidden transition-all duration-300 flex-shrink-0 bg-[var(--bg-card)] flex flex-col',
          isFullscreen ? 'w-full h-full' : widthClass
        )}
      >
        <div className="h-9 bg-[var(--bg-card)] border-b border-[var(--border-subtle)] px-3 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <span className="w-2.5 h-2.5 rounded-full bg-[#EF4444]" />
            <span className="w-2.5 h-2.5 rounded-full bg-[#F59E0B]" />
            <span className="w-2.5 h-2.5 rounded-full bg-[#22C55E]" />
            <span className="ml-2 text-[11px] text-[var(--text-secondary)] font-mono truncate">
              {title}
            </span>
          </div>
          <div className="flex items-center gap-1 flex-shrink-0">
            <button
              type="button"
              onClick={() => setRefreshTick((t) => t + 1)}
              title="Refresh preview"
              aria-label="Refresh preview"
              className="p-1.5 rounded-md text-[var(--text-secondary)] hover:text-[var(--text-main)] hover:bg-[var(--bg-secondary)] transition-colors"
            >
              <RotateCw className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setIsFullscreen((f) => !f)}
              title={isFullscreen ? 'Exit full screen' : 'Full-screen preview'}
              aria-label={isFullscreen ? 'Exit full screen' : 'Full-screen preview'}
              className="p-1.5 rounded-md text-[var(--text-secondary)] hover:text-[var(--text-main)] hover:bg-[var(--bg-secondary)] transition-colors"
            >
              {isFullscreen ? (
                <Minimize2 className="h-3.5 w-3.5" />
              ) : (
                <Maximize2 className="h-3.5 w-3.5" />
              )}
            </button>
          </div>
        </div>
        <iframe
          key={refreshTick}
          title={title}
          srcDoc={srcDoc}
          sandbox="allow-scripts"
          style={{ backgroundColor: '#ffffff' }}
          className={cn('w-full border-0', isFullscreen ? 'flex-1 h-full' : 'h-[640px]')}
        />
      </div>
    </div>
  );
}
