'use client';

import toast from 'react-hot-toast';
import { X, Palette, Sparkles, RotateCcw, Check } from 'lucide-react';
import { useTheme, THEME_PRESETS, type SurfaceMode } from '@/context/ThemeContext';
import { Button } from '@/components/ui/Button';
import { cn } from '@/lib/utils';

interface ThemeCustomizerProps {
  embedded?: boolean;
}

export function ThemeCustomizer({ embedded = false }: ThemeCustomizerProps) {
  const {
    prefs,
    isCustomizerOpen,
    setCustomizerOpen,
    applyPreset,
    updatePrefs,
    savePreferences,
    resetToDefault,
    isSaving,
  } = useTheme();

  if (!embedded && !isCustomizerOpen) return null;

  const handleSave = async () => {
    try {
      await savePreferences();
      toast.success('Theme preferences saved!');
      if (!embedded) setCustomizerOpen(false);
    } catch {
      toast.success('Theme saved locally.');
    }
  };

  const handleReset = async () => {
    await resetToDefault();
    toast.success('Reset to active platform theme.');
  };

  const content = (
    <div className="space-y-6">
      {/* Predefined Palettes */}
      <div>
        <label className="block text-xs font-semibold uppercase tracking-wider text-[#A5AEC4] mb-3">
          Theme Presets
        </label>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {THEME_PRESETS.map((preset) => {
            const active = prefs.presetId === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyPreset(preset.id)}
                className={cn(
                  'p-3.5 rounded-xl border text-left transition-all duration-200',
                  active
                    ? 'bg-[#141B2D] border-[#00F5FF]/70 shadow-lg shadow-[#2979FF]/20'
                    : 'bg-[#080B14]/70 border-white/10 hover:border-white/25'
                )}
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="font-heading text-sm font-semibold text-[#F5F7FF]">
                    {preset.name}
                  </span>
                  {active && <Check className="h-4 w-4 text-[#00F5FF]" />}
                </div>
                <div className="flex items-center gap-1.5 mb-2">
                  <span
                    className="w-5 h-5 rounded-md border border-white/20"
                    style={{ backgroundColor: preset.bgMain }}
                  />
                  <span
                    className="w-5 h-5 rounded-md border border-white/20"
                    style={{ backgroundColor: preset.primary }}
                  />
                  <span
                    className="w-5 h-5 rounded-md border border-white/20"
                    style={{ backgroundColor: preset.secondary }}
                  />
                  <span
                    className="w-5 h-5 rounded-md border border-white/20"
                    style={{ backgroundColor: preset.accent }}
                  />
                </div>
                <p className="text-[11px] text-[#A5AEC4] leading-snug">{preset.description}</p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Surface Mode Toggle */}
      <div>
        <label className="block text-xs font-semibold uppercase tracking-wider text-[#A5AEC4] mb-2.5">
          Surface Canvas Mode
        </label>
        <div className="grid grid-cols-2 gap-2.5">
          {(
            [
              { id: 'deep-space', label: 'Deep Space', hex: '#080B14' },
              { id: 'midnight', label: 'Midnight AI', hex: '#0B1220' },
            ] as { id: SurfaceMode; label: string; hex: string }[]
          ).map((mode) => {
            const active = prefs.surfaceMode === mode.id;
            return (
              <button
                key={mode.id}
                type="button"
                onClick={() => updatePrefs({ surfaceMode: mode.id })}
                className={cn(
                  'flex items-center gap-2.5 p-3 rounded-xl border text-left transition-all',
                  active
                    ? 'border-[#00F5FF]/70 bg-[#141B2D]'
                    : 'border-white/10 bg-[#080B14]/60 hover:border-white/25'
                )}
              >
                <span
                  className="w-5 h-5 rounded-md border border-white/20 flex-shrink-0"
                  style={{ backgroundColor: mode.hex }}
                />
                <div>
                  <p className="text-xs font-semibold text-[#F5F7FF]">{mode.label}</p>
                  <p className="font-mono text-[10px] text-[#A5AEC4]">{mode.hex}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Live Color Pickers */}
      <div>
        <label className="block text-xs font-semibold uppercase tracking-wider text-[#A5AEC4] mb-2.5">
          Custom Neon Accents
        </label>
        <div className="grid grid-cols-3 gap-3">
          {[
            { key: 'primary' as const, label: 'Primary', value: prefs.primary },
            { key: 'secondary' as const, label: 'Cyan / Glow', value: prefs.secondary },
            { key: 'accent' as const, label: 'Accent', value: prefs.accent },
          ].map((item) => (
            <label
              key={item.key}
              className="flex flex-col gap-1.5 p-2.5 rounded-xl bg-[#080B14]/70 border border-white/10 cursor-pointer hover:border-white/25 transition-colors"
            >
              <span className="text-[11px] text-[#A5AEC4]">{item.label}</span>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  value={item.value}
                  onChange={(e) => updatePrefs({ [item.key]: e.target.value })}
                  className="w-7 h-7 rounded border-0 bg-transparent cursor-pointer p-0"
                />
                <span className="font-mono text-[11px] text-[#F5F7FF] uppercase">
                  {item.value}
                </span>
              </div>
            </label>
          ))}
        </div>
      </div>

      {/* Glow Intensity Slider */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <label
            htmlFor="glow-intensity-slider"
            className="text-xs font-semibold uppercase tracking-wider text-[#A5AEC4]"
          >
            Neon Glow Intensity
          </label>
          <span className="font-mono text-xs text-[#00F5FF]">
            {Math.round(prefs.glowIntensity * 100)}%
          </span>
        </div>
        <input
          id="glow-intensity-slider"
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={prefs.glowIntensity}
          onChange={(e) => updatePrefs({ glowIntensity: parseFloat(e.target.value) })}
          className="w-full accent-[#00F5FF] cursor-pointer"
        />
      </div>

      {/* Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-white/10">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={handleReset}
          leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
        >
          Reset Default
        </Button>
        <Button
          type="button"
          variant="primary"
          size="sm"
          isLoading={isSaving}
          onClick={handleSave}
          leftIcon={<Sparkles className="h-3.5 w-3.5" />}
        >
          Save Theme
        </Button>
      </div>
    </div>
  );

  if (embedded) return content;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-[#080B14]/75 backdrop-blur-sm animate-fade-in"
        onClick={() => setCustomizerOpen(false)}
      />
      <aside className="relative z-10 w-full max-w-md h-full bg-[#101526]/95 backdrop-blur-2xl border-l border-white/10 shadow-2xl shadow-black/60 flex flex-col animate-fade-in">
        <div className="flex items-center justify-between px-6 py-4 border-b border-white/10">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#2979FF] to-[#00F5FF] flex items-center justify-center">
              <Palette className="h-4 w-4 text-[#F5F7FF]" />
            </div>
            <div>
              <h2 className="font-heading text-base font-semibold text-[#F5F7FF]">
                Theme Studio
              </h2>
              <p className="text-xs text-[#A5AEC4]">Customize neon accents &amp; glow live</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setCustomizerOpen(false)}
            aria-label="Close theme customizer"
            className="p-1.5 rounded-lg text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/10 transition-colors"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6">{content}</div>
      </aside>
    </div>
  );
}
