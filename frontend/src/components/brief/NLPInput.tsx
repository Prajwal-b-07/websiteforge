'use client';

import { useState } from 'react';
import { Sparkles, Lightbulb } from 'lucide-react';
import { Textarea } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';

interface NLPInputProps {
  initialText?: string;
  onSubmit: (rawInput: string) => Promise<void>;
  isLoading?: boolean;
}

const EXAMPLE_PROMPT =
  "We run 'GreenLeaf Landscaping' in Portland, Oregon. We specialize in eco-friendly residential garden design, native plant installations, and smart irrigation systems for homeowners. Our brand tone is friendly and trustworthy, and our main goal is to get more consultation bookings and showcase our portfolio.";

export function NLPInput({ initialText = '', onSubmit, isLoading = false }: NLPInputProps) {
  const [rawInput, setRawInput] = useState(initialText);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (rawInput.trim().length < 20) {
      setError('Please provide at least a couple of sentences describing your business.');
      return;
    }
    setError('');
    await onSubmit(rawInput.trim());
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-6 animate-fade-in">
      <Textarea
        label="Describe your business in your own words..."
        rows={8}
        value={rawInput}
        onChange={(e) => {
          setRawInput(e.target.value);
          if (error) setError('');
        }}
        placeholder="Tell us your business name, what you do, who your customers are, where you operate, your brand personality, and what you want your website to achieve..."
        error={error}
        charCount
        maxCount={2000}
        className="text-sm leading-relaxed"
      />

      {/* Example prompt box */}
      <div className="bg-[#141B2D]/80 border border-[#00F5FF]/25 rounded-xl p-4 backdrop-blur-xl">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2 text-xs font-heading font-semibold text-[#00F5FF] uppercase tracking-wider">
            <Lightbulb className="h-3.5 w-3.5" />
            Example Prompt
          </div>
          <button
            type="button"
            onClick={() => {
              setRawInput(EXAMPLE_PROMPT);
              setError('');
            }}
            className="text-xs font-medium text-[#00F5FF] hover:text-[#67E8F9] underline underline-offset-2 transition-colors"
          >
            Use this example
          </button>
        </div>
        <p className="text-xs text-[#A5AEC4] leading-relaxed">{EXAMPLE_PROMPT}</p>
      </div>

      <div className="flex justify-end pt-2 border-t border-white/10">
        <Button
          type="submit"
          variant="primary"
          size="lg"
          isLoading={isLoading}
          leftIcon={<Sparkles className="h-4 w-4" />}
        >
          {isLoading ? 'Analyzing...' : 'Extract Business Profile'}
        </Button>
      </div>
    </form>
  );
}
