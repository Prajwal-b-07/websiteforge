import { cn } from '@/lib/utils';

interface ProgressProps {
  value: number; // 0-100
  max?: number;
  size?: 'sm' | 'md' | 'lg';
  color?: 'primary' | 'success' | 'warning' | 'danger' | 'auto';
  label?: string;
  showValue?: boolean;
  className?: string;
  animated?: boolean;
}

export function Progress({
  value,
  max = 100,
  size = 'md',
  color = 'primary',
  label,
  showValue = false,
  className,
  animated = false,
}: ProgressProps) {
  const pct = Math.min(100, Math.max(0, (value / max) * 100));

  const getAutoColor = (p: number) => {
    if (p >= 70) return 'bg-[#39FF88]';
    if (p >= 40) return 'bg-[#F59E0B]';
    return 'bg-[#EF4444]';
  };

  const colors = {
    primary: 'bg-gradient-to-r from-[var(--primary-blue)] to-[var(--electric-cyan)]',
    success: 'bg-[#39FF88]',
    warning: 'bg-[#F59E0B]',
    danger: 'bg-[#EF4444]',
    auto: getAutoColor(pct),
  };

  const sizes = {
    sm: 'h-1.5',
    md: 'h-2.5',
    lg: 'h-4',
  };

  return (
    <div className={cn('w-full', className)}>
      {(label || showValue) && (
        <div className="flex justify-between items-center mb-1.5">
          {label && <span className="text-sm text-[#A5AEC4]">{label}</span>}
          {showValue && (
            <span className="font-mono tabular-nums text-sm font-medium text-[#F5F7FF]">
              {Math.round(pct)}%
            </span>
          )}
        </div>
      )}
      <div className={cn('w-full bg-[#080B14] border border-white/10 rounded-full overflow-hidden', sizes[size])}>
        <div
          className={cn(
            'h-full rounded-full transition-all duration-500 ease-out',
            colors[color],
            animated && 'animate-pulse-slow'
          )}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
