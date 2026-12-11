import axios, {
  AxiosHeaders,
  type AxiosError,
  type InternalAxiosRequestConfig,
} from 'axios';

import { ENV } from '@/lib/constants/env';
import { useAuthStore } from '@/stores/auth-store';
import type { TokenResponse } from '@/types/api';

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

const CSRF_PROTECTED_AUTH_PATHS = ['/auth/refresh', '/auth/logout'];
const SKIP_REFRESH_ON_401_PATHS = [
  '/auth/login',
  '/auth/register',
  '/auth/refresh',
  '/auth/logout',
  '/auth/verify-email',
  '/auth/forgot-password',
  '/auth/reset-password',
];

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') {
    return null;
  }
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = document.cookie.match(new RegExp(`(?:^|;\\s*)${escaped}=([^;]*)`));
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

function matchesAnyPath(url: string | undefined, paths: string[]): boolean {
  if (!url) return false;
  return paths.some((path) => url.includes(path));
}

export const apiClient = axios.create({
  baseURL: ENV.API_V1_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

// Single in-flight refresh promise so concurrent 401s share one rotation call.
let refreshPromise: Promise<string> | null = null;

export async function refreshAccessToken(): Promise<string> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    const csrfToken = readCookie(ENV.CSRF_COOKIE_NAME);
    const headers = new AxiosHeaders();
    if (csrfToken) {
      headers.set('X-CSRF-Token', csrfToken);
    }

    const response = await axios.post<TokenResponse>(
      `${ENV.API_V1_BASE_URL}/auth/refresh`,
      undefined,
      {
        withCredentials: true,
        headers,
        timeout: 15000,
      },
    );

    const newAccessToken = response.data.access_token;
    useAuthStore.getState().setAccessToken(newAccessToken);
    return newAccessToken;
  })();

  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

apiClient.interceptors.request.use((config) => {
  const headers = AxiosHeaders.from(config.headers);
  const accessToken = useAuthStore.getState().accessToken;

  if (accessToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }

  if (matchesAnyPath(config.url, CSRF_PROTECTED_AUTH_PATHS)) {
    const csrfToken = readCookie(ENV.CSRF_COOKIE_NAME);
    if (csrfToken) {
      headers.set('X-CSRF-Token', csrfToken);
    }
  }

  config.headers = headers;
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as RetryableRequestConfig | undefined;

    if (
      !originalRequest ||
      error.response?.status !== 401 ||
      originalRequest._retry ||
      matchesAnyPath(originalRequest.url, SKIP_REFRESH_ON_401_PATHS)
    ) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    try {
      const nextToken = await refreshAccessToken();
      const headers = AxiosHeaders.from(originalRequest.headers);
      headers.set('Authorization', `Bearer ${nextToken}`);
      originalRequest.headers = headers;
      return apiClient(originalRequest);
    } catch (refreshError) {
      useAuthStore.getState().clearAuth();
      return Promise.reject(refreshError);
    }
  },
);
