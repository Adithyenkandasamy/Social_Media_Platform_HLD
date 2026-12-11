'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import {
  ArrowLeft,
  MessageSquare,
  Pencil,
  Reply,
  Send,
  Trash2,
} from 'lucide-react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { EmptyState } from '@/components/shared/empty-state';
import { ErrorState } from '@/components/shared/error-state';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Textarea } from '@/components/ui/textarea';
import {
  useCreateCommentMutation,
  useDeleteCommentMutation,
  usePostCommentsInfiniteQuery,
  usePostQuery,
  useUpdateCommentMutation,
} from '@/features/posts/api';
import { PostCard } from '@/features/posts/components/post-card';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import { useAuthStore } from '@/stores/auth-store';
import type {
  CommentAuthorPublic,
  CommentReplyResponse,
  CommentResponse,
} from '@/types/api';

const commentSchema = z.object({
  content: z
    .string()
    .trim()
    .min(1, 'Comment cannot be empty.')
    .max(2000, 'Comment cannot exceed 2,000 characters.'),
});

type CommentFormValues = z.infer<typeof commentSchema>;

function getInitials(name?: string | null, username?: string | null): string {
  const source = (name || username || 'DV').trim();
  const parts = source.split(/\s+/);
  if (parts.length >= 2 && parts[0]?.[0] && parts[1]?.[0]) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

function formatCommentTime(isoDate: string): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(date);
}

function isCommentAuthor(
  author: CommentAuthorPublic | null,
  currentUser: { user_id?: string; username: string } | null,
): boolean {
  if (!author || !currentUser) return false;
  if (currentUser.user_id && currentUser.user_id === author.id) return true;
  return currentUser.username === author.username;
}

interface InlineCommentEditorProps {
  initialContent: string;
  isPending: boolean;
  onCancel: () => void;
  onSave: (content: string) => void;
}

function InlineCommentEditor({
  initialContent,
  isPending,
  onCancel,
  onSave,
}: InlineCommentEditorProps) {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<CommentFormValues>({
    resolver: zodResolver(commentSchema),
    defaultValues: { content: initialContent },
  });

  return (
    <form
      onSubmit={handleSubmit((values) => onSave(values.content))}
      className="mt-2 space-y-2"
    >
      <Textarea rows={2} {...register('content')} />
      {errors.content ? (
        <p className="text-xs text-destructive">{errors.content.message}</p>
      ) : null}
      <div className="flex items-center gap-2">
        <Button type="submit" size="sm" isLoading={isPending}>
          Save
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onCancel}
          disabled={isPending}
        >
          Cancel
        </Button>
      </div>
    </form>
  );
}

interface InlineReplyFormProps {
  isPending: boolean;
  onCancel: () => void;
  onSubmitReply: (content: string) => void;
}

function InlineReplyForm({
  isPending,
  onCancel,
  onSubmitReply,
}: InlineReplyFormProps) {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<CommentFormValues>({
    resolver: zodResolver(commentSchema),
    defaultValues: { content: '' },
  });

  return (
    <form
      onSubmit={handleSubmit((values) => onSubmitReply(values.content))}
      className="mt-3 space-y-2 rounded-lg border border-border bg-muted/30 p-3"
    >
      <Textarea
        rows={2}
        placeholder="Write a reply..."
        {...register('content')}
      />
      {errors.content ? (
        <p className="text-xs text-destructive">{errors.content.message}</p>
      ) : null}
      <div className="flex items-center gap-2">
        <Button type="submit" size="sm" isLoading={isPending}>
          <Send className="h-3.5 w-3.5" aria-hidden="true" />
          Reply
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onCancel}
          disabled={isPending}
        >
          Cancel
        </Button>
      </div>
    </form>
  );
}

interface ReplyItemProps {
  reply: CommentReplyResponse;
  postId: string;
}

function ReplyItem({ reply, postId }: ReplyItemProps) {
  const currentUser = useAuthStore((state) => state.currentUser);
  const [isEditing, setIsEditing] = useState(false);

  const updateCommentMutation = useUpdateCommentMutation(postId);
  const deleteCommentMutation = useDeleteCommentMutation(postId);

  const isOwner = isCommentAuthor(reply.author, currentUser);
  const isEdited = reply.updated_at !== reply.created_at;

  const handleUpdate = (content: string) => {
    updateCommentMutation.mutate(
      { commentId: reply.id, payload: { content } },
      {
        onSuccess: () => {
          setIsEditing(false);
          toast({ title: 'Reply updated', variant: 'success' });
        },
        onError: (error) => {
          toast({
            title: 'Failed to update reply',
            description: getErrorMessage(error),
            variant: 'destructive',
          });
        },
      },
    );
  };

  const handleDelete = () => {
    deleteCommentMutation.mutate(reply.id, {
      onSuccess: () => {
        toast({ title: 'Reply deleted', variant: 'success' });
      },
      onError: (error) => {
        toast({
          title: 'Failed to delete reply',
          description: getErrorMessage(error),
          variant: 'destructive',
        });
      },
    });
  };

  return (
    <div className="flex gap-3 rounded-lg border border-border/70 bg-muted/20 p-3">
      <Link href={`/u/${reply.author.username}`} className="shrink-0">
        <Avatar className="h-7 w-7">
          <AvatarImage
            src={reply.author.avatar_url}
            alt={reply.author.full_name || reply.author.username}
          />
          <AvatarFallback>
            {getInitials(reply.author.full_name, reply.author.username)}
          </AvatarFallback>
        </Avatar>
      </Link>

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
            <Link
              href={`/u/${reply.author.username}`}
              className="font-semibold text-foreground hover:underline"
            >
              {reply.author.full_name || reply.author.username}
            </Link>
            <span className="font-mono text-muted-foreground">
              @{reply.author.username}
            </span>
            <span className="text-muted-foreground">
              · {formatCommentTime(reply.created_at)}
            </span>
            {isEdited ? (
              <span className="text-muted-foreground">(edited)</span>
            ) : null}
          </div>

          {isOwner && !isEditing ? (
            <div className="flex items-center gap-1">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setIsEditing(true)}
                className="h-7 px-2 text-xs text-muted-foreground"
                aria-label="Edit reply"
              >
                <Pencil className="h-3 w-3" />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={handleDelete}
                disabled={deleteCommentMutation.isPending}
                className="h-7 px-2 text-xs text-muted-foreground hover:text-destructive"
                aria-label="Delete reply"
              >
                <Trash2 className="h-3 w-3" />
              </Button>
            </div>
          ) : null}
        </div>

        {isEditing ? (
          <InlineCommentEditor
            initialContent={reply.content}
            isPending={updateCommentMutation.isPending}
            onCancel={() => setIsEditing(false)}
            onSave={handleUpdate}
          />
        ) : (
          <p className="mt-1 whitespace-pre-wrap break-words text-sm text-foreground">
            {reply.content}
          </p>
        )}
      </div>
    </div>
  );
}

interface CommentThreadProps {
  comment: CommentResponse;
  postId: string;
}

function CommentThread({ comment, postId }: CommentThreadProps) {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const currentUser = useAuthStore((state) => state.currentUser);

  const [isReplying, setIsReplying] = useState(false);
  const [isEditing, setIsEditing] = useState(false);

  const createCommentMutation = useCreateCommentMutation(postId);
  const updateCommentMutation = useUpdateCommentMutation(postId);
  const deleteCommentMutation = useDeleteCommentMutation(postId);

  const isOwner = isCommentAuthor(comment.author, currentUser);
  const isEdited = !comment.is_deleted && comment.updated_at !== comment.created_at;

  const handleReply = (content: string) => {
    createCommentMutation.mutate(
      { content, parent_id: comment.id },
      {
        onSuccess: () => {
          setIsReplying(false);
          toast({ title: 'Reply posted', variant: 'success' });
        },
        onError: (error) => {
          toast({
            title: 'Failed to post reply',
            description: getErrorMessage(error),
            variant: 'destructive',
          });
        },
      },
    );
  };

  const handleUpdate = (content: string) => {
    updateCommentMutation.mutate(
      { commentId: comment.id, payload: { content } },
      {
        onSuccess: () => {
          setIsEditing(false);
          toast({ title: 'Comment updated', variant: 'success' });
        },
        onError: (error) => {
          toast({
            title: 'Failed to update comment',
            description: getErrorMessage(error),
            variant: 'destructive',
          });
        },
      },
    );
  };

  const handleDelete = () => {
    deleteCommentMutation.mutate(comment.id, {
      onSuccess: () => {
        toast({ title: 'Comment deleted', variant: 'success' });
      },
      onError: (error) => {
        toast({
          title: 'Failed to delete comment',
          description: getErrorMessage(error),
          variant: 'destructive',
        });
      },
    });
  };

  return (
    <div className="space-y-3 border-b border-border/60 pb-4 last:border-b-0 last:pb-0">
      <div className="flex gap-3">
        {comment.author && !comment.is_deleted ? (
          <Link href={`/u/${comment.author.username}`} className="shrink-0">
            <Avatar className="h-8 w-8">
              <AvatarImage
                src={comment.author.avatar_url}
                alt={comment.author.full_name || comment.author.username}
              />
              <AvatarFallback>
                {getInitials(comment.author.full_name, comment.author.username)}
              </AvatarFallback>
            </Avatar>
          </Link>
        ) : (
          <Avatar className="h-8 w-8 shrink-0">
            <AvatarFallback>--</AvatarFallback>
          </Avatar>
        )}

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
              {comment.author && !comment.is_deleted ? (
                <>
                  <Link
                    href={`/u/${comment.author.username}`}
                    className="font-semibold text-foreground hover:underline"
                  >
                    {comment.author.full_name || comment.author.username}
                  </Link>
                  <span className="font-mono text-muted-foreground">
                    @{comment.author.username}
                  </span>
                </>
              ) : (
                <span className="font-medium text-muted-foreground">
                  [deleted]
                </span>
              )}
              <span className="text-muted-foreground">
                · {formatCommentTime(comment.created_at)}
              </span>
              {isEdited ? (
                <span className="text-muted-foreground">(edited)</span>
              ) : null}
            </div>

            {!comment.is_deleted && isAuthenticated ? (
              <div className="flex items-center gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setIsReplying((prev) => !prev)}
                  className="h-7 gap-1 px-2 text-xs text-muted-foreground"
                >
                  <Reply className="h-3 w-3" aria-hidden="true" />
                  Reply
                </Button>

                {isOwner && !isEditing ? (
                  <>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setIsEditing(true)}
                      className="h-7 px-2 text-xs text-muted-foreground"
                      aria-label="Edit comment"
                    >
                      <Pencil className="h-3 w-3" />
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={handleDelete}
                      disabled={deleteCommentMutation.isPending}
                      className="h-7 px-2 text-xs text-muted-foreground hover:text-destructive"
                      aria-label="Delete comment"
                    >
                      <Trash2 className="h-3 w-3" />
                    </Button>
                  </>
                ) : null}
              </div>
            ) : null}
          </div>

          {comment.is_deleted ? (
            <p className="mt-1 text-sm italic text-muted-foreground">
              This comment has been deleted.
            </p>
          ) : isEditing ? (
            <InlineCommentEditor
              initialContent={comment.content}
              isPending={updateCommentMutation.isPending}
              onCancel={() => setIsEditing(false)}
              onSave={handleUpdate}
            />
          ) : (
            <p className="mt-1 whitespace-pre-wrap break-words text-sm text-foreground">
              {comment.content}
            </p>
          )}

          {isReplying ? (
            <InlineReplyForm
              isPending={createCommentMutation.isPending}
              onCancel={() => setIsReplying(false)}
              onSubmitReply={handleReply}
            />
          ) : null}

          {comment.replies.length > 0 ? (
            <div className="mt-3 space-y-2.5 pl-2 sm:pl-4">
              {comment.replies.map((reply) => (
                <ReplyItem key={reply.id} reply={reply} postId={postId} />
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

export default function PostDetailPage() {
  const params = useParams<{ postId: string }>();
  const router = useRouter();
  const postId = typeof params.postId === 'string' ? params.postId : '';

  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);

  const postQuery = usePostQuery(postId);
  const commentsQuery = usePostCommentsInfiniteQuery(postId);
  const createCommentMutation = useCreateCommentMutation(postId);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<CommentFormValues>({
    resolver: zodResolver(commentSchema),
    defaultValues: { content: '' },
  });

  const handleCreateComment = (values: CommentFormValues) => {
    createCommentMutation.mutate(
      { content: values.content },
      {
        onSuccess: () => {
          reset();
          toast({ title: 'Comment posted', variant: 'success' });
        },
        onError: (error) => {
          toast({
            title: 'Failed to post comment',
            description: getErrorMessage(error),
            variant: 'destructive',
          });
        },
      },
    );
  };

  const comments =
    commentsQuery.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <Link
          href="/feed"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to feed
        </Link>
      </div>

      {postQuery.isLoading ? (
        <Card className="space-y-4 p-5">
          <div className="flex items-center gap-3">
            <Skeleton className="h-10 w-10 rounded-full" />
            <div className="space-y-2">
              <Skeleton className="h-4 w-40" />
              <Skeleton className="h-3 w-24" />
            </div>
          </div>
          <Skeleton className="h-24 w-full" />
        </Card>
      ) : postQuery.isError ? (
        <ErrorState
          title="Could not load post"
          message={getErrorMessage(postQuery.error)}
          onRetry={() => void postQuery.refetch()}
        />
      ) : postQuery.data ? (
        <>
          <PostCard
            post={postQuery.data}
            onDeleted={() => router.push('/feed')}
          />

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <MessageSquare className="h-4 w-4" aria-hidden="true" />
                Discussion ({postQuery.data.comment_count})
              </CardTitle>
            </CardHeader>

            <CardContent className="space-y-6">
              {isAuthenticated ? (
                <form
                  onSubmit={handleSubmit(handleCreateComment)}
                  className="space-y-2"
                >
                  <Textarea
                    rows={3}
                    placeholder="Add a comment to the discussion..."
                    {...register('content')}
                  />
                  {errors.content ? (
                    <p className="text-xs text-destructive">
                      {errors.content.message}
                    </p>
                  ) : null}
                  <div className="flex justify-end">
                    <Button
                      type="submit"
                      size="sm"
                      isLoading={createCommentMutation.isPending}
                    >
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                      Post comment
                    </Button>
                  </div>
                </form>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-muted/30 p-3 text-sm">
                  <span className="text-muted-foreground">
                    Sign in to join the conversation and reply to comments.
                  </span>
                  <Link
                    href="/login"
                    className="inline-flex h-8 items-center rounded-md bg-primary px-3 text-xs font-medium text-primary-foreground transition-colors hover:bg-primary/90"
                  >
                    Sign in
                  </Link>
                </div>
              )}

              {commentsQuery.isLoading ? (
                <div className="space-y-3">
                  {[0, 1].map((idx) => (
                    <div key={idx} className="flex gap-3">
                      <Skeleton className="h-8 w-8 rounded-full" />
                      <div className="flex-1 space-y-2">
                        <Skeleton className="h-3.5 w-32" />
                        <Skeleton className="h-4 w-full" />
                      </div>
                    </div>
                  ))}
                </div>
              ) : commentsQuery.isError ? (
                <ErrorState
                  title="Could not load comments"
                  message={getErrorMessage(commentsQuery.error)}
                  onRetry={() => void commentsQuery.refetch()}
                />
              ) : comments.length === 0 ? (
                <EmptyState
                  icon={MessageSquare}
                  title="No comments yet"
                  description="Start the discussion by posting the first comment above."
                />
              ) : (
                <div className="space-y-4">
                  {comments.map((comment) => (
                    <CommentThread
                      key={comment.id}
                      comment={comment}
                      postId={postId}
                    />
                  ))}

                  {commentsQuery.hasNextPage ? (
                    <div className="flex justify-center pt-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => void commentsQuery.fetchNextPage()}
                        isLoading={commentsQuery.isFetchingNextPage}
                      >
                        Load more comments
                      </Button>
                    </div>
                  ) : null}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
