const rawApiUrl = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

/** Normalized backend origin URL without trailing slash. */
export const API_ORIGIN = rawApiUrl.replace(/\/+$/, '');

/** Base URL for all FastAPI v1 endpoints. */
export const API_V1_BASE_URL = `${API_ORIGIN}/api/v1`;

export const ENV = {
  API_ORIGIN,
  API_V1_BASE_URL,
  CSRF_COOKIE_NAME: 'csrf_token',
} as const;
