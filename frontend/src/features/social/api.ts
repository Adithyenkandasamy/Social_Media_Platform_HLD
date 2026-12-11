import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';
import type {
  BlockedUsersListResponse,
  FollowRequestListResponse,
  FollowResponse,
  MessageResponse,
} from '@/types/api';

const DEFAULT_PAGE_SIZE = 20;

export const socialKeys = {
  all: ['social'] as const,
  followRequests: () => [...socialKeys.all, 'follow-requests'] as const,
  blockedUsers: () => [...socialKeys.all, 'blocked-users'] as const,
};

export async function fetchFollowRequests(params?: {
  limit?: number;
  cursor?: string | null;
}): Promise<FollowRequestListResponse> {
  const response = await apiClient.get<FollowRequestListResponse>('/follow-requests', {
    params: {
      limit: params?.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params?.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function acceptFollowRequest(requestId: string): Promise<FollowResponse> {
  const response = await apiClient.post<FollowResponse>(
    `/follow-requests/${requestId}/accept`,
  );
  return response.data;
}

export async function rejectFollowRequest(requestId: string): Promise<MessageResponse> {
  const response = await apiClient.post<MessageResponse>(
    `/follow-requests/${requestId}/reject`,
  );
  return response.data;
}

export async function fetchBlockedUsers(params?: {
  limit?: number;
  cursor?: string | null;
}): Promise<BlockedUsersListResponse> {
  const response = await apiClient.get<BlockedUsersListResponse>('/users/me/blocks', {
    params: {
      limit: params?.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params?.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function unblockUser(username: string): Promise<MessageResponse> {
  const response = await apiClient.delete<MessageResponse>(`/users/${username}/block`);
  return response.data;
}

export function useFollowRequests(enabled = true) {
  return useInfiniteQuery({
    queryKey: socialKeys.followRequests(),
    queryFn: ({ pageParam }) =>
      fetchFollowRequests({ cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled,
  });
}

export function useAcceptFollowRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: acceptFollowRequest,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: socialKeys.followRequests() });
    },
  });
}

export function useRejectFollowRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rejectFollowRequest,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: socialKeys.followRequests() });
    },
  });
}

export function useBlockedUsers(enabled = true) {
  return useInfiniteQuery({
    queryKey: socialKeys.blockedUsers(),
    queryFn: ({ pageParam }) =>
      fetchBlockedUsers({ cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled,
  });
}

export function useUnblockUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: unblockUser,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: socialKeys.blockedUsers() });
    },
  });
}
