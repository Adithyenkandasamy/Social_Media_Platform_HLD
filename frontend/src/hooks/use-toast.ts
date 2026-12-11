'use client';

import { create } from 'zustand';

export type ToastVariant = 'default' | 'success' | 'destructive';

export interface ToastItem {
  id: string;
  title: string;
  description?: string;
  variant?: ToastVariant;
  durationMs?: number;
}

interface ToastState {
  toasts: ToastItem[];
  addToast: (toast: Omit<ToastItem, 'id'>) => string;
  dismissToast: (id: string) => void;
  clearToasts: () => void;
}

const DEFAULT_DURATION_MS = 4000;
const timeoutMap = new Map<string, ReturnType<typeof setTimeout>>();

function generateToastId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `toast-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

export const useToastStore = create<ToastState>((set, get) => ({
  toasts: [],
  addToast: (input) => {
    const id = generateToastId();
    const duration = input.durationMs ?? DEFAULT_DURATION_MS;
    const item: ToastItem = {
      id,
      variant: 'default',
      ...input,
    };

    set((state) => ({
      toasts: [...state.toasts.slice(-4), item],
    }));

    if (duration > 0) {
      const timer = setTimeout(() => {
        timeoutMap.delete(id);
        get().dismissToast(id);
      }, duration);
      timeoutMap.set(id, timer);
    }

    return id;
  },
  dismissToast: (id) => {
    const existingTimer = timeoutMap.get(id);
    if (existingTimer) {
      clearTimeout(existingTimer);
      timeoutMap.delete(id);
    }
    set((state) => ({
      toasts: state.toasts.filter((item) => item.id !== id),
    }));
  },
  clearToasts: () => {
    timeoutMap.forEach((timer) => clearTimeout(timer));
    timeoutMap.clear();
    set({ toasts: [] });
  },
}));

/** Imperative toast helper usable inside callbacks, mutations, and event handlers. */
export function toast(input: Omit<ToastItem, 'id'>): string {
  return useToastStore.getState().addToast(input);
}

/** React hook for reading active toasts and dispatching/dismissing notifications. */
export function useToast() {
  const toasts = useToastStore((state) => state.toasts);
  const addToast = useToastStore((state) => state.addToast);
  const dismiss = useToastStore((state) => state.dismissToast);
  const clear = useToastStore((state) => state.clearToasts);

  return {
    toasts,
    toast: addToast,
    dismiss,
    clear,
  };
}
