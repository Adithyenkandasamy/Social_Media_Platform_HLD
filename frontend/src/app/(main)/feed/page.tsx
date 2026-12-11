'use client';

import {
  Clock,
  FolderGit2,
  LogIn,
  PlusSquare,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useEffect, useState } from 'react';

import { EmptyState } from '@/components/shared/empty-state';
import { ErrorState } from '@/components/shared/error-state';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import { type FeedTab, useFeedInfiniteQuery } from '@/features/feed/api';
import { PostCard } from '@/features/posts/components/post-card';
import { getErrorMessage } from '@/lib/api/errors';
import { cn } from '@/lib/utils/cn';
import { useAuthStore } from '@/stores/auth-store';

interface TabConfig {
  id: FeedTab;
  label: string;
  requiresAuth: boolean;
  icon: React.ComponentType<{ className?: string }>;
}

const FEED_TABS: TabConfig[] = [
  { id: 'following', label: 'Following', requiresAuth: true, icon: Users },
  { id: 'for-you', label: 'For You', requiresAuth: true, icon: Sparkles },
  { id: 'latest', label: 'Latest', requiresAuth: false, icon: Clock },
  { id: 'projects', label: 'Projects', requiresAuth: false, icon: FolderGit2 },
];

function FeedSkeletonList() {
  return (
    <div className="space-y-4">
      {[0, 1, 2].map((index) => (
        <Card key={index} className="space-y-4 p-5">
          <div className="flex items-center gap-3">
            <Skeleton className="h-10 w-10 rounded-full" />
            <div className="space-y-2">
              <Skeleton className="h-4 w-36" />
              <Skeleton className="h-3 w-24" />
            </div>
          </div>
          <div className="space-y-2">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-4/5" />
          </div>
          <div className="flex gap-4 pt-2">
            <Skeleton className="h-7 w-16" />
            <Skeleton className="h-7 w-16" />
          </div>
        </Card>
      ))}
    </div>
  );
}

export default function FeedPage() {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const isBootstrapping = useAuthStore((state) => state.isBootstrapping);

  const [activeTab, setActiveTab] = useState<FeedTab>('latest');
  const [hasInitializedTab, setHasInitializedTab] = useState(false);
  const [skillInput, setSkillInput] = useState('');
  const [debouncedSkill, setDebouncedSkill] = useState('');

  useEffect(() => {
    if (!isBootstrapping && !hasInitializedTab) {
      setActiveTab(isAuthenticated ? 'following' : 'latest');
      setHasInitializedTab(true);
    }
  }, [isAuthenticated, isBootstrapping, hasInitializedTab]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSkill(skillInput.trim());
    }, 300);
    return () => clearTimeout(timer);
  }, [skillInput]);

  const activeConfig = FEED_TABS.find((tab) => tab.id === activeTab);
  const blockedByAuth = Boolean(activeConfig?.requiresAuth && !isAuthenticated);

  const feedQuery = useFeedInfiniteQuery(activeTab, {
    skill: activeTab === 'projects' ? debouncedSkill : undefined,
    enabled: !isBootstrapping && !blockedByAuth,
  });

  const posts = feedQuery.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">
            Developer Feed
          </h1>
          <p className="text-sm text-muted-foreground">
            Updates, architecture snapshots, and project showcases from the community.
          </p>
        </div>

        <Link
          href="/create"
          className="inline-flex h-9 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
        >
          <PlusSquare className="h-4 w-4" aria-hidden="true" />
          New post
        </Link>
      </div>

      {/* Feed Tabs */}
      <div
        role="tablist"
        aria-label="Feed views"
        className="flex flex-wrap items-center gap-1.5 rounded-xl border border-border bg-card p-1.5"
      >
        {FEED_TABS.map((tab) => {
          const Icon = tab.icon;
          const isSelected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isSelected}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                'inline-flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                isSelected
                  ? 'bg-primary text-primary-foreground shadow-sm'
                  : 'text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Projects skill filter */}
      {activeTab === 'projects' ? (
        <div className="flex items-center gap-2 rounded-xl border border-border bg-card p-3">
          <div className="relative flex-1">
            <Input
              value={skillInput}
              onChange={(event) => setSkillInput(event.target.value)}
              placeholder="Filter projects by technology (e.g. TypeScript, Rust, FastAPI)..."
              aria-label="Filter projects by skill"
              className="pr-9"
            />
            {skillInput ? (
              <button
                type="button"
                onClick={() => {
                  setSkillInput('');
                  setDebouncedSkill('');
                }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
                aria-label="Clear skill filter"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* Feed Content */}
      {isBootstrapping ? (
        <FeedSkeletonList />
      ) : blockedByAuth ? (
        <EmptyState
          icon={LogIn}
          title="Sign in to view this feed"
          description={
            activeTab === 'following'
              ? 'Follow developers to see their latest posts and project showcases here.'
              : 'Sign in to get personalized recommendations tailored to your skills.'
          }
          action={
            <div className="flex items-center gap-2">
              <Link
                href="/login"
                className="inline-flex h-9 items-center justify-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
              >
                Sign in
              </Link>
              <Button
                type="button"
                variant="outline"
                onClick={() => setActiveTab('latest')}
              >
                Browse Latest
              </Button>
            </div>
          }
        />
      ) : feedQuery.isLoading ? (
        <FeedSkeletonList />
      ) : feedQuery.isError ? (
        <ErrorState
          title="Could not load feed"
          message={getErrorMessage(feedQuery.error)}
          onRetry={() => void feedQuery.refetch()}
        />
      ) : posts.length === 0 ? (
        <EmptyState
          title={
            activeTab === 'projects' && debouncedSkill
              ? `No projects matching "${debouncedSkill}"`
              : 'No posts yet'
          }
          description={
            activeTab === 'following'
              ? 'Posts from developers you follow will appear here. Try browsing Latest or Explore!'
              : activeTab === 'projects' && debouncedSkill
                ? 'Try clearing the skill filter or searching for another technology.'
                : 'Be the first to share a post or project showcase.'
          }
          action={
            activeTab === 'projects' && debouncedSkill ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setSkillInput('');
                  setDebouncedSkill('');
                }}
              >
                Clear filter
              </Button>
            ) : (
              <Link
                href="/create"
                className="inline-flex h-9 items-center justify-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
              >
                Create a post
              </Link>
            )
          }
        />
      ) : (
        <div className="space-y-4">
          {posts.map((post) => (
            <PostCard key={post.id} post={post} />
          ))}

          {feedQuery.hasNextPage ? (
            <div className="flex justify-center pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => void feedQuery.fetchNextPage()}
                isLoading={feedQuery.isFetchingNextPage}
              >
                Load more
              </Button>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
