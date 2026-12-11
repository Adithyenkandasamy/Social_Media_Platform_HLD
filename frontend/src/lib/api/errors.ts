import axios from 'axios';

import type { ApiErrorResponse, ApiValidationErrorDetail } from '@/types/api';

/** Normalized application error surfaced from API calls. */
export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: ApiValidationErrorDetail[] | Record<string, unknown> | null;

  constructor(
    message: string,
    options: {
      status: number;
      code: string;
      requestId?: string | null;
      details?: ApiValidationErrorDetail[] | Record<string, unknown> | null;
    },
  ) {
    super(message);
    this.name = 'ApiClientError';
    this.status = options.status;
    this.code = options.code;
    this.requestId = options.requestId ?? null;
    this.details = options.details ?? null;
  }
}

function isApiErrorResponse(data: unknown): data is ApiErrorResponse {
  if (typeof data !== 'object' || data === null) return false;
  const record = data as Record<string, unknown>;
  if (typeof record.error !== 'object' || record.error === null) return false;
  const err = record.error as Record<string, unknown>;
  return typeof err.message === 'string' && typeof err.code === 'string';
}

/**
 * Convert an unknown thrown error (typically AxiosError) into a consistent ApiClientError.
 */
export function normalizeApiError(error: unknown): ApiClientError {
  if (error instanceof ApiClientError) {
    return error;
  }

  if (axios.isAxiosError(error)) {
    const status = error.response?.status ?? 0;
    const data: unknown = error.response?.data;

    if (isApiErrorResponse(data)) {
      return new ApiClientError(data.error.message, {
        status,
        code: data.error.code,
        requestId: data.error.request_id ?? null,
        details: data.error.details ?? null,
      });
    }

    if (status === 0) {
      return new ApiClientError(
        'Network error. Check your connection or backend server.',
        { status: 0, code: 'network_error' },
      );
    }

    return new ApiClientError(error.message || `Request failed with status ${status}`, {
      status,
      code: `http_${status}`,
    });
  }

  if (error instanceof Error) {
    return new ApiClientError(error.message, {
      status: 0,
      code: 'unexpected_error',
    });
  }

  return new ApiClientError('An unexpected error occurred.', {
    status: 0,
    code: 'unexpected_error',
  });
}

/** Extract a concise human-readable error message from any error value. */
export function getErrorMessage(error: unknown, fallback = 'Something went wrong.'): string {
  const normalized = normalizeApiError(error);
  if (
    normalized.code === 'validation_error' &&
    Array.isArray(normalized.details) &&
    normalized.details.length > 0
  ) {
    const first = normalized.details[0];
    if (first?.msg) {
      return first.msg;
    }
  }
  return normalized.message || fallback;
}
