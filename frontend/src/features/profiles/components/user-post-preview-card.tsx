'use client';

import { ExternalLink, Github, Heart, MessageSquare } from 'lucide-react';
import Link from 'next/link';

import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardFooter, CardHeader } from '@/components/ui/card';
import { cn } from '@/lib/utils/cn';
import type { PostResponse } from '@/types/api';

interface UserPostPreviewCardProps {
  post: PostResponse;
  onToggleLike: (postId: string, currentlyLiked: boolean) => void;
  isLiking: boolean;
  canInteract: boolean;
}

export function UserPostPreviewCard({
  post,
  onToggleLike,
  isLiking,
  canInteract,
}: UserPostPreviewCardProps) {
  const formattedDate = new Date(post.created_at).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-3 pb-3">
        <div className="flex items-center gap-3">
          <Avatar className="h-9 w-9">
            <AvatarImage
              src={post.author.avatar_url}
              alt={post.author.username}
            />
            <AvatarFallback>
              {(post.author.full_name || post.author.username).slice(0, 2).toUpperCase()}
            </AvatarFallback>
          </Avatar>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-foreground">
                {post.author.full_name || post.author.username}
              </span>
              <span className="font-mono text-xs text-muted-foreground">
                @{post.author.username}
              </span>
            </div>
            <time
              dateTime={post.created_at}
              className="text-xs text-muted-foreground"
            >
              {formattedDate}
            </time>
          </div>
        </div>

        <Badge variant="outline" className="font-mono text-[11px]">
          {post.post_type}
        </Badge>
      </CardHeader>

      <CardContent className="space-y-3">
        {post.content ? (
          <p className="whitespace-pre-line text-sm leading-relaxed text-foreground">
            {post.content}
          </p>
        ) : null}

        {post.project_details ? (
          <div className="space-y-2.5 rounded-lg border border-border bg-surface p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h4 className="font-semibold text-foreground">
                {post.project_details.title}
              </h4>
              <div className="flex items-center gap-2">
                {post.project_details.github_url ? (
                  <a
                    href={post.project_details.github_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
                  >
                    <Github className="h-3.5 w-3.5" aria-hidden="true" />
                    Code
                  </a>
                ) : null}
                {post.project_details.live_demo_url ? (
                  <a
                    href={post.project_details.live_demo_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                  >
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    Demo
                  </a>
                ) : null}
              </div>
            </div>
            <p className="text-sm text-muted-foreground">
              {post.project_details.description}
            </p>
            {post.project_details.technologies.length > 0 ? (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {post.project_details.technologies.map((tech) => (
                  <Badge key={tech.id} variant="secondary" className="font-mono text-[11px]">
                    {tech.name}
                  </Badge>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {post.media.length > 0 ? (
          <div
            className={cn(
              'grid gap-2',
              post.media.length === 1 ? 'grid-cols-1' : 'grid-cols-2',
            )}
          >
            {post.media.map((media) => (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                key={media.id}
                src={media.url}
                alt={media.alt_text || 'Post media'}
                className="max-h-80 w-full rounded-lg border border-border object-cover"
              />
            ))}
          </div>
        ) : null}
      </CardContent>

      <CardFooter className="gap-3 border-t border-border pt-3">
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={!canInteract || isLiking}
          onClick={() => onToggleLike(post.id, post.is_liked)}
          aria-pressed={post.is_liked}
          className={cn(
            'gap-1.5',
            post.is_liked ? 'text-red-500 hover:text-red-500' : 'text-muted-foreground',
          )}
        >
          <Heart
            className={cn('h-4 w-4', post.is_liked && 'fill-current')}
            aria-hidden="true"
          />
          <span className="font-mono text-xs">{post.like_count}</span>
        </Button>

        <Link
          href={`/posts/${post.id}`}
          className="inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-xs font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
        >
          <MessageSquare className="h-4 w-4" aria-hidden="true" />
          <span className="font-mono">{post.comment_count}</span>
          <span>Comments</span>
        </Link>
      </CardFooter>
    </Card>
  );
}
