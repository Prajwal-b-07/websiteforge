'use client';

import { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import {
  Palette,
  Plus,
  Edit3,
  Trash2,
  CheckCircle2,
  Star,
  Info,
  RefreshCw,
} from 'lucide-react';
import { adminApi } from '@/lib/api';
import { Card } from '@/components/ui/Card';
import { Input, Textarea } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Modal, ConfirmModal } from '@/components/ui/Modal';
import { SkeletonCard } from '@/components/ui/Skeleton';
import type { PlatformTheme } from '@/types';

interface ThemeFormState {
  name: string;
  description: string;
  bg_main: string;
  bg_secondary: string;
  bg_card: string;
  primary: string;
  secondary: string;
  accent: string;
  glow_intensity: number;
  headingFont: string;
  sansFont: string;
  monoFont: string;
}

const DEFAULT_FORM: ThemeFormState = {
  name: '',
  description: '',
  bg_main: '#080B14',
  bg_secondary: '#101526',
  bg_card: '#141B2D',
  primary: '#2979FF',
  secondary: '#00F5FF',
  accent: '#A855F7',
  glow_intensity: 0.45,
  headingFont: 'Space Grotesk',
  sansFont: 'Inter',
  monoFont: 'JetBrains Mono',
};

const HEADING_FONTS = ['Space Grotesk', 'Plus Jakarta Sans', 'Outfit', 'Inter'];
const BODY_FONTS = ['Inter', 'DM Sans', 'System UI'];
const MONO_FONTS = ['JetBrains Mono', 'Fira Code', 'Source Code Pro'];

export default function AdminThemesPage() {
  const [themes, setThemes] = useState<PlatformTheme[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingTheme, setEditingTheme] = useState<PlatformTheme | null>(null);
  const [form, setForm] = useState<ThemeFormState>(DEFAULT_FORM);
  const [isSaving, setIsSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState<PlatformTheme | null>(null);

  const fetchThemes = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await adminApi.getThemes();
      setThemes(res.data || []);
    } catch {
      toast.error('Failed to load platform themes.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchThemes();
  }, [fetchThemes]);

  const openCreateModal = () => {
    setEditingTheme(null);
    setForm(DEFAULT_FORM);
    setIsModalOpen(true);
  };

  const openEditModal = (t: PlatformTheme) => {
    const pal = t.palette;
    const fnt = t.fonts;
    setEditingTheme(t);
    setForm({
      name: t.name,
      description: t.description || '',
      bg_main: pal?.bg_main || '#080B14',
      bg_secondary: pal?.bg_secondary || '#101526',
      bg_card: pal?.bg_card || '#141B2D',
      primary: pal?.primary || '#2979FF',
      secondary: pal?.secondary || pal?.electric || '#00F5FF',
      accent: pal?.accent || '#A855F7',
      glow_intensity: typeof pal?.glow_intensity === 'number' ? pal.glow_intensity : 0.45,
      headingFont: fnt?.heading || 'Space Grotesk',
      sansFont: fnt?.sans || 'Inter',
      monoFont: fnt?.mono || 'JetBrains Mono',
    });
    setIsModalOpen(true);
  };

  const handleSaveTheme = async (e: React.FormEvent) => {
    e.preventDefault();
    if (form.name.trim().length < 2) {
      toast.error('Theme name must be at least 2 characters.');
      return;
    }
    setIsSaving(true);
    const payload = {
      name: form.name.trim(),
      description: form.description.trim() || undefined,
      palette: {
        bg_main: form.bg_main,
        bg_secondary: form.bg_secondary,
        bg_card: form.bg_card,
        primary: form.primary,
        secondary: form.secondary,
        accent: form.accent,
        glow_intensity: form.glow_intensity,
      },
      fonts: {
        heading: form.headingFont,
        sans: form.sansFont,
        mono: form.monoFont,
      },
    };
    try {
      if (editingTheme) {
        await adminApi.updateTheme(editingTheme.id, payload);
        toast.success(`Updated theme "${payload.name}".`);
      } else {
        await adminApi.createTheme(payload);
        toast.success(`Created theme "${payload.name}".`);
      }
      setIsModalOpen(false);
      await fetchThemes();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to save theme.';
      toast.error(msg);
    } finally {
      setIsSaving(false);
    }
  };

  const handleSetDefault = async (t: PlatformTheme) => {
    try {
      await adminApi.setDefaultTheme(t.id);
      toast.success(`"${t.name}" is now the default platform theme.`);
      await fetchThemes();
    } catch {
      toast.error('Failed to set default theme.');
    }
  };

  const handleDeleteTheme = async () => {
    if (!confirmDelete) return;
    setIsSaving(true);
    try {
      await adminApi.deleteTheme(confirmDelete.id);
      toast.success(`Deleted theme "${confirmDelete.name}".`);
      setConfirmDelete(null);
      await fetchThemes();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || 'Failed to delete theme.';
      toast.error(msg);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-heading font-bold text-[#F5F7FF]">
            Global Theme Management
          </h1>
          <p className="text-sm text-[#A5AEC4] mt-1">
            Create, customize, and manage platform-wide neon and midnight UI themes.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button
            size="sm"
            variant="secondary"
            onClick={fetchThemes}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Refresh
          </Button>
          <Button
            size="sm"
            variant="primary"
            onClick={openCreateModal}
            leftIcon={<Plus className="h-4 w-4" />}
          >
            Create Theme
          </Button>
        </div>
      </div>

      {/* Preservation Notice */}
      <div className="p-4 rounded-xl bg-[#00F5FF]/10 border border-[#00F5FF]/30 flex items-start gap-3">
        <Info className="h-5 w-5 text-[#00F5FF] flex-shrink-0 mt-0.5" />
        <p className="text-xs sm:text-sm text-[#F5F7FF]">
          Setting a default platform theme applies to new accounts and users who have not customized their look.{' '}
          <span className="text-[#00F5FF] font-medium">
            Users&apos; saved personal theme preferences are always preserved.
          </span>
        </p>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <SkeletonCard />
          <SkeletonCard />
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {themes.map((t) => {
            const pal = t.palette;
            const swatches = [
              pal?.bg_main || '#080B14',
              pal?.bg_card || '#141B2D',
              pal?.primary || '#2979FF',
              pal?.secondary || pal?.electric || '#00F5FF',
              pal?.accent || '#A855F7',
            ];
            return (
              <Card
                key={t.id}
                padding="md"
                className={t.is_default ? 'border-[#00F5FF]/45 shadow-lg shadow-[#00F5FF]/10' : ''}
              >
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Palette className="h-4 w-4 text-[#00F5FF]" />
                        <h3 className="font-heading text-base font-semibold text-[#F5F7FF]">
                          {t.name}
                        </h3>
                        {t.is_default && (
                          <Badge variant="success" dot>
                            Default
                          </Badge>
                        )}
                        {t.is_system && <Badge variant="purple">System</Badge>}
                      </div>
                      {t.description && (
                        <p className="text-xs text-[#A5AEC4] mt-1">{t.description}</p>
                      )}
                    </div>
                  </div>

                  {/* Color Swatch Preview */}
                  <div className="flex items-center gap-2">
                    {swatches.map((hex, i) => (
                      <div key={i} className="flex flex-col items-center gap-1">
                        <span
                          className="w-8 h-8 rounded-lg border border-white/15 shadow-sm"
                          style={{ backgroundColor: hex }}
                          title={hex}
                        />
                        <span className="text-[10px] font-mono text-[#A5AEC4]">{hex}</span>
                      </div>
                    ))}
                  </div>

                  {/* Typography */}
                  {t.fonts && (
                    <div className="flex flex-wrap gap-2 text-[11px] font-mono text-[#A5AEC4]">
                      <span>Heading: {t.fonts.heading || 'Space Grotesk'}</span>
                      <span>·</span>
                      <span>Body: {t.fonts.sans || 'Inter'}</span>
                      <span>·</span>
                      <span>Mono: {t.fonts.mono || 'JetBrains Mono'}</span>
                    </div>
                  )}

                  {/* Actions */}
                  <div className="pt-3 border-t border-white/10 flex flex-wrap items-center justify-between gap-2">
                    {!t.is_default ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => handleSetDefault(t)}
                        leftIcon={<Star className="h-3.5 w-3.5 text-[#00F5FF]" />}
                      >
                        Set as Default
                      </Button>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-[#39FF88]">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Active Platform Default
                      </span>
                    )}

                    <div className="flex items-center gap-1.5">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => openEditModal(t)}
                        leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                      >
                        Edit
                      </Button>
                      <Button
                        size="sm"
                        variant="danger"
                        disabled={t.is_system || t.is_default}
                        title={
                          t.is_system || t.is_default
                            ? 'System or active default themes cannot be deleted'
                            : 'Delete custom theme'
                        }
                        onClick={() => setConfirmDelete(t)}
                        leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                      >
                        Delete
                      </Button>
                    </div>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Create / Edit Theme Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title={editingTheme ? `Edit Theme · ${editingTheme.name}` : 'Create Platform Theme'}
        size="xl"
      >
        <form onSubmit={handleSaveTheme} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="Theme Name"
              placeholder="e.g., Aurora Cobalt"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              required
            />
            <div>
              <label className="block text-sm font-medium text-[#A5AEC4] mb-1.5">
                Glow Intensity (<span className="font-mono">{form.glow_intensity.toFixed(2)}</span>)
              </label>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={form.glow_intensity}
                onChange={(e) => setForm({ ...form, glow_intensity: parseFloat(e.target.value) })}
                className="w-full accent-[#00F5FF] mt-2"
              />
            </div>
          </div>

          <Textarea
            label="Description"
            rows={2}
            placeholder="Describe this theme's visual style..."
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />

          {/* Color Pickers */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {(
              [
                ['bg_main', 'Main BG'],
                ['bg_secondary', 'Secondary BG'],
                ['bg_card', 'Card Surface'],
                ['primary', 'Primary'],
                ['secondary', 'Cyan / Accent 1'],
                ['accent', 'Accent 2'],
              ] as const
            ).map(([key, label]) => (
              <div
                key={key}
                className="p-2.5 rounded-lg bg-[#080B14]/75 border border-white/10 flex items-center justify-between gap-2"
              >
                <div>
                  <p className="text-[11px] text-[#A5AEC4]">{label}</p>
                  <p className="text-xs font-mono text-[#F5F7FF]">{form[key]}</p>
                </div>
                <input
                  type="color"
                  value={form[key]}
                  onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                  className="w-8 h-8 rounded cursor-pointer bg-transparent border-0"
                />
              </div>
            ))}
          </div>

          {/* Font Family Selectors */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-[#A5AEC4] mb-1">Heading Font</label>
              <select
                value={form.headingFont}
                onChange={(e) => setForm({ ...form, headingFont: e.target.value })}
                className="w-full px-3 py-2 text-xs border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
              >
                {HEADING_FONTS.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#A5AEC4] mb-1">Body Font</label>
              <select
                value={form.sansFont}
                onChange={(e) => setForm({ ...form, sansFont: e.target.value })}
                className="w-full px-3 py-2 text-xs border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
              >
                {BODY_FONTS.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#A5AEC4] mb-1">Mono Font</label>
              <select
                value={form.monoFont}
                onChange={(e) => setForm({ ...form, monoFont: e.target.value })}
                className="w-full px-3 py-2 text-xs border border-white/10 rounded-lg bg-[#080B14]/85 text-[#F5F7FF]"
              >
                {MONO_FONTS.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Live Preview Card */}
          <div
            className="p-4 rounded-xl border border-white/15 space-y-2"
            style={{ backgroundColor: form.bg_main }}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono" style={{ color: form.secondary }}>
                LIVE THEME PREVIEW
              </span>
              <span
                className="text-[11px] font-mono px-2 py-0.5 rounded-full"
                style={{ backgroundColor: `${form.accent}25`, color: form.accent }}
              >
                {form.headingFont}
              </span>
            </div>
            <div
              className="p-3 rounded-lg border border-white/10 flex items-center justify-between gap-3"
              style={{ backgroundColor: form.bg_card }}
            >
              <div>
                <p className="text-sm font-semibold text-[#F5F7FF]">
                  {form.name || 'Custom Theme Preview'}
                </p>
                <p className="text-xs text-[#A5AEC4]">
                  {form.description || 'Sample dashboard card surface and neon gradient CTA.'}
                </p>
              </div>
              <span
                className="px-3 py-1.5 rounded-lg text-xs font-semibold text-[#F5F7FF]"
                style={{
                  backgroundImage: `linear-gradient(to right, ${form.primary}, ${form.secondary})`,
                }}
              >
                Action
              </span>
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setIsModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={isSaving}>
              {editingTheme ? 'Save Changes' : 'Create Theme'}
            </Button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        isOpen={!!confirmDelete}
        onClose={() => setConfirmDelete(null)}
        onConfirm={handleDeleteTheme}
        title="Delete Theme?"
        description={
          confirmDelete ? `Delete custom theme "${confirmDelete.name}" permanently?` : ''
        }
        confirmLabel="Delete Theme"
        confirmVariant="danger"
        isLoading={isSaving}
      />
    </div>
  );
}
