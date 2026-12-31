import { cn } from '@/lib/utils';

interface CardProps {
  children: React.ReactNode;
  title?: string;
  description?: string;
  className?: string;
  padding?: 'none' | 'sm' | 'md' | 'lg';
  shadow?: 'none' | 'sm' | 'md' | 'lg';
  hover?: boolean;
  headerAction?: React.ReactNode;
}

export function Card({
  children,
  title,
  description,
  className,
  padding = 'md',
  shadow = 'sm',
  hover = false,
  headerAction,
}: CardProps) {
  const paddings = {
    none: '',
    sm: 'p-4',
    md: 'p-6',
    lg: 'p-8',
  };

  const shadows = {
    none: '',
    sm: 'shadow-[var(--shadow-card)]',
    md: 'shadow-[var(--shadow-elevated)]',
    lg: 'shadow-[var(--shadow-elevated)]',
  };

  return (
    <div
      className={cn(
        'bg-[var(--bg-card)]/90 backdrop-blur-xl rounded-2xl border border-[var(--border-subtle)] transition-all duration-200',
        shadows[shadow],
        hover &&
          'hover:border-[var(--accent-primary)]/45 hover:shadow-[var(--shadow-elevated)] hover:-translate-y-0.5 cursor-pointer',
        className
      )}
    >
      {(title || description || headerAction) && (
        <div
          className={cn(
            'flex items-start justify-between',
            paddings[padding],
            children && 'border-b border-[var(--border-subtle)] pb-4'
          )}
        >
          <div>
            {title && (
              <h3 className="font-heading text-base font-semibold tracking-tight text-[var(--text-main)]">
                {title}
              </h3>
            )}
            {description && (
              <p className="mt-1 text-sm text-[var(--text-secondary)]">{description}</p>
            )}
          </div>
          {headerAction && <div className="ml-4 flex-shrink-0">{headerAction}</div>}
        </div>
      )}
      {children && (
        <div className={cn(title || description ? '' : paddings[padding], title && paddings[padding])}>
          {children}
        </div>
      )}
    </div>
  );
}

export function CardBody({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn('p-6', className)}>{children}</div>;
}
