'use client';

import { useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Zap } from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';

const Auth3DBackdrop = dynamic(
  () => import('@/components/three/Auth3DBackdrop').then((m) => m.Auth3DBackdrop),
  { ssr: false }
);

const loginSchema = z.object({
  email: z.string().email('Please enter a valid email address'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
});

type LoginFormData = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const { login, isLoading } = useAuth();
  const [authError, setAuthError] = useState('');

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (data: LoginFormData) => {
    setAuthError('');
    try {
      await login(data);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setAuthError(detail || 'Invalid email or password. Please try again.');
    }
  };

  return (
    <div className="min-h-screen bg-[var(--bg-main)] text-[#F5F7FF] flex items-center justify-center p-4 sm:p-6 relative overflow-hidden">
      <Auth3DBackdrop />

      <div className="w-full max-w-sm relative z-10 page-enter">
        <div className="text-center mb-8">
          <Link href="/" className="inline-flex items-center gap-2.5 group">
            <div className="w-10 h-10 bg-gradient-to-br from-[#2979FF] via-[#00F5FF] to-[#A855F7] rounded-xl flex items-center justify-center shadow-lg shadow-[#2979FF]/25 group-hover:scale-105 transition-transform">
              <Zap className="h-5 w-5 text-[#F5F7FF]" />
            </div>
            <span className="font-heading font-bold text-[#F5F7FF] text-lg tracking-tight">
              WebsiteForge
            </span>
          </Link>
          <h1 className="font-heading mt-6 text-2xl font-bold text-[#F5F7FF] tracking-tight">
            Welcome back
          </h1>
          <p className="mt-1.5 text-sm text-[#A5AEC4]">
            Sign in to access your AI website workspace
          </p>
        </div>

        <div className="glass-panel neon-border rounded-2xl p-7 sm:p-8">
          {authError && (
            <div
              role="alert"
              className="mb-5 p-3 bg-[#EF4444]/15 border border-[#EF4444]/35 rounded-lg text-sm text-[#EF4444]"
            >
              {authError}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            <Input
              label="Email address"
              type="email"
              placeholder="you@example.com"
              autoComplete="email"
              error={errors.email?.message}
              {...register('email')}
            />

            <div>
              <Input
                label="Password"
                type="password"
                showPasswordToggle
                placeholder="••••••••"
                autoComplete="current-password"
                error={errors.password?.message}
                {...register('password')}
              />
              <div className="flex justify-end mt-1.5">
                <Link
                  href="/forgot-password"
                  className="text-xs text-[#00F5FF] hover:underline"
                >
                  Forgot password?
                </Link>
              </div>
            </div>

            <Button
              type="submit"
              variant="primary"
              className="w-full"
              isLoading={isLoading}
              size="lg"
            >
              Sign In
            </Button>
          </form>
        </div>

        <p className="text-center mt-6 text-sm text-[#A5AEC4]">
          Don&apos;t have an account?{' '}
          <Link href="/register" className="text-[#00F5FF] font-medium hover:underline">
            Create one free
          </Link>
        </p>
      </div>
    </div>
  );
}
