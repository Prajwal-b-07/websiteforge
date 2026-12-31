'use client';

import { Input, Textarea } from '@/components/ui/Input';
import { cn } from '@/lib/utils';

interface MetadataEditorProps {
  metaTitle: string;
  metaDescription: string;
  onMetaTitleChange: (value: string) => void;
  onMetaDescriptionChange: (value: string) => void;
}

export function MetadataEditor({
  metaTitle,
  metaDescription,
  onMetaTitleChange,
  onMetaDescriptionChange,
}: MetadataEditorProps) {
  const titleLen = metaTitle.length;
  const descLen = metaDescription.length;
  const isDescTooLong = descLen > 160;
  const isTitleTooLong = titleLen > 60;

  return (
    <div className="space-y-4">
      <div>
        <div className="flex items-center justify-between mb-1.5">
          <label
            htmlFor="meta-title"
            className="block text-sm font-medium text-[#A5AEC4]"
          >
            Meta Title
          </label>
          <span
            className={cn(
              'text-xs font-mono tabular-nums font-medium',
              isTitleTooLong ? 'text-[#EF4444]' : 'text-[#A5AEC4]'
            )}
          >
            {titleLen}/60 chars
          </span>
        </div>
        <Input
          id="meta-title"
          value={metaTitle}
          onChange={(e) => onMetaTitleChange(e.target.value)}
          placeholder="Enter SEO page title..."
          error={isTitleTooLong ? 'Recommended max length is 60 characters' : undefined}
        />
      </div>

      <div>
        <div className="flex items-center justify-between mb-1.5">
          <label
            htmlFor="meta-description"
            className="block text-sm font-medium text-[#A5AEC4]"
          >
            Meta Description
          </label>
          <span
            className={cn(
              'text-xs font-mono tabular-nums font-medium',
              isDescTooLong ? 'text-[#EF4444] font-semibold' : 'text-[#A5AEC4]'
            )}
          >
            {descLen}/160 chars
          </span>
        </div>
        <Textarea
          id="meta-description"
          rows={3}
          value={metaDescription}
          onChange={(e) => onMetaDescriptionChange(e.target.value)}
          placeholder="Enter a compelling search engine description (120-160 characters)..."
          className={cn(isDescTooLong && 'border-[#EF4444]/70 focus:ring-[#EF4444]')}
        />
        {isDescTooLong && (
          <p className="mt-1 text-xs text-[#EF4444]">
            Meta description exceeds 160 characters and may be truncated in search results.
          </p>
        )}
      </div>
    </div>
  );
}
