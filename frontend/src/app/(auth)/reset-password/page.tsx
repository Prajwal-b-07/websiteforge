'use client';

import { Suspense, useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { Zap, ArrowLeft, CheckCircle2 } from 'lucide-react';
import { auth as authApi } from '@/lib/api';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';

const Auth3DBackdrop = dynamic(
  () => import('@/components/three/Auth3DBackdrop').then((m) => m.Auth3DBackdrop),
  { ssr: false }
);

const resetSchema = z
  .object({
    token: z.string().min(8, 'Reset token is required'),
    new_password: z.string().min(8, 'New password must be at least 8 characters'),
    confirm_password: z.string(),
  })
  .refine((d) => d.new_password === d.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  });

type ResetFormData = z.infer<typeof resetSchema>;

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialToken = searchParams.get('token') || '';

  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [done, setDone] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ResetFormData>({
    resolver: zodResolver(resetSchema),
    defaultValues: { token: initialToken },
  });

  const onSubmit = async (data: ResetFormData) => {
    setIsLoading(true);
    setErrorMsg('');
    try {
      await authApi.resetPassword({
        token: data.token.trim(),
        new_password: data.new_password,
      });
      setDone(true);
      toast.success('Password reset successfully!');
      setTimeout(() => router.push('/login'), 1500);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Invalid or expired password reset token.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="glass-panel neon-border rounded-2xl p-7 sm:p-8">
      {errorMsg && (
        <div
          role="alert"
          className="mb-4 p-3 bg-[#EF4444]/15 border border-[#EF4444]/35 rounded-lg text-sm text-[#EF4444]"
        >
          {errorMsg}
        </div>
      )}

      {done ? (
        <div className="text-center space-y-4">
          <div className="w-12 h-12 rounded-2xl bg-[#39FF88]/15 border border-[#39FF88]/35 flex items-center justify-center mx-auto">
            <CheckCircle2 className="h-6 w-6 text-[#39FF88]" />
          </div>
          <p className="text-sm text-[#F5F7FF]">
            Your password has been updated. Redirecting to Sign In...
          </p>
          <Link href="/login" className="block">
            <Button variant="primary" className="w-full">
              Go to Sign In
            </Button>
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <Input
            label="Reset Token"
            type="text"
            placeholder="Paste your reset token"
            error={errors.token?.message}
            {...register('token')}
          />

          <Input
            label="New Password"
            type="password"
            showPasswordToggle
            placeholder="••••••••"
            autoComplete="new-password"
            error={errors.new_password?.message}
            {...register('new_password')}
          />

          <Input
            label="Confirm New Password"
            type="password"
            showPasswordToggle
            placeholder="••••••••"
            autoComplete="new-password"
            error={errors.confirm_password?.message}
            {...register('confirm_password')}
          />

          <Button type="submit" variant="primary" className="w-full mt-2" isLoading={isLoading} size="lg">
            Reset Password
          </Button>
        </form>
      )}
    </div>
  );
}

export default function ResetPasswordPage() {
  return (
    <div className="min-h-screen bg-[var(--bg-main)] text-[#F5F7FF] flex items-center justify-center p-4 sm:p-6 relative overflow-hidden">
      <Auth3DBackdrop />

      <div className="w-full max-w-sm relative z-10 page-enter">
        <div className="text-center mb-8">
          <Link href="/" className="inline-flex items-center gap-2.5 group">
            <div className="w-10 h-10 bg-gradient-to-br from-[#2979FF] via-[#00F5FF] to-[#A855F7] rounded-xl flex items-center justify-center shadow-lg shadow-[#2979FF]/25">
              <Zap className="h-5 w-5 text-[#F5F7FF]" />
            </div>
            <span className="font-heading font-bold text-[#F5F7FF] text-lg tracking-tight">
              WebsiteForge
            </span>
          </Link>
          <h1 className="font-heading mt-6 text-2xl font-bold text-[#F5F7FF]">
            Set a new password
          </h1>
          <p className="mt-1.5 text-sm text-[#A5AEC4]">
            Enter your single-use token and choose a strong new password
          </p>
        </div>

        <Suspense fallback={<div className="glass-panel rounded-2xl p-8 text-center text-sm text-[#A5AEC4]">Loading...</div>}>
          <ResetPasswordForm />
        </Suspense>

        <p className="text-center mt-6 text-sm text-[#A5AEC4]">
          <Link href="/login" className="inline-flex items-center gap-1.5 text-[#00F5FF] hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
          </Link>
        </p>
      </div>
    </div>
  );
}
