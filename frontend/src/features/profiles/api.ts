import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';
import { useAuthStore } from '@/stores/auth-store';
import type {
  BlockResponse,
  EducationCreateRequest,
  EducationResponse,
  EducationUpdateRequest,
  ExperienceCreateRequest,
  ExperienceResponse,
  ExperienceUpdateRequest,
  FollowResponse,
  FollowStatusResponse,
  LikeStatusResponse,
  MessageResponse,
  PostListResponse,
  PrivateProfileResponse,
  ProfileUpdateRequest,
  PublicProfileResponse,
  SkillsListResponse,
  SkillsReplaceRequest,
} from '@/types/api';

export const profileKeys = {
  all: ['profiles'] as const,
  me: () => [...profileKeys.all, 'me'] as const,
  public: (username: string) => [...profileKeys.all, 'public', username] as const,
  userPosts: (username: string) => [...profileKeys.all, 'posts', username] as const,
  followStatus: (username: string) => [...profileKeys.all, 'follow-status', username] as const,
};

export function useMyProfileQuery(enabled = true) {
  return useQuery<PrivateProfileResponse>({
    queryKey: profileKeys.me(),
    queryFn: async () => {
      const { data } = await apiClient.get<PrivateProfileResponse>('/profiles/me');
      return data;
    },
    enabled,
  });
}

export function useUpdateMyProfileMutation() {
  const queryClient = useQueryClient();
  const setCurrentUser = useAuthStore((state) => state.setCurrentUser);

  return useMutation<PrivateProfileResponse, unknown, ProfileUpdateRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.put<PrivateProfileResponse>('/profiles/me', payload);
      return data;
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(profileKeys.me(), updated);
      setCurrentUser({
        user_id: updated.user_id,
        username: updated.username,
        full_name: updated.full_name,
        headline: updated.headline,
        avatar_url: updated.avatar_url,
      });
    },
  });
}

export function useReplaceSkillsMutation() {
  const queryClient = useQueryClient();

  return useMutation<SkillsListResponse, unknown, SkillsReplaceRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.put<SkillsListResponse>('/profiles/me/skills', payload);
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.me() });
    },
  });
}

export function useCreateExperienceMutation() {
  const queryClient = useQueryClient();

  return useMutation<ExperienceResponse, unknown, ExperienceCreateRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.post<ExperienceResponse>(
        '/profiles/me/experience',
        payload,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.me() });
    },
  });
}

export function useUpdateExperienceMutation() {
  const queryClient = useQueryClient();

  return useMutation<
    ExperienceResponse,
    unknown,
    { id: string; payload: ExperienceUpdateRequest }
  >({
    mutationFn: async ({ id, payload }) => {
      const { data } = await apiClient.put<ExperienceResponse>(
        `/profiles/me/experience/${encodeURIComponent(id)}`,
        payload,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.me() });
    },
  });
}

export function useDeleteExperienceMutation() {
  const queryClient = useQueryClient();

  return useMutation<MessageResponse, unknown, string>({
    mutationFn: async (id) => {
      const { data } = await apiClient.delete<MessageResponse>(
        `/profiles/me/experience/${encodeURIComponent(id)}`,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.me() });
    },
  });
}

export function useCreateEducationMutation() {
  const queryClient = useQueryClient();

  return useMutation<EducationResponse, unknown, EducationCreateRequest>({
    mutationFn: async (payload) => {
      const { data } = await apiClient.post<EducationResponse>(
        '/profiles/me/education',
        payload,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.me() });
    },
  });
}

export function useUpdateEducationMutation() {
  const queryClient = useQueryClient();

  return useMutation<
    EducationResponse,
    unknown,
    { id: string; payload: EducationUpdateRequest }
  >({
    mutationFn: async ({ id, payload }) => {
      const { data } = await apiClient.put<EducationResponse>(
        `/profiles/me/education/${encodeURIComponent(id)}`,
        payload,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.me() });
    },
  });
}

export function useDeleteEducationMutation() {
  const queryClient = useQueryClient();

  return useMutation<MessageResponse, unknown, string>({
    mutationFn: async (id) => {
      const { data } = await apiClient.delete<MessageResponse>(
        `/profiles/me/education/${encodeURIComponent(id)}`,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.me() });
    },
  });
}

export function usePublicProfileQuery(username: string) {
  return useQuery<PublicProfileResponse>({
    queryKey: profileKeys.public(username),
    queryFn: async () => {
      const { data } = await apiClient.get<PublicProfileResponse>(
        `/profiles/${encodeURIComponent(username)}`,
      );
      return data;
    },
    enabled: Boolean(username),
  });
}

export function useUserPostsInfiniteQuery(username: string, enabled = true) {
  return useInfiniteQuery<PostListResponse>({
    queryKey: profileKeys.userPosts(username),
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const params: Record<string, string | number> = { limit: 15 };
      if (typeof pageParam === 'string' && pageParam.length > 0) {
        params.cursor = pageParam;
      }
      const { data } = await apiClient.get<PostListResponse>(
        `/users/${encodeURIComponent(username)}/posts`,
        { params },
      );
      return data;
    },
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
    enabled: Boolean(username) && enabled,
  });
}

export function useFollowStatusQuery(username: string, enabled: boolean) {
  return useQuery<FollowStatusResponse>({
    queryKey: profileKeys.followStatus(username),
    queryFn: async () => {
      const { data } = await apiClient.get<FollowStatusResponse>(
        `/users/${encodeURIComponent(username)}/follow-status`,
      );
      return data;
    },
    enabled: Boolean(username) && enabled,
  });
}

export function useFollowUserMutation(username: string) {
  const queryClient = useQueryClient();

  return useMutation<FollowResponse, unknown, void>({
    mutationFn: async () => {
      const { data } = await apiClient.post<FollowResponse>(
        `/users/${encodeURIComponent(username)}/follow`,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.followStatus(username) });
      void queryClient.invalidateQueries({ queryKey: profileKeys.public(username) });
    },
  });
}

export function useUnfollowUserMutation(username: string) {
  const queryClient = useQueryClient();

  return useMutation<MessageResponse, unknown, void>({
    mutationFn: async () => {
      const { data } = await apiClient.delete<MessageResponse>(
        `/users/${encodeURIComponent(username)}/follow`,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.followStatus(username) });
      void queryClient.invalidateQueries({ queryKey: profileKeys.public(username) });
    },
  });
}

export function useBlockUserMutation(username: string) {
  const queryClient = useQueryClient();

  return useMutation<BlockResponse, unknown, void>({
    mutationFn: async () => {
      const { data } = await apiClient.post<BlockResponse>(
        `/users/${encodeURIComponent(username)}/block`,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.followStatus(username) });
      void queryClient.invalidateQueries({ queryKey: profileKeys.public(username) });
      void queryClient.invalidateQueries({ queryKey: profileKeys.userPosts(username) });
    },
  });
}

export function useUnblockUserMutation(username: string) {
  const queryClient = useQueryClient();

  return useMutation<MessageResponse, unknown, void>({
    mutationFn: async () => {
      const { data } = await apiClient.delete<MessageResponse>(
        `/users/${encodeURIComponent(username)}/block`,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.followStatus(username) });
      void queryClient.invalidateQueries({ queryKey: profileKeys.public(username) });
      void queryClient.invalidateQueries({ queryKey: profileKeys.userPosts(username) });
    },
  });
}

export function useToggleUserPostLikeMutation(username: string) {
  const queryClient = useQueryClient();

  return useMutation<
    LikeStatusResponse,
    unknown,
    { postId: string; currentlyLiked: boolean }
  >({
    mutationFn: async ({ postId, currentlyLiked }) => {
      if (currentlyLiked) {
        const { data } = await apiClient.delete<LikeStatusResponse>(
          `/posts/${encodeURIComponent(postId)}/like`,
        );
        return data;
      }
      const { data } = await apiClient.post<LikeStatusResponse>(
        `/posts/${encodeURIComponent(postId)}/like`,
      );
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: profileKeys.userPosts(username) });
    },
  });
}
