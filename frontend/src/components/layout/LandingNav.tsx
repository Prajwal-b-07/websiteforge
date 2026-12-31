'use client';

import { useState } from 'react';
import Link from 'next/link';
import { Zap, Menu, X } from 'lucide-react';
import { useTheme } from '@/context/ThemeContext';
import { ThemeToggle } from '@/components/ui/ThemeToggle';
import { BRANDING } from '@/config/branding';

export function LandingNav() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { publicConfig } = useTheme();

  return (
    <nav className="sticky top-0 z-50 bg-[var(--bg-main)]/85 backdrop-blur-xl border-b border-[var(--border-subtle)] transition-colors duration-300">
      <div className="container-app flex items-center justify-between h-16">
        <Link href="/" className="flex items-center gap-2.5 group">
          <div className="w-8 h-8 bg-gradient-to-br from-[var(--accent-primary)] to-[var(--accent-secondary)] rounded-xl flex items-center justify-center shadow-md shadow-[#7657F6]/20 group-hover:scale-105 transition-transform duration-200">
            <Zap className="h-4 w-4 text-white" />
          </div>
          <span className="font-heading font-bold text-[var(--text-main)] tracking-tight">
            {publicConfig?.app_name || BRANDING.name}
          </span>
        </Link>

        <div className="hidden md:flex items-center gap-7">
          <a href="#features" className="text-sm text-[var(--text-secondary)] hover:text-[var(--accent-primary)] transition-colors">
            Features
          </a>
          <a href="#how-it-works" className="text-sm text-[var(--text-secondary)] hover:text-[var(--accent-primary)] transition-colors">
            How It Works
          </a>
          <a href="#faq" className="text-sm text-[var(--text-secondary)] hover:text-[var(--accent-primary)] transition-colors">
            FAQ
          </a>
        </div>

        <div className="hidden md:flex items-center gap-3">
          <ThemeToggle />
          <Link
            href="/login"
            className="text-sm text-[var(--text-secondary)] hover:text-[var(--text-main)] transition-colors font-medium px-3 py-1.5"
          >
            Sign In
          </Link>
          <Link href="/register" className="btn-primary text-sm">
            Start Building
          </Link>
        </div>

        <div className="flex md:hidden items-center gap-2">
          <ThemeToggle />
          <button
            type="button"
            onClick={() => setMobileOpen(!mobileOpen)}
            className="p-2 rounded-lg text-[var(--text-secondary)] hover:text-[var(--text-main)] hover:bg-[var(--bg-secondary)] transition-colors"
            aria-label="Toggle navigation menu"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-white/10 bg-[#101526]/95 backdrop-blur-xl px-4 py-4 space-y-3 animate-fade-in">
          <a
            href="#features"
            onClick={() => setMobileOpen(false)}
            className="block text-sm text-[#A5AEC4] hover:text-[#00F5FF] py-1.5"
          >
            Features
          </a>
          <a
            href="#how-it-works"
            onClick={() => setMobileOpen(false)}
            className="block text-sm text-[#A5AEC4] hover:text-[#00F5FF] py-1.5"
          >
            How it Works
          </a>
          <a
            href="#stats"
            onClick={() => setMobileOpen(false)}
            className="block text-sm text-[#A5AEC4] hover:text-[#00F5FF] py-1.5"
          >
            Metrics
          </a>
          <div className="py-1.5 flex items-center justify-between">
            <span className="text-sm text-[var(--text-secondary)]">Appearance</span>
            <ThemeToggle showLabel />
          </div>
          <div className="pt-3 border-t border-[var(--border-subtle)] flex flex-col gap-2">
            <Link
              href="/login"
              onClick={() => setMobileOpen(false)}
              className="btn-secondary text-sm text-center"
            >
              Sign In
            </Link>
            <Link
              href="/register"
              onClick={() => setMobileOpen(false)}
              className="btn-primary text-sm text-center"
            >
              Get Started
            </Link>
          </div>
        </div>
      )}
    </nav>
  );
}
