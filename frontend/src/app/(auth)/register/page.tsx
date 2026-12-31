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

const registerSchema = z
  .object({
    full_name: z.string().min(2, 'Full name must be at least 2 characters'),
    email: z.string().email('Please enter a valid email address'),
    password: z
      .string()
      .min(8, 'Password must be at least 8 characters')
      .regex(/[A-Z]/, 'Must contain at least one uppercase letter')
      .regex(/[0-9]/, 'Must contain at least one number'),
    confirm_password: z.string(),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  });

type RegisterFormData = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const { register: registerUser, isLoading } = useAuth();
  const [authError, setAuthError] = useState('');

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RegisterFormData>({
    resolver: zodResolver(registerSchema),
  });

  const onSubmit = async (data: RegisterFormData) => {
    setAuthError('');
    try {
      await registerUser({
        full_name: data.full_name,
        email: data.email,
        password: data.password,
      });
    } catch (err: unknown) {
      const axiosErr = err as {
        response?: { data?: { detail?: string } };
        message?: string;
      };
      if (!axiosErr?.response) {
        setAuthError(
          'Unable to reach the backend server. Please ensure the API is running on port 8000.'
        );
      } else {
        setAuthError(
          axiosErr.response.data?.detail ||
            'Registration failed. Please check your details and try again.'
        );
      }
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
            Create your account
          </h1>
          <p className="mt-1.5 text-sm text-[#A5AEC4]">
            Start building AI-optimized websites in minutes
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

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <Input
              label="Full Name"
              type="text"
              placeholder="John Smith"
              autoComplete="name"
              error={errors.full_name?.message}
              {...register('full_name')}
            />

            <Input
              label="Email address"
              type="email"
              placeholder="you@example.com"
              autoComplete="email"
              error={errors.email?.message}
              {...register('email')}
            />

            <Input
              label="Password"
              type="password"
              showPasswordToggle
              placeholder="••••••••"
              autoComplete="new-password"
              error={errors.password?.message}
              {...register('password')}
            />

            <Input
              label="Confirm Password"
              type="password"
              showPasswordToggle
              placeholder="••••••••"
              autoComplete="new-password"
              error={errors.confirm_password?.message}
              {...register('confirm_password')}
            />

            <Button
              type="submit"
              variant="primary"
              className="w-full mt-2"
              isLoading={isLoading}
              size="lg"
            >
              Create Account
            </Button>
          </form>

          <p className="text-xs text-[#A5AEC4]/80 text-center mt-4 leading-relaxed">
            By signing up, you agree to our Terms of Service and Privacy Policy.
          </p>
        </div>

        <p className="text-center mt-6 text-sm text-[#A5AEC4]">
          Already have an account?{' '}
          <Link href="/login" className="text-[#00F5FF] font-medium hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
