'use client';

import {
  Code2,
  ExternalLink,
  FolderGit2,
  Heart,
  MessageCircle,
  Users,
} from 'lucide-react';
import Link from 'next/link';

import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import type {
  PostResponse,
  SocialUserSummary,
  TechnologySearchItem,
} from '@/types/api';

export function getInitials(name?: string | null, username?: string | null): string {
  const source = (name || username || 'DV').trim();
  const parts = source.split(/\s+/);
  if (parts.length >= 2 && parts[0]?.[0] && parts[1]?.[0]) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export function formatRelativeDate(isoDate: string): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return '';
  const diffMs = Date.now() - date.getTime();
  const diffMins = Math.floor(diffMs / 60_000);
  if (diffMins < 1) return 'just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d ago`;
  return date.toLocaleDateString();
}

export function DeveloperCard({ developer }: { developer: SocialUserSummary }) {
  return (
    <Card className="transition-colors hover:border-ring/50">
      <CardContent className="flex items-center justify-between gap-4 p-4">
        <Link
          href={`/u/${developer.username}`}
          className="flex min-w-0 flex-1 items-center gap-3"
        >
          <Avatar className="h-11 w-11 shrink-0">
            <AvatarImage
              src={developer.avatar_url}
              alt={developer.username}
            />
            <AvatarFallback>
              {getInitials(developer.full_name, developer.username)}
            </AvatarFallback>
          </Avatar>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className="truncate font-semibold text-foreground">
                {developer.full_name || developer.username}
              </span>
              <span className="truncate font-mono text-xs text-muted-foreground">
                @{developer.username}
              </span>
            </div>
            {developer.headline ? (
              <p className="mt-0.5 truncate text-sm text-muted-foreground">
                {developer.headline}
              </p>
            ) : null}
          </div>
        </Link>
        <Link href={`/u/${developer.username}`}>
          <Button variant="outline" size="sm">
            View profile
          </Button>
        </Link>
      </CardContent>
    </Card>
  );
}

export function PostSummaryCard({ post }: { post: PostResponse }) {
  const project = post.project_details;
  const firstMedia = post.media[0];

  return (
    <Card className="transition-colors hover:border-ring/50">
      <CardContent className="space-y-3 p-4">
        <div className="flex items-center justify-between gap-2">
          <Link
            href={`/u/${post.author.username}`}
            className="flex min-w-0 items-center gap-2.5"
          >
            <Avatar className="h-8 w-8">
              <AvatarImage src={post.author.avatar_url} alt={post.author.username} />
              <AvatarFallback>
                {getInitials(post.author.full_name, post.author.username)}
              </AvatarFallback>
            </Avatar>
            <div className="min-w-0">
              <span className="truncate text-sm font-medium text-foreground">
                {post.author.full_name || post.author.username}
              </span>
              <span className="ml-1.5 font-mono text-xs text-muted-foreground">
                @{post.author.username}
              </span>
            </div>
          </Link>
          <div className="flex items-center gap-2">
            <Badge variant={post.post_type === 'PROJECT' ? 'default' : 'secondary'}>
              {post.post_type}
            </Badge>
            <span className="text-xs text-muted-foreground">
              {formatRelativeDate(post.created_at)}
            </span>
          </div>
        </div>

        {project ? (
          <div className="rounded-lg border border-border bg-muted/30 p-3">
            <div className="flex items-start justify-between gap-2">
              <Link
                href={`/posts/${post.id}`}
                className="font-semibold text-foreground hover:underline"
              >
                {project.title}
              </Link>
              <div className="flex shrink-0 items-center gap-2">
                {project.github_url ? (
                  <a
                    href={project.github_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                  >
                    <FolderGit2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Code
                  </a>
                ) : null}
                {project.live_demo_url ? (
                  <a
                    href={project.live_demo_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                  >
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    Demo
                  </a>
                ) : null}
              </div>
            </div>
            <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
              {project.description}
            </p>
            {project.technologies.length > 0 ? (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {project.technologies.map((tech) => (
                  <Badge key={tech.id} variant="outline" className="font-mono text-[11px]">
                    {tech.name}
                  </Badge>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {post.content ? (
          <Link href={`/posts/${post.id}`} className="block">
            <p className="line-clamp-3 whitespace-pre-wrap text-sm text-foreground/90">
              {post.content}
            </p>
          </Link>
        ) : null}

        {firstMedia ? (
          <Link href={`/posts/${post.id}`} className="block overflow-hidden rounded-lg border border-border">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={firstMedia.url}
              alt={firstMedia.alt_text || 'Post media'}
              className="max-h-64 w-full object-cover"
            />
          </Link>
        ) : null}

        <div className="flex items-center justify-between pt-1 text-xs text-muted-foreground">
          <div className="flex items-center gap-4">
            <span className="inline-flex items-center gap-1">
              <Heart className="h-3.5 w-3.5" aria-hidden="true" />
              {post.like_count}
            </span>
            <span className="inline-flex items-center gap-1">
              <MessageCircle className="h-3.5 w-3.5" aria-hidden="true" />
              {post.comment_count}
            </span>
          </div>
          <Link
            href={`/posts/${post.id}`}
            className="font-medium text-primary hover:underline"
          >
            View post
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}

export function TechnologyCard({
  technology,
  onSelect,
}: {
  technology: TechnologySearchItem;
  onSelect?: (techName: string) => void;
}) {
  return (
    <Card className="transition-colors hover:border-ring/50">
      <CardContent className="flex items-center justify-between gap-4 p-4">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-border bg-muted text-primary">
            <Code2 className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <div className="truncate font-mono text-sm font-semibold text-foreground">
              {technology.name}
            </div>
            <div className="mt-0.5 flex items-center gap-3 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1">
                <Users className="h-3 w-3" aria-hidden="true" />
                {technology.developer_count} developers
              </span>
              <span className="inline-flex items-center gap-1">
                <FolderGit2 className="h-3 w-3" aria-hidden="true" />
                {technology.project_count} projects
              </span>
            </div>
          </div>
        </div>
        {onSelect ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => onSelect(technology.name)}
          >
            View projects
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function DiscoveryListSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading results">
      {Array.from({ length: count }).map((_, index) => (
        <Card key={index}>
          <CardContent className="flex items-center gap-3 p-4">
            <Skeleton className="h-10 w-10 rounded-full" />
            <div className="flex-1 space-y-2">
              <Skeleton className="h-4 w-1/3" />
              <Skeleton className="h-3 w-2/3" />
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export function CursorLoadMore({
  hasNextPage,
  isFetchingNextPage,
  onLoadMore,
}: {
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  onLoadMore: () => void;
}) {
  if (!hasNextPage) return null;

  return (
    <div className="flex justify-center pt-2">
      <Button
        variant="outline"
        onClick={onLoadMore}
        isLoading={isFetchingNextPage}
      >
        {isFetchingNextPage ? 'Loading more...' : 'Load more'}
      </Button>
    </div>
  );
}
