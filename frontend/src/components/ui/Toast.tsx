'use client';

import toast from 'react-hot-toast';
import { CheckCircle2, AlertTriangle, Info, XCircle } from 'lucide-react';

export const showToast = {
  success: (message: string) =>
    toast.success(message, {
      icon: <CheckCircle2 className="h-4 w-4 text-[#22C55E] flex-shrink-0" />,
    }),
  error: (message: string) =>
    toast.error(message, {
      icon: <XCircle className="h-4 w-4 text-[#EF4444] flex-shrink-0" />,
    }),
  warning: (message: string) =>
    toast(message, {
      icon: <AlertTriangle className="h-4 w-4 text-[#F59E0B] flex-shrink-0" />,
    }),
  info: (message: string) =>
    toast(message, {
      icon: <Info className="h-4 w-4 text-[#22D3EE] flex-shrink-0" />,
    }),
};
