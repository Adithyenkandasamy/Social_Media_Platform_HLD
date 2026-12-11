import { useMutation, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';
import { useAuthStore } from '@/stores/auth-store';
import type {
  ForgotPasswordRequest,
  LoginRequest,
  MessageResponse,
  PrivateProfileResponse,
  RegisterRequest,
  RegisterResponse,
  ResetPasswordRequest,
  TokenResponse,
  VerifyEmailRequest,
} from '@/types/api';

export interface LoginResult {
  token: TokenResponse;
  profile: PrivateProfileResponse | null;
}

export function useLoginMutation() {
  const queryClient = useQueryClient();
  const setAccessToken = useAuthStore((state) => state.setAccessToken);
  const setSession = useAuthStore((state) => state.setSession);

  return useMutation<LoginResult, unknown, LoginRequest>({
    mutationFn: async (payload) => {
      const { data: token } = await apiClient.post<TokenResponse>('/auth/login', payload);
      setAccessToken(token.access_token);

      let profile: PrivateProfileResponse | null = null;
      try {
        const profileRes = await apiClient.get<PrivateProfileResponse>('/profiles/me');
        profile = profileRes.data;
        setSession(token.access_token, {
          user_id: profile.user_id,
          username: profile.username,
          full_name: profile.full_name,
          headline: profile.headline,
          avatar_url: profile.avatar_url,
        });
        queryClient.setQueryData(['profiles', 'me'], profile);
      } catch {
        setSession(token.access_token, null);
      }

      return { token, profile };
    },
  });
}

export function useRegisterMutation() {
  return useMutation<RegisterResponse, unknown, RegisterRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.post<RegisterResponse>('/auth/register', payload);
      return data;
    },
  });
}

export function useVerifyEmailMutation() {
  return useMutation<MessageResponse, unknown, VerifyEmailRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.post<MessageResponse>('/auth/verify-email', payload);
      return data;
    },
  });
}

export function useForgotPasswordMutation() {
  return useMutation<MessageResponse, unknown, ForgotPasswordRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.post<MessageResponse>('/auth/forgot-password', payload);
      return data;
    },
  });
}

export function useResetPasswordMutation() {
  return useMutation<MessageResponse, unknown, ResetPasswordRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.post<MessageResponse>('/auth/reset-password', payload);
      return data;
    },
  });
}
