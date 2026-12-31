'use client';

import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { cn, getScoreColor, getScoreLabel } from '@/lib/utils';

interface ScoreGaugeProps {
  score: number;
  label?: string;
  size?: 'sm' | 'md' | 'lg';
  colorOverride?: string;
  showStatus?: boolean;
}

export function ScoreGauge({
  score,
  label,
  size = 'md',
  colorOverride,
  showStatus = true,
}: ScoreGaugeProps) {
  const clamped = Math.min(100, Math.max(0, Math.round(score)));

  const dimensions = {
    sm: { box: 88, radius: 36, stroke: 7, text: 'text-lg' },
    md: { box: 128, radius: 52, stroke: 9, text: 'text-2xl' },
    lg: { box: 164, radius: 68, stroke: 11, text: 'text-3xl' },
  }[size];

  const circumference = 2 * Math.PI * dimensions.radius;
  const strokeDashoffset = circumference - (clamped / 100) * circumference;
  const strokeColor = colorOverride || getScoreColor(clamped);
  const center = dimensions.box / 2;

  return (
    <div className="flex flex-col items-center gap-2.5">
      <div
        className="relative flex items-center justify-center"
        style={{ width: dimensions.box, height: dimensions.box }}
      >
        <svg
          width={dimensions.box}
          height={dimensions.box}
          className="-rotate-90 transform"
        >
          <circle
            cx={center}
            cy={center}
            r={dimensions.radius}
            fill="transparent"
            stroke="rgba(255,255,255,0.1)"
            strokeWidth={dimensions.stroke}
          />
          <circle
            cx={center}
            cy={center}
            r={dimensions.radius}
            fill="transparent"
            stroke={strokeColor}
            strokeWidth={dimensions.stroke}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
            className="transition-all duration-700 ease-out"
            style={{ filter: `drop-shadow(0 0 8px ${strokeColor}55)` }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <AnimatedCounter
            value={clamped}
            suffix="%"
            className={cn('font-bold font-mono tabular-nums text-[#F5F7FF]', dimensions.text)}
          />
          {showStatus && size !== 'sm' && (
            <span className="text-[11px] font-medium text-[#A5AEC4] mt-0.5">
              {getScoreLabel(clamped)}
            </span>
          )}
        </div>
      </div>
      {label && (
        <span className="text-sm font-heading font-medium text-[#A5AEC4]">{label}</span>
      )}
    </div>
  );
}
