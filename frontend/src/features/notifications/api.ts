import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';
import type {
  MessageResponse,
  NotificationListResponse,
  NotificationResponse,
  NotificationType,
  UnreadCountResponse,
} from '@/types/api';

const DEFAULT_PAGE_SIZE = 20;

export interface NotificationFilterParams {
  notificationType?: NotificationType;
  isRead?: boolean;
}

export const notificationKeys = {
  all: ['notifications'] as const,
  list: (filters: NotificationFilterParams) =>
    [...notificationKeys.all, 'list', filters] as const,
  unreadCount: () => [...notificationKeys.all, 'unread-count'] as const,
};

export async function fetchNotifications(params: {
  notification_type?: NotificationType;
  is_read?: boolean;
  limit?: number;
  cursor?: string | null;
}): Promise<NotificationListResponse> {
  const response = await apiClient.get<NotificationListResponse>('/notifications', {
    params: {
      notification_type: params.notification_type ?? undefined,
      is_read: params.is_read ?? undefined,
      limit: params.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function fetchUnreadNotificationCount(): Promise<UnreadCountResponse> {
  const response = await apiClient.get<UnreadCountResponse>('/notifications/unread-count');
  return response.data;
}

export async function markNotificationRead(
  notificationId: string,
): Promise<NotificationResponse> {
  const response = await apiClient.patch<NotificationResponse>(
    `/notifications/${notificationId}/read`,
  );
  return response.data;
}

export async function markAllNotificationsRead(): Promise<MessageResponse> {
  const response = await apiClient.patch<MessageResponse>('/notifications/read-all');
  return response.data;
}

export async function deleteNotification(
  notificationId: string,
): Promise<MessageResponse> {
  const response = await apiClient.delete<MessageResponse>(
    `/notifications/${notificationId}`,
  );
  return response.data;
}

export async function clearNotifications(): Promise<MessageResponse> {
  const response = await apiClient.delete<MessageResponse>('/notifications');
  return response.data;
}

export function useNotifications(
  filters: NotificationFilterParams,
  enabled = true,
) {
  return useInfiniteQuery({
    queryKey: notificationKeys.list(filters),
    queryFn: ({ pageParam }) =>
      fetchNotifications({
        notification_type: filters.notificationType,
        is_read: filters.isRead,
        cursor: pageParam ?? undefined,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled,
  });
}

export function useUnreadNotificationCount(enabled = true) {
  return useQuery({
    queryKey: notificationKeys.unreadCount(),
    queryFn: fetchUnreadNotificationCount,
    enabled,
    staleTime: 15_000,
  });
}

export function useMarkNotificationRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: markNotificationRead,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: notificationKeys.all });
    },
  });
}

export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: markAllNotificationsRead,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: notificationKeys.all });
    },
  });
}

export function useDeleteNotification() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteNotification,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: notificationKeys.all });
    },
  });
}

export function useClearNotifications() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: clearNotifications,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: notificationKeys.all });
    },
  });
}
