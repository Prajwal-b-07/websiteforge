'use client';

import { useState, useMemo } from 'react';
import { Code2, Type } from 'lucide-react';
import { Textarea } from '@/components/ui/Input';
import { cn } from '@/lib/utils';

interface TextSection {
  id: string;
  tag: string;
  label: string;
  text: string;
}

interface PageEditorProps {
  htmlContent: string;
  onChange: (newHtml: string) => void;
}

function extractSections(html: string): TextSection[] {
  if (typeof window === 'undefined' || !html) return [];
  try {
    const parser = new DOMParser();
    const doc = parser.parseFromString(html, 'text/html');
    const elements = doc.querySelectorAll('h1, h2, h3, p');
    const sections: TextSection[] = [];

    elements.forEach((el, index) => {
      const text = el.textContent?.trim() || '';
      if (text) {
        const tag = el.tagName.toLowerCase();
        const labelMap: Record<string, string> = {
          h1: 'Main Heading (H1)',
          h2: 'Section Heading (H2)',
          h3: 'Subheading (H3)',
          p: 'Paragraph',
        };
        sections.push({
          id: `${tag}-${index}`,
          tag,
          label: `${labelMap[tag] || tag.toUpperCase()} #${index + 1}`,
          text,
        });
      }
    });

    return sections;
  } catch {
    return [];
  }
}

export function PageEditor({ htmlContent, onChange }: PageEditorProps) {
  const [mode, setMode] = useState<'sections' | 'html'>('sections');

  const sections = useMemo(() => extractSections(htmlContent), [htmlContent]);

  const handleSectionChange = (index: number, newText: string) => {
    if (typeof window === 'undefined' || !htmlContent) return;
    try {
      const parser = new DOMParser();
      const doc = parser.parseFromString(htmlContent, 'text/html');
      const elements = Array.from(doc.querySelectorAll('h1, h2, h3, p')).filter(
        (el) => (el.textContent?.trim() || '').length > 0
      );
      if (elements[index]) {
        elements[index].textContent = newText;
        onChange('<!DOCTYPE html>\n' + doc.documentElement.outerHTML);
      }
    } catch {
      // Fallback ignored
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <span className="text-sm font-heading font-semibold text-[#F5F7FF]">Page Content</span>
        <div className="inline-flex bg-[#080B14]/90 p-0.5 rounded-lg border border-white/10">
          <button
            type="button"
            onClick={() => setMode('sections')}
            className={cn(
              'flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors',
              mode === 'sections'
                ? 'bg-[#141B2D] text-[#00F5FF] border border-[#00F5FF]/35 shadow-sm'
                : 'text-[#A5AEC4] hover:text-[#F5F7FF]'
            )}
          >
            <Type className="h-3.5 w-3.5" />
            Sections
          </button>
          <button
            type="button"
            onClick={() => setMode('html')}
            className={cn(
              'flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors',
              mode === 'html'
                ? 'bg-[#141B2D] text-[#00F5FF] border border-[#00F5FF]/35 shadow-sm'
                : 'text-[#A5AEC4] hover:text-[#F5F7FF]'
            )}
          >
            <Code2 className="h-3.5 w-3.5" />
            HTML
          </button>
        </div>
      </div>

      {mode === 'sections' ? (
        sections.length > 0 ? (
          <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
            {sections.map((section, idx) => (
              <Textarea
                key={section.id}
                label={section.label}
                rows={section.tag === 'p' ? 3 : 2}
                value={section.text}
                onChange={(e) => handleSectionChange(idx, e.target.value)}
              />
            ))}
          </div>
        ) : (
          <div className="p-4 bg-[#080B14]/75 rounded-lg border border-white/10 text-xs text-[#A5AEC4]">
            No structured text sections detected. Switch to HTML mode to edit directly.
          </div>
        )
      ) : (
        <Textarea
          label="Raw HTML Source"
          rows={14}
          value={htmlContent}
          onChange={(e) => onChange(e.target.value)}
          className="font-mono text-xs"
        />
      )}
    </div>
  );
}
