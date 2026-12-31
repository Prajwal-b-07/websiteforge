'use client';

import { forwardRef, useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { cn } from '@/lib/utils';

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  helperText?: string;
  leftAddon?: React.ReactNode;
  rightAddon?: React.ReactNode;
  showPasswordToggle?: boolean;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  (
    {
      label,
      error,
      helperText,
      leftAddon,
      rightAddon,
      showPasswordToggle = false,
      type,
      className,
      id,
      ...props
    },
    ref
  ) => {
    const [showPassword, setShowPassword] = useState(false);
    const inputId = id || label?.toLowerCase().replace(/\s+/g, '-');
    const isPassword = type === 'password';
    const resolvedType =
      showPasswordToggle && isPassword ? (showPassword ? 'text' : 'password') : type;

    const resolvedRightAddon =
      showPasswordToggle && isPassword ? (
        <button
          type="button"
          onClick={() => setShowPassword((prev) => !prev)}
            className="p-1 rounded text-[var(--text-secondary)] hover:text-[var(--accent-primary)] transition-colors"
            aria-label={showPassword ? 'Hide password' : 'Show password'}
          >
            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        ) : (
          rightAddon
        );

      return (
        <div className="w-full">
          {label && (
            <label
              htmlFor={inputId}
              className="block text-sm font-medium text-[var(--text-main)] mb-1.5"
            >
              {label}
            </label>
          )}
          <div className="relative">
            {leftAddon && (
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-[var(--text-secondary)]">
                {leftAddon}
              </div>
            )}
            <input
              ref={ref}
              id={inputId}
              type={resolvedType}
              className={cn(
                'w-full px-3.5 py-2.5 text-sm border rounded-xl transition-all duration-200',
                'placeholder:text-[var(--text-secondary)]/60 bg-[var(--bg-main)] text-[var(--text-main)]',
                'focus:outline-none focus:ring-2',
                error
                  ? 'border-[#EF4444]/70 focus:border-[#EF4444] focus:ring-[#EF4444]/30'
                  : 'border-[var(--border-subtle)] focus:border-[var(--accent-primary)] focus:ring-[var(--accent-primary)]/25 hover:border-[var(--accent-primary)]/40',
                leftAddon && 'pl-10',
                resolvedRightAddon && 'pr-10',
                className
              )}
              {...props}
            />
            {resolvedRightAddon && (
              <div className="absolute inset-y-0 right-0 pr-3 flex items-center text-[var(--text-secondary)]">
                {resolvedRightAddon}
              </div>
            )}
          </div>
          {error && (
            <p className="mt-1.5 text-xs text-[#EF4444] flex items-center gap-1">
              <span>⚠</span> {error}
            </p>
          )}
          {helperText && !error && (
            <p className="mt-1.5 text-xs text-[var(--text-secondary)]">{helperText}</p>
          )}
        </div>
      );
  }
);

Input.displayName = 'Input';

interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
  helperText?: string;
  charCount?: boolean;
  maxCount?: number;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ label, error, helperText, charCount, maxCount, className, id, value, ...props }, ref) => {
    const inputId = id || label?.toLowerCase().replace(/\s+/g, '-');
    const currentLen = typeof value === 'string' ? value.length : 0;

    return (
      <div className="w-full">
        {label && (
          <label
            htmlFor={inputId}
            className="block text-sm font-medium text-[var(--text-main)] mb-1.5"
          >
            {label}
          </label>
        )}
        <textarea
          ref={ref}
          id={inputId}
          value={value}
          className={cn(
            'w-full px-3.5 py-2.5 text-sm border rounded-xl transition-all duration-200',
            'placeholder:text-[var(--text-secondary)]/60 bg-[var(--bg-main)] text-[var(--text-main)] resize-none',
            'focus:outline-none focus:ring-2',
            error
              ? 'border-[#EF4444]/70 focus:border-[#EF4444] focus:ring-[#EF4444]/30'
              : 'border-[var(--border-subtle)] focus:border-[var(--accent-primary)] focus:ring-[var(--accent-primary)]/25 hover:border-[var(--accent-primary)]/40',
            className
          )}
          {...props}
        />
        <div className="flex justify-between mt-1.5">
          <div>
            {error && (
              <p className="text-xs text-[#EF4444] flex items-center gap-1">
                <span>⚠</span> {error}
              </p>
            )}
            {helperText && !error && (
              <p className="text-xs text-[#A5AEC4]/80">{helperText}</p>
            )}
          </div>
          {charCount && maxCount && (
            <p
              className={cn(
                'font-mono text-xs',
                currentLen > maxCount ? 'text-[#EF4444]' : 'text-[#A5AEC4]'
              )}
            >
              {currentLen}/{maxCount}
            </p>
          )}
        </div>
      </div>
    );
  }
);

Textarea.displayName = 'Textarea';
