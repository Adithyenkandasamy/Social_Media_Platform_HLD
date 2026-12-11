'use client';

import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

import { useToast, type ToastVariant } from '@/hooks/use-toast';
import { cn } from '@/lib/utils/cn';

const variantStyles: Record<ToastVariant, string> = {
  default: 'border-border bg-card text-card-foreground',
  success: 'border-emerald-500/30 bg-card text-card-foreground',
  destructive: 'border-red-500/40 bg-card text-card-foreground',
};

function ToastIcon({ variant = 'default' }: { variant?: ToastVariant }) {
  if (variant === 'success') {
    return <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" aria-hidden="true" />;
  }
  if (variant === 'destructive') {
    return <AlertCircle className="h-4 w-4 shrink-0 text-red-500" aria-hidden="true" />;
  }
  return <Info className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />;
}

export function Toaster() {
  const { toasts, dismiss } = useToast();

  if (toasts.length === 0) {
    return null;
  }

  return (
    <div
      className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      aria-live="polite"
      aria-label="Notifications"
    >
      {toasts.map((item) => (
        <div
          key={item.id}
          role="status"
          className={cn(
            'pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-lg transition-all',
            variantStyles[item.variant ?? 'default'],
          )}
        >
          <div className="mt-0.5">
            <ToastIcon variant={item.variant} />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium leading-tight">{item.title}</p>
            {item.description ? (
              <p className="mt-1 text-xs text-muted-foreground">{item.description}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => dismiss(item.id)}
            className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
            aria-label="Dismiss notification"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}
