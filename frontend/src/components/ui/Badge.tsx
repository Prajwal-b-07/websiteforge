import { cn } from '@/lib/utils';

type BadgeVariant = 'success' | 'warning' | 'danger' | 'info' | 'default' | 'purple';

interface BadgeProps {
  children: React.ReactNode;
  variant?: BadgeVariant;
  className?: string;
  dot?: boolean;
  numeric?: boolean;
}

export function Badge({ children, variant = 'default', className, dot, numeric }: BadgeProps) {
  const variants = {
    success: 'bg-emerald-500/12 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30',
    warning: 'bg-amber-500/12 text-amber-700 dark:text-amber-400 border border-amber-500/30',
    danger: 'bg-red-500/12 text-red-600 dark:text-red-400 border border-red-500/30',
    info: 'bg-[var(--accent-primary)]/12 text-[var(--accent-primary)] border border-[var(--accent-primary)]/30',
    default: 'bg-[var(--bg-secondary)] text-[var(--text-secondary)] border border-[var(--border-subtle)]',
    purple: 'bg-violet-500/12 text-violet-700 dark:text-violet-300 border border-violet-500/30',
  };

  const dotColors = {
    success: 'bg-emerald-500',
    warning: 'bg-amber-500',
    danger: 'bg-red-500',
    info: 'bg-[var(--accent-primary)]',
    default: 'bg-[var(--text-secondary)]',
    purple: 'bg-violet-500',
  };

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium transition-colors',
        numeric && 'font-mono tabular-nums',
        variants[variant],
        className
      )}
    >
      {dot && (
        <span className={cn('w-1.5 h-1.5 rounded-full flex-shrink-0', dotColors[variant])} />
      )}
      {children}
    </span>
  );
}
