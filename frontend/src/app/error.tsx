'use client';

import { useEffect } from 'react';

import { ErrorState } from '@/components/shared/error-state';

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error('Unhandled route error:', error);
  }, [error]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <div className="w-full max-w-md">
        <ErrorState
          title="Something went wrong"
          message={error.message || 'An unexpected error occurred while rendering this page.'}
          onRetry={reset}
          retryLabel="Reload view"
        />
      </div>
    </div>
  );
}
