import { useInfiniteQuery } from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';
import type { PostListResponse } from '@/types/api';

export type FeedTab = 'following' | 'for-you' | 'latest' | 'projects';

export const feedKeys = {
  all: ['feed'] as const,
  tab: (tab: FeedTab, skill?: string) =>
    tab === 'projects'
      ? ([...feedKeys.all, tab, skill?.trim().toLowerCase() ?? ''] as const)
      : ([...feedKeys.all, tab] as const),
};

const FEED_ENDPOINT_MAP: Record<FeedTab, string> = {
  following: '/feed/following',
  'for-you': '/feed/for-you',
  latest: '/feed/latest',
  projects: '/feed/projects',
};

export interface GetFeedParams {
  cursor?: string | null;
  limit?: number;
  skill?: string;
}

export async function getFeed(
  tab: FeedTab,
  params?: GetFeedParams,
): Promise<PostListResponse> {
  const endpoint = FEED_ENDPOINT_MAP[tab];
  const trimmedSkill = params?.skill?.trim();

  const { data } = await apiClient.get<PostListResponse>(endpoint, {
    params: {
      cursor: params?.cursor ?? undefined,
      limit: params?.limit ?? 20,
      ...(tab === 'projects' && trimmedSkill ? { skill: trimmedSkill } : {}),
    },
  });

  return data;
}

export function useFeedInfiniteQuery(
  tab: FeedTab,
  options?: {
    skill?: string;
    limit?: number;
    enabled?: boolean;
  },
) {
  const normalizedSkill = options?.skill?.trim() ?? '';
  const limit = options?.limit ?? 20;

  return useInfiniteQuery({
    queryKey: feedKeys.tab(tab, normalizedSkill),
    queryFn: ({ pageParam }) =>
      getFeed(tab, {
        cursor: pageParam,
        limit,
        skill: tab === 'projects' ? normalizedSkill : undefined,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled: options?.enabled ?? true,
  });
}
