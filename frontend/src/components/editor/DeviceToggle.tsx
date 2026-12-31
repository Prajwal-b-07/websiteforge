'use client';

import { Monitor, Tablet, Smartphone } from 'lucide-react';
import { cn } from '@/lib/utils';

export type DeviceType = 'desktop' | 'tablet' | 'mobile';

interface DeviceToggleProps {
  device: DeviceType;
  onChange: (device: DeviceType) => void;
}

const devices: { id: DeviceType; label: string; width: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'desktop', label: 'Desktop', width: '1200px', icon: Monitor },
  { id: 'tablet', label: 'Tablet', width: '768px', icon: Tablet },
  { id: 'mobile', label: 'Mobile', width: '375px', icon: Smartphone },
];

export function DeviceToggle({ device, onChange }: DeviceToggleProps) {
  return (
    <div className="inline-flex items-center bg-[#080B14]/90 p-1 rounded-lg border border-white/10">
      {devices.map((d) => {
        const Icon = d.icon;
        const active = device === d.id;
        return (
          <button
            key={d.id}
            type="button"
            onClick={() => onChange(d.id)}
            title={`${d.label} (${d.width})`}
            className={cn(
              'flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all duration-200',
              active
                ? 'bg-gradient-to-r from-[var(--primary-blue)] to-[var(--electric-cyan)] text-[#F5F7FF] font-semibold shadow-sm shadow-[#00F5FF]/25'
                : 'text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5'
            )}
          >
            <Icon className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{d.label}</span>
          </button>
        );
      })}
    </div>
  );
}
