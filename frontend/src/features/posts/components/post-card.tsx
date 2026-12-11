'use client';

import {
  ExternalLink,
  FolderGit2,
  Github,
  Heart,
  ImageIcon,
  MessageSquare,
  Trash2,
} from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardFooter, CardHeader } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import {
  useDeletePostMutation,
  useTogglePostLikeMutation,
} from '@/features/posts/api';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import { cn } from '@/lib/utils/cn';
import { useAuthStore } from '@/stores/auth-store';
import type { PostMediaResponse, PostResponse } from '@/types/api';

interface PostCardProps {
  post: PostResponse;
  onDeleted?: (postId: string) => void;
  className?: string;
}

function getInitials(name?: string | null, username?: string | null): string {
  const source = (name || username || 'DV').trim();
  const parts = source.split(/\s+/);
  if (parts.length >= 2 && parts[0]?.[0] && parts[1]?.[0]) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

function formatRelativeTime(isoDate: string): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return '';

  const diffSeconds = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSeconds < 60) return 'just now';
  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) return `${diffMinutes}m ago`;
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d ago`;

  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year:
      date.getFullYear() !== new Date().getFullYear() ? 'numeric' : undefined,
  }).format(date);
}

export function PostCard({ post, onDeleted, className }: PostCardProps) {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const currentUser = useAuthStore((state) => state.currentUser);

  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [lightboxMedia, setLightboxMedia] = useState<PostMediaResponse | null>(
    null,
  );

  const toggleLikeMutation = useTogglePostLikeMutation();
  const deletePostMutation = useDeletePostMutation();

  const isOwner = Boolean(
    currentUser &&
      ((currentUser.user_id && currentUser.user_id === post.author.id) ||
        currentUser.username === post.author.username),
  );

  const sortedMedia = [...post.media].sort((a, b) => a.position - b.position);

  const handleToggleLike = () => {
    if (!isAuthenticated) {
      toast({
        title: 'Sign in required',
        description: 'Please sign in to like posts.',
        variant: 'default',
      });
      return;
    }

    toggleLikeMutation.mutate(
      { postId: post.id, isLiked: post.is_liked },
      {
        onError: (error) => {
          toast({
            title: 'Could not update like',
            description: getErrorMessage(error),
            variant: 'destructive',
          });
        },
      },
    );
  };

  const handleConfirmDelete = () => {
    deletePostMutation.mutate(post.id, {
      onSuccess: () => {
        setDeleteDialogOpen(false);
        toast({ title: 'Post deleted', variant: 'success' });
        onDeleted?.(post.id);
      },
      onError: (error) => {
        toast({
          title: 'Failed to delete post',
          description: getErrorMessage(error),
          variant: 'destructive',
        });
      },
    });
  };

  return (
    <>
      <Card className={cn('overflow-hidden transition-colors', className)}>
        <CardHeader className="flex flex-row items-start justify-between gap-3 space-y-0 pb-3">
          <div className="flex min-w-0 items-center gap-3">
            <Link
              href={`/u/${post.author.username}`}
              className="shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-full"
            >
              <Avatar className="h-10 w-10">
                <AvatarImage
                  src={post.author.avatar_url}
                  alt={post.author.full_name || post.author.username}
                />
                <AvatarFallback>
                  {getInitials(post.author.full_name, post.author.username)}
                </AvatarFallback>
              </Avatar>
            </Link>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                <Link
                  href={`/u/${post.author.username}`}
                  className="truncate text-sm font-semibold text-foreground hover:underline"
                >
                  {post.author.full_name || post.author.username}
                </Link>
                <Link
                  href={`/u/${post.author.username}`}
                  className="truncate font-mono text-xs text-muted-foreground hover:text-foreground"
                >
                  @{post.author.username}
                </Link>
              </div>
              <div className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground">
                <Link href={`/posts/${post.id}`} className="hover:underline">
                  <time dateTime={post.created_at}>
                    {formatRelativeTime(post.created_at)}
                  </time>
                </Link>
                {post.status === 'DRAFT' ? (
                  <Badge variant="warning">Draft</Badge>
                ) : null}
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {post.post_type === 'PROJECT' ? (
              <Badge variant="default" className="gap-1">
                <FolderGit2 className="h-3 w-3" aria-hidden="true" />
                Project
              </Badge>
            ) : null}
            {post.post_type === 'MEDIA' ? (
              <Badge variant="secondary" className="gap-1">
                <ImageIcon className="h-3 w-3" aria-hidden="true" />
                Media
              </Badge>
            ) : null}

            {isOwner ? (
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={() => setDeleteDialogOpen(true)}
                className="h-8 w-8 text-muted-foreground hover:text-destructive"
                aria-label="Delete post"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </Button>
            ) : null}
          </div>
        </CardHeader>

        <CardContent className="space-y-4 pb-4">
          {post.content ? (
            <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-foreground">
              {post.content}
            </p>
          ) : null}

          {sortedMedia.length > 0 ? (
            <div
              className={cn(
                'grid gap-2',
                sortedMedia.length === 1 ? 'grid-cols-1' : 'grid-cols-2',
              )}
            >
              {sortedMedia.map((media) => (
                <button
                  key={media.id}
                  type="button"
                  onClick={() => setLightboxMedia(media)}
                  className="group relative overflow-hidden rounded-lg border border-border bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={media.url}
                    alt={media.alt_text || 'Post media attachment'}
                    loading="lazy"
                    className={cn(
                      'w-full object-cover transition-transform duration-200 group-hover:scale-[1.02]',
                      sortedMedia.length === 1 ? 'max-h-[460px]' : 'h-56',
                    )}
                  />
                </button>
              ))}
            </div>
          ) : null}

          {post.project_details ? (
            <div className="rounded-lg border border-border bg-muted/40 p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h3 className="text-base font-semibold text-foreground">
                  {post.project_details.title}
                </h3>
                <div className="flex items-center gap-2">
                  {post.project_details.github_url ? (
                    <a
                      href={post.project_details.github_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:bg-accent"
                    >
                      <Github className="h-3.5 w-3.5" aria-hidden="true" />
                      GitHub
                    </a>
                  ) : null}
                  {post.project_details.live_demo_url ? (
                    <a
                      href={post.project_details.live_demo_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-md border border-primary/30 bg-primary/10 px-2.5 py-1 text-xs font-medium text-primary transition-colors hover:bg-primary/20"
                    >
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                      Live Demo
                    </a>
                  ) : null}
                </div>
              </div>

              <p className="mt-2 whitespace-pre-wrap text-sm text-muted-foreground">
                {post.project_details.description}
              </p>

              {post.project_details.technologies.length > 0 ? (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {post.project_details.technologies.map((tech) => (
                    <Badge
                      key={tech.id}
                      variant="outline"
                      className="font-mono text-[11px]"
                    >
                      {tech.name}
                    </Badge>
                  ))}
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>

        <CardFooter className="flex items-center justify-between border-t border-border/60 pt-3">
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleToggleLike}
              disabled={toggleLikeMutation.isPending}
              aria-pressed={post.is_liked}
              aria-label={post.is_liked ? 'Unlike post' : 'Like post'}
              className={cn(
                'gap-1.5 px-2.5',
                post.is_liked
                  ? 'text-rose-500 hover:text-rose-600'
                  : 'text-muted-foreground',
              )}
            >
              <Heart
                className={cn('h-4 w-4', post.is_liked ? 'fill-current' : '')}
                aria-hidden="true"
              />
              <span className="font-mono text-xs">{post.like_count}</span>
            </Button>

            <Link
              href={`/posts/${post.id}`}
              className="inline-flex h-8 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
            >
              <MessageSquare className="h-4 w-4" aria-hidden="true" />
              <span className="font-mono">{post.comment_count}</span>
            </Link>
          </div>

          <Link
            href={`/posts/${post.id}`}
            className="text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
          >
            View discussion
          </Link>
        </CardFooter>
      </Card>

      {/* Delete confirmation dialog */}
      <Dialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete post</DialogTitle>
            <DialogDescription>
              Are you sure you want to delete this post? This action cannot be
              undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDeleteDialogOpen(false)}
              disabled={deletePostMutation.isPending}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={handleConfirmDelete}
              isLoading={deletePostMutation.isPending}
            >
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Media lightbox dialog */}
      <Dialog
        open={Boolean(lightboxMedia)}
        onOpenChange={(open) => {
          if (!open) setLightboxMedia(null);
        }}
      >
        <DialogContent className="max-w-3xl p-3">
          {lightboxMedia ? (
            <div className="space-y-2">
              <DialogHeader className="sr-only">
                <DialogTitle>Image preview</DialogTitle>
              </DialogHeader>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={lightboxMedia.url}
                alt={lightboxMedia.alt_text || 'Post media full preview'}
                className="max-h-[80vh] w-full rounded-lg object-contain"
              />
              {lightboxMedia.alt_text ? (
                <p className="px-2 pb-1 text-xs text-muted-foreground">
                  {lightboxMedia.alt_text}
                </p>
              ) : null}
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </>
  );
}
