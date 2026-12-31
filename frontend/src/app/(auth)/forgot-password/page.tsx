'use client';

import { useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Zap, ArrowLeft, MailCheck } from 'lucide-react';
import { auth as authApi } from '@/lib/api';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';

const Auth3DBackdrop = dynamic(
  () => import('@/components/three/Auth3DBackdrop').then((m) => m.Auth3DBackdrop),
  { ssr: false }
);

const forgotSchema = z.object({
  email: z.string().email('Please enter a valid email address'),
});

type ForgotFormData = z.infer<typeof forgotSchema>;

export default function ForgotPasswordPage() {
  const [isLoading, setIsLoading] = useState(false);
  const [submittedMsg, setSubmittedMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState('');

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ForgotFormData>({
    resolver: zodResolver(forgotSchema),
  });

  const onSubmit = async (data: ForgotFormData) => {
    setIsLoading(true);
    setErrorMsg('');
    try {
      const res = await authApi.forgotPassword(data.email.trim());
      setSubmittedMsg(
        res.data.message ||
          'If an account with that email exists, password reset instructions have been generated.'
      );
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMsg(detail || 'Unable to process reset request right now.');
    } finally {
      setIsLoading(false);
    }
  };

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
            Reset your password
          </h1>
          <p className="mt-1.5 text-sm text-[#A5AEC4]">
            Enter your account email to generate a 30-minute reset token
          </p>
        </div>

        <div className="glass-panel neon-border rounded-2xl p-7 sm:p-8">
          {errorMsg && (
            <div
              role="alert"
              className="mb-4 p-3 bg-[#EF4444]/15 border border-[#EF4444]/35 rounded-lg text-sm text-[#EF4444]"
            >
              {errorMsg}
            </div>
          )}

          {submittedMsg ? (
            <div className="text-center space-y-4">
              <div className="w-12 h-12 rounded-2xl bg-[#39FF88]/15 border border-[#39FF88]/35 flex items-center justify-center mx-auto">
                <MailCheck className="h-6 w-6 text-[#39FF88]" />
              </div>
              <p className="text-sm text-[#F5F7FF] leading-relaxed">{submittedMsg}</p>
              <p className="text-xs text-[#A5AEC4]">
                Already have your reset token? Proceed to enter your token and new password.
              </p>
              <Link href="/reset-password" className="block">
                <Button variant="primary" className="w-full">
                  Enter Reset Token
                </Button>
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
              <Input
                label="Email address"
                type="email"
                placeholder="you@example.com"
                autoComplete="email"
                error={errors.email?.message}
                {...register('email')}
              />

              <Button type="submit" variant="primary" className="w-full" isLoading={isLoading} size="lg">
                Request Reset Link
              </Button>
            </form>
          )}
        </div>

        <p className="text-center mt-6 text-sm text-[#A5AEC4]">
          <Link href="/login" className="inline-flex items-center gap-1.5 text-[#00F5FF] hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
          </Link>
        </p>
      </div>
    </div>
  );
}
