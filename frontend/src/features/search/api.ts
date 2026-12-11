import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';
import type {
  DeveloperSearchListResponse,
  MessageResponse,
  PostListResponse,
  PostType,
  SearchHistoryCreateRequest,
  SearchHistoryItem,
  SearchHistoryListResponse,
  SearchSuggestionsResponse,
  TechnologySearchListResponse,
} from '@/types/api';

const DEFAULT_PAGE_SIZE = 20;

export const searchKeys = {
  all: ['search'] as const,
  suggestions: (q: string) => [...searchKeys.all, 'suggestions', q] as const,
  developers: (q: string) => [...searchKeys.all, 'developers', q] as const,
  posts: (params: { query: string; postType?: PostType; sort?: 'relevance' | 'latest' }) =>
    [...searchKeys.all, 'posts', params] as const,
  projects: (params: { query?: string; technology?: string; username?: string }) =>
    [...searchKeys.all, 'projects', params] as const,
  technologies: (q: string) => [...searchKeys.all, 'technologies', q] as const,
  history: () => [...searchKeys.all, 'history'] as const,
  explore: ['explore'] as const,
  exploreDevelopers: () => [...searchKeys.explore, 'developers'] as const,
  explorePosts: () => [...searchKeys.explore, 'posts'] as const,
  exploreProjects: () => [...searchKeys.explore, 'projects'] as const,
};

export async function fetchSearchSuggestions(
  q: string,
  limit = 5,
): Promise<SearchSuggestionsResponse> {
  const response = await apiClient.get<SearchSuggestionsResponse>('/search/suggestions', {
    params: { q, limit },
  });
  return response.data;
}

export async function searchDevelopers(params: {
  q: string;
  limit?: number;
  cursor?: string | null;
}): Promise<DeveloperSearchListResponse> {
  const response = await apiClient.get<DeveloperSearchListResponse>('/search/developers', {
    params: {
      q: params.q,
      limit: params.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function searchPosts(params: {
  q: string;
  post_type?: PostType;
  sort?: 'relevance' | 'latest';
  limit?: number;
  cursor?: string | null;
}): Promise<PostListResponse> {
  const response = await apiClient.get<PostListResponse>('/search/posts', {
    params: {
      q: params.q,
      post_type: params.post_type ?? undefined,
      sort: params.sort ?? 'relevance',
      limit: params.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function searchProjects(params: {
  q?: string;
  technology?: string;
  username?: string;
  limit?: number;
  cursor?: string | null;
}): Promise<PostListResponse> {
  const response = await apiClient.get<PostListResponse>('/search/projects', {
    params: {
      q: params.q || undefined,
      technology: params.technology || undefined,
      username: params.username || undefined,
      limit: params.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function searchTechnologies(params: {
  q: string;
  limit?: number;
  cursor?: string | null;
}): Promise<TechnologySearchListResponse> {
  const response = await apiClient.get<TechnologySearchListResponse>(
    '/search/technologies',
    {
      params: {
        q: params.q,
        limit: params.limit ?? DEFAULT_PAGE_SIZE,
        cursor: params.cursor ?? undefined,
      },
    },
  );
  return response.data;
}

export async function fetchSearchHistory(params?: {
  limit?: number;
  cursor?: string | null;
}): Promise<SearchHistoryListResponse> {
  const response = await apiClient.get<SearchHistoryListResponse>('/search/history', {
    params: {
      limit: params?.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params?.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function recordSearchHistory(
  payload: SearchHistoryCreateRequest,
): Promise<SearchHistoryItem> {
  const response = await apiClient.post<SearchHistoryItem>('/search/history', payload);
  return response.data;
}

export async function clearSearchHistory(): Promise<MessageResponse> {
  const response = await apiClient.delete<MessageResponse>('/search/history');
  return response.data;
}

export async function fetchExploreDevelopers(params?: {
  limit?: number;
  cursor?: string | null;
}): Promise<DeveloperSearchListResponse> {
  const response = await apiClient.get<DeveloperSearchListResponse>(
    '/explore/developers',
    {
      params: {
        limit: params?.limit ?? DEFAULT_PAGE_SIZE,
        cursor: params?.cursor ?? undefined,
      },
    },
  );
  return response.data;
}

export async function fetchExplorePosts(params?: {
  limit?: number;
  cursor?: string | null;
}): Promise<PostListResponse> {
  const response = await apiClient.get<PostListResponse>('/explore/posts', {
    params: {
      limit: params?.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params?.cursor ?? undefined,
    },
  });
  return response.data;
}

export async function fetchExploreProjects(params?: {
  limit?: number;
  cursor?: string | null;
}): Promise<PostListResponse> {
  const response = await apiClient.get<PostListResponse>('/explore/projects', {
    params: {
      limit: params?.limit ?? DEFAULT_PAGE_SIZE,
      cursor: params?.cursor ?? undefined,
    },
  });
  return response.data;
}

export function useSearchSuggestions(query: string, enabled = true) {
  const trimmed = query.trim();
  return useQuery({
    queryKey: searchKeys.suggestions(trimmed),
    queryFn: () => fetchSearchSuggestions(trimmed, 5),
    enabled: enabled && trimmed.length >= 1,
    staleTime: 15_000,
  });
}

export function useSearchDevelopers(query: string, enabled = true) {
  const trimmed = query.trim();
  return useInfiniteQuery({
    queryKey: searchKeys.developers(trimmed),
    queryFn: ({ pageParam }) =>
      searchDevelopers({ q: trimmed, cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled: enabled && trimmed.length >= 1,
  });
}

export function useSearchPosts(
  params: { query: string; postType?: PostType; sort?: 'relevance' | 'latest' },
  enabled = true,
) {
  const trimmed = params.query.trim();
  return useInfiniteQuery({
    queryKey: searchKeys.posts({
      query: trimmed,
      postType: params.postType,
      sort: params.sort,
    }),
    queryFn: ({ pageParam }) =>
      searchPosts({
        q: trimmed,
        post_type: params.postType,
        sort: params.sort,
        cursor: pageParam ?? undefined,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled: enabled && trimmed.length >= 1,
  });
}

export function useSearchProjects(
  params: { query?: string; technology?: string; username?: string },
  enabled = true,
) {
  const trimmedQuery = params.query?.trim() || undefined;
  const trimmedTech = params.technology?.trim() || undefined;
  const trimmedUser = params.username?.trim() || undefined;
  const hasFilter = Boolean(trimmedQuery || trimmedTech || trimmedUser);

  return useInfiniteQuery({
    queryKey: searchKeys.projects({
      query: trimmedQuery,
      technology: trimmedTech,
      username: trimmedUser,
    }),
    queryFn: ({ pageParam }) =>
      searchProjects({
        q: trimmedQuery,
        technology: trimmedTech,
        username: trimmedUser,
        cursor: pageParam ?? undefined,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled: enabled && hasFilter,
  });
}

export function useSearchTechnologies(query: string, enabled = true) {
  const trimmed = query.trim();
  return useInfiniteQuery({
    queryKey: searchKeys.technologies(trimmed),
    queryFn: ({ pageParam }) =>
      searchTechnologies({ q: trimmed, cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled: enabled && trimmed.length >= 1,
  });
}

export function useSearchHistory(enabled = true) {
  return useInfiniteQuery({
    queryKey: searchKeys.history(),
    queryFn: ({ pageParam }) =>
      fetchSearchHistory({ cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled,
  });
}

export function useRecordSearchHistory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: recordSearchHistory,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: searchKeys.history() });
    },
  });
}

export function useClearSearchHistory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: clearSearchHistory,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: searchKeys.history() });
    },
  });
}

export function useExploreDevelopers(enabled = true) {
  return useInfiniteQuery({
    queryKey: searchKeys.exploreDevelopers(),
    queryFn: ({ pageParam }) =>
      fetchExploreDevelopers({ cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled,
  });
}

export function useExplorePosts(enabled = true) {
  return useInfiniteQuery({
    queryKey: searchKeys.explorePosts(),
    queryFn: ({ pageParam }) =>
      fetchExplorePosts({ cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled,
  });
}

export function useExploreProjects(enabled = true) {
  return useInfiniteQuery({
    queryKey: searchKeys.exploreProjects(),
    queryFn: ({ pageParam }) =>
      fetchExploreProjects({ cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled,
  });
}
