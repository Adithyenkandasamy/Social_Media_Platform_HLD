import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';
import type {
  CommentCreateRequest,
  CommentListResponse,
  CommentResponse,
  CommentUpdateRequest,
  LikeStatusResponse,
  MessageResponse,
  PostCreateRequest,
  PostListResponse,
  PostMediaResponse,
  PostResponse,
  PostUpdateRequest,
  ProjectPostCreateRequest,
} from '@/types/api';

export const postKeys = {
  all: ['posts'] as const,
  details: () => [...postKeys.all, 'detail'] as const,
  detail: (postId: string) => [...postKeys.details(), postId] as const,
  comments: (postId: string) => [...postKeys.all, 'comments', postId] as const,
};

export interface UploadPostMediaParams {
  file: File;
  altText?: string;
  position?: number;
}

export async function getPost(postId: string): Promise<PostResponse> {
  const { data } = await apiClient.get<PostResponse>(`/posts/${postId}`);
  return data;
}

export async function createPost(payload: PostCreateRequest): Promise<PostResponse> {
  const { data } = await apiClient.post<PostResponse>('/posts/', payload);
  return data;
}

export async function createProjectPost(
  payload: ProjectPostCreateRequest,
): Promise<PostResponse> {
  const { data } = await apiClient.post<PostResponse>('/posts/projects', payload);
  return data;
}

export async function updatePost(
  postId: string,
  payload: PostUpdateRequest,
): Promise<PostResponse> {
  const { data } = await apiClient.put<PostResponse>(`/posts/${postId}`, payload);
  return data;
}

export async function deletePost(postId: string): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(`/posts/${postId}`);
  return data;
}

export async function uploadPostMedia(
  postId: string,
  params: UploadPostMediaParams,
): Promise<PostMediaResponse> {
  const formData = new FormData();
  formData.append('file', params.file);
  if (params.altText !== undefined && params.altText.trim() !== '') {
    formData.append('alt_text', params.altText.trim());
  }
  if (params.position !== undefined) {
    formData.append('position', String(params.position));
  }

  const { data } = await apiClient.post<PostMediaResponse>(
    `/posts/${postId}/media`,
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    },
  );
  return data;
}

export async function deletePostMedia(
  postId: string,
  mediaId: string,
): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(
    `/posts/${postId}/media/${mediaId}`,
  );
  return data;
}

export async function likePost(postId: string): Promise<LikeStatusResponse> {
  const { data } = await apiClient.post<LikeStatusResponse>(`/posts/${postId}/like`);
  return data;
}

export async function unlikePost(postId: string): Promise<LikeStatusResponse> {
  const { data } = await apiClient.delete<LikeStatusResponse>(`/posts/${postId}/like`);
  return data;
}

export async function getPostComments(
  postId: string,
  params?: { cursor?: string | null; limit?: number },
): Promise<CommentListResponse> {
  const { data } = await apiClient.get<CommentListResponse>(
    `/posts/${postId}/comments`,
    {
      params: {
        cursor: params?.cursor ?? undefined,
        limit: params?.limit ?? 20,
      },
    },
  );
  return data;
}

export async function createComment(
  postId: string,
  payload: CommentCreateRequest,
): Promise<CommentResponse> {
  const { data } = await apiClient.post<CommentResponse>(
    `/posts/${postId}/comments`,
    payload,
  );
  return data;
}

export async function updateComment(
  commentId: string,
  payload: CommentUpdateRequest,
): Promise<CommentResponse> {
  const { data } = await apiClient.put<CommentResponse>(
    `/comments/${commentId}`,
    payload,
  );
  return data;
}

export async function deleteComment(commentId: string): Promise<MessageResponse> {
  const { data } = await apiClient.delete<MessageResponse>(`/comments/${commentId}`);
  return data;
}

export function usePostQuery(postId: string, enabled = true) {
  return useQuery({
    queryKey: postKeys.detail(postId),
    queryFn: () => getPost(postId),
    enabled: Boolean(postId) && enabled,
  });
}

function updatePostInInfiniteList(
  oldData: InfiniteData<PostListResponse> | undefined,
  postId: string,
  updater: (post: PostResponse) => PostResponse,
): InfiniteData<PostListResponse> | undefined {
  if (!oldData) return oldData;
  return {
    ...oldData,
    pages: oldData.pages.map((page) => ({
      ...page,
      items: page.items.map((item) => (item.id === postId ? updater(item) : item)),
    })),
  };
}

function removePostFromInfiniteList(
  oldData: InfiniteData<PostListResponse> | undefined,
  postId: string,
): InfiniteData<PostListResponse> | undefined {
  if (!oldData) return oldData;
  return {
    ...oldData,
    pages: oldData.pages.map((page) => ({
      ...page,
      items: page.items.filter((item) => item.id !== postId),
    })),
  };
}

export function useTogglePostLikeMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ postId, isLiked }: { postId: string; isLiked: boolean }) =>
      isLiked ? unlikePost(postId) : likePost(postId),
    onSuccess: (result) => {
      queryClient.setQueryData<PostResponse>(
        postKeys.detail(result.post_id),
        (old) =>
          old
            ? { ...old, is_liked: result.liked, like_count: result.like_count }
            : old,
      );

      queryClient.setQueriesData<InfiniteData<PostListResponse>>(
        { queryKey: ['feed'] },
        (old) =>
          updatePostInInfiniteList(old, result.post_id, (post) => ({
            ...post,
            is_liked: result.liked,
            like_count: result.like_count,
          })),
      );
    },
  });
}

export function useDeletePostMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (postId: string) => deletePost(postId),
    onSuccess: (_, postId) => {
      queryClient.removeQueries({ queryKey: postKeys.detail(postId) });
      queryClient.setQueriesData<InfiniteData<PostListResponse>>(
        { queryKey: ['feed'] },
        (old) => removePostFromInfiniteList(old, postId),
      );
      void queryClient.invalidateQueries({ queryKey: ['feed'] });
    },
  });
}

export function usePostCommentsInfiniteQuery(postId: string, limit = 20) {
  return useInfiniteQuery({
    queryKey: postKeys.comments(postId),
    queryFn: ({ pageParam }) =>
      getPostComments(postId, { cursor: pageParam, limit }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.has_more ? lastPage.next_cursor : undefined,
    enabled: Boolean(postId),
  });
}

export function useCreateCommentMutation(postId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CommentCreateRequest) => createComment(postId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: postKeys.comments(postId) });
      queryClient.setQueryData<PostResponse>(postKeys.detail(postId), (old) =>
        old ? { ...old, comment_count: old.comment_count + 1 } : old,
      );
      queryClient.setQueriesData<InfiniteData<PostListResponse>>(
        { queryKey: ['feed'] },
        (old) =>
          updatePostInInfiniteList(old, postId, (post) => ({
            ...post,
            comment_count: post.comment_count + 1,
          })),
      );
    },
  });
}

export function useUpdateCommentMutation(postId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      commentId,
      payload,
    }: {
      commentId: string;
      payload: CommentUpdateRequest;
    }) => updateComment(commentId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: postKeys.comments(postId) });
    },
  });
}

export function useDeleteCommentMutation(postId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (commentId: string) => deleteComment(commentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: postKeys.comments(postId) });
      void queryClient.invalidateQueries({ queryKey: postKeys.detail(postId) });
    },
  });
}
