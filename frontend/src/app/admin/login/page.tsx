'use client';

import { useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { Shield, Mail, Lock, ArrowLeft, AlertTriangle } from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';

const Auth3DBackdrop = dynamic(
  () => import('@/components/three/Auth3DBackdrop').then((m) => m.Auth3DBackdrop),
  { ssr: false }
);

const adminLoginSchema = z.object({
  email: z.string().email('Please enter a valid admin email address'),
  password: z.string().min(1, 'Password is required'),
});

type AdminLoginValues = z.infer<typeof adminLoginSchema>;

export default function AdminLoginPage() {
  const { adminLogin } = useAuth();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<AdminLoginValues>({
    resolver: zodResolver(adminLoginSchema),
    defaultValues: {
      email: '',
      password: '',
    },
  });

  const onSubmit = async (values: AdminLoginValues) => {
    setIsSubmitting(true);
    setServerError(null);
    try {
      await adminLogin(values);
      toast.success('Admin session authenticated.');
    } catch (err: unknown) {
      const axiosErr = err as {
        response?: { status?: number; data?: { detail?: string } };
        message?: string;
      };
      const status = axiosErr?.response?.status;
      const detail = axiosErr?.response?.data?.detail;
      if (status === 429) {
        setServerError(detail || 'Too many failed login attempts. Account temporarily locked.');
      } else if (status === 403) {
        setServerError(detail || 'Access denied: Administrator role required.');
      } else if (status === 401) {
        setServerError(detail || 'Invalid administrator email or password.');
      } else {
        setServerError(detail || axiosErr?.message || 'Unable to sign in to Admin Control.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#080B14] text-[#F5F7FF] flex items-center justify-center p-4 relative overflow-hidden">
      <Auth3DBackdrop />

      <div className="relative z-10 w-full max-w-md space-y-6 animate-fade-in">
        <div className="text-center space-y-2">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-gradient-to-br from-[#A855F7] via-[#2979FF] to-[#00F5FF] flex items-center justify-center shadow-xl shadow-[#A855F7]/30">
            <Shield className="h-7 w-7 text-[#F5F7FF]" />
          </div>
          <p className="text-xs font-mono uppercase tracking-[0.2em] text-[#00F5FF]">
            Restricted Control Plane
          </p>
          <h1 className="text-3xl font-heading font-bold text-[#F5F7FF] tracking-tight">
            Admin Control Login
          </h1>
          <p className="text-sm text-[#A5AEC4]">
            Sign in with your administrator credentials to manage WebsiteForge.
          </p>
        </div>

        <div className="bg-[#141B2D]/80 backdrop-blur-xl border border-white/10 rounded-2xl p-6 sm:p-8 shadow-2xl shadow-black/50 space-y-5">
          {serverError && (
            <div
              role="alert"
              className="p-3.5 rounded-xl bg-[#EF4444]/15 border border-[#EF4444]/40 flex items-start gap-2.5 text-xs text-[#F5F7FF]"
            >
              <AlertTriangle className="h-4 w-4 text-[#EF4444] flex-shrink-0 mt-0.5" />
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <Input
              label="Administrator Email"
              type="email"
              placeholder="admin@yourdomain.com"
              autoComplete="email"
              leftAddon={<Mail className="h-4 w-4" />}
              error={errors.email?.message}
              {...register('email')}
            />

            <Input
              label="Password"
              type="password"
              placeholder="Enter administrator password"
              autoComplete="current-password"
              showPasswordToggle
              leftAddon={<Lock className="h-4 w-4" />}
              error={errors.password?.message}
              {...register('password')}
            />

            <Button
              type="submit"
              variant="primary"
              size="lg"
              isLoading={isSubmitting}
              className="w-full mt-2"
            >
              {isSubmitting ? 'Verifying Credentials...' : 'Sign In to Admin Control'}
            </Button>
          </form>
        </div>

        <div className="text-center">
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 text-xs text-[#A5AEC4] hover:text-[#00F5FF] transition-colors"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Standard User Login
          </Link>
        </div>
      </div>
    </div>
  );
}
