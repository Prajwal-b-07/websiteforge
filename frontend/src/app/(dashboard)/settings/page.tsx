'use client';

import { useState, useEffect } from 'react';
import toast from 'react-hot-toast';
import { User, Lock, AlertTriangle, Save, Trash2, Palette } from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { ConfirmModal } from '@/components/ui/Modal';
import { ThemeCustomizer } from '@/components/theme/ThemeCustomizer';
import { ThemeToggle } from '@/components/ui/ThemeToggle';

export default function SettingsPage() {
  const { user, updateProfile, changePassword, deleteAccount } = useAuth();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [savingPassword, setSavingPassword] = useState(false);

  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    if (user) {
      setFullName(user.full_name || '');
      setEmail(user.email || '');
    }
  }, [user]);

  const getErrorMessage = (err: unknown, fallback: string) => {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
    return fallback;
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fullName.trim() || !email.trim()) {
      toast.error('Name and email are required.');
      return;
    }
    setSavingProfile(true);
    try {
      await updateProfile({ full_name: fullName.trim(), email: email.trim() });
      toast.success('Profile updated!');
    } catch (err) {
      toast.error(getErrorMessage(err, 'Failed to update profile.'));
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentPassword) {
      toast.error('Please enter your current password.');
      return;
    }
    if (newPassword.length < 8) {
      toast.error('New password must be at least 8 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      toast.error('New passwords do not match.');
      return;
    }
    setSavingPassword(true);
    try {
      const res = await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      toast.success(res.message || 'Password updated successfully!');
    } catch (err) {
      toast.error(getErrorMessage(err, 'Failed to update password.'));
    } finally {
      setSavingPassword(false);
    }
  };

  const handleDeleteAccount = async () => {
    setIsDeleting(true);
    try {
      await deleteAccount();
      setDeleteModalOpen(false);
      toast.success('Account deleted.');
    } catch (err) {
      toast.error(getErrorMessage(err, 'Failed to delete account.'));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[var(--text-main)]">
          Account &amp; Theme Settings
        </h1>
        <p className="text-sm text-[var(--text-secondary)] mt-1.5 leading-relaxed">
          Manage your profile, security credentials, and Light/Dark workspace theme.
        </p>
      </div>

      {/* App Appearance (Light / Dark Mode) */}
      <Card
        title="Appearance"
        description="Switch between Pearl Light and Midnight Dark mode across the WebsiteForge interface. Generated websites preserve their own independent styles."
        headerAction={<ThemeToggle showLabel />}
      >
        <p className="text-xs text-[var(--text-secondary)]">
          Your theme preference is saved automatically to your browser and synced to your account profile.
        </p>
      </Card>

      {/* Inline Theme Studio */}
      <Card
        title="Theme Studio"
        description="Customize your personal workspace palette and neon glow intensity without affecting other users."
        headerAction={<Palette className="h-5 w-5 text-[#A855F7]" />}
      >
        <ThemeCustomizer embedded />
      </Card>

      {/* Profile Section */}
      <Card
        title="Profile Information"
        description="Update your display name and account email address."
        headerAction={<User className="h-5 w-5 text-[#00F5FF]" />}
      >
        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Full Name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Your full name"
            />
            <Input
              label="Email Address"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
            />
          </div>
          <div className="flex justify-end pt-2">
            <Button
              type="submit"
              variant="primary"
              isLoading={savingProfile}
              leftIcon={<Save className="h-4 w-4" />}
            >
              Save Profile
            </Button>
          </div>
        </form>
      </Card>

      {/* Change Password */}
      <Card
        title="Change Password"
        description="Use a strong password with at least 8 characters."
        headerAction={<Lock className="h-5 w-5 text-[#2979FF]" />}
      >
        <form onSubmit={handleChangePassword} className="space-y-4">
          <Input
            label="Current Password"
            type="password"
            showPasswordToggle
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            placeholder="••••••••"
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="New Password"
              type="password"
              showPasswordToggle
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="••••••••"
            />
            <Input
              label="Confirm New Password"
              type="password"
              showPasswordToggle
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="••••••••"
            />
          </div>
          <div className="flex justify-end pt-2">
            <Button
              type="submit"
              variant="secondary"
              isLoading={savingPassword}
              leftIcon={<Save className="h-4 w-4" />}
            >
              Update Password
            </Button>
          </div>
        </form>
      </Card>

      {/* Danger Zone */}
      <Card
        title="Danger Zone"
        description="Permanently delete your account and all generated website projects."
        className="border-[#EF4444]/40"
        headerAction={<AlertTriangle className="h-5 w-5 text-[#EF4444]" />}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 bg-[#EF4444]/10 rounded-xl border border-[#EF4444]/25">
          <div>
            <p className="font-heading text-sm font-semibold text-[#F5F7FF]">Delete Account</p>
            <p className="text-xs text-[#A5AEC4] mt-1 leading-relaxed">
              Once deleted, your projects, pages, and analysis reports cannot be recovered.
            </p>
          </div>
          <Button
            variant="danger"
            onClick={() => setDeleteModalOpen(true)}
            leftIcon={<Trash2 className="h-4 w-4" />}
          >
            Delete Account
          </Button>
        </div>
      </Card>

      <ConfirmModal
        isOpen={deleteModalOpen}
        onClose={() => setDeleteModalOpen(false)}
        onConfirm={handleDeleteAccount}
        title="Delete your account?"
        description="This action cannot be undone. All of your projects and generated websites will be permanently removed."
        confirmLabel="Yes, Delete Account"
        confirmVariant="danger"
        isLoading={isDeleting}
      />
    </div>
  );
}
