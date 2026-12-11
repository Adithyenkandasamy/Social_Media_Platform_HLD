'use client';

import { Compass, Search } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { EmptyState } from '@/components/shared/empty-state';
import { ErrorState } from '@/components/shared/error-state';
import { Button } from '@/components/ui/button';
import {
  useExploreDevelopers,
  useExplorePosts,
  useExploreProjects,
} from '@/features/search/api';
import {
  CursorLoadMore,
  DeveloperCard,
  DiscoveryListSkeleton,
  PostSummaryCard,
} from '@/features/search/components/discovery-cards';
import { getErrorMessage } from '@/lib/api/errors';
import { cn } from '@/lib/utils/cn';

type ExploreTab = 'developers' | 'posts' | 'projects';

const EXPLORE_TABS: Array<{ id: ExploreTab; label: string }> = [
  { id: 'developers', label: 'Developers' },
  { id: 'posts', label: 'Posts' },
  { id: 'projects', label: 'Projects' },
];

export default function ExplorePage() {
  const [activeTab, setActiveTab] = useState<ExploreTab>('developers');

  const developersQuery = useExploreDevelopers(activeTab === 'developers');
  const postsQuery = useExplorePosts(activeTab === 'posts');
  const projectsQuery = useExploreProjects(activeTab === 'projects');

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-foreground">
            <Compass className="h-6 w-6 text-primary" aria-hidden="true" />
            Explore
          </h1>
          <p className="text-sm text-muted-foreground">
            Discover active developers, technical posts, and featured project showcases.
          </p>
        </div>
        <Link href="/search">
          <Button variant="outline" size="sm">
            <Search className="h-4 w-4" aria-hidden="true" />
            Search
          </Button>
        </Link>
      </div>

      <div
        role="tablist"
        aria-label="Explore categories"
        className="flex flex-wrap gap-1.5 border-b border-border pb-2"
      >
        {EXPLORE_TABS.map((tab) => {
          const isSelected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isSelected}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                'rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                isSelected
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {activeTab === 'developers' ? (
        <ExploreDevelopersList query={developersQuery} />
      ) : activeTab === 'posts' ? (
        <ExplorePostsList query={postsQuery} emptyTitle="No posts to explore yet" />
      ) : (
        <ExplorePostsList
          query={projectsQuery}
          emptyTitle="No project showcases to explore yet"
        />
      )}
    </div>
  );
}

function ExploreDevelopersList({
  query,
}: {
  query: ReturnType<typeof useExploreDevelopers>;
}) {
  if (query.isLoading) {
    return <DiscoveryListSkeleton />;
  }
  if (query.isError) {
    return (
      <ErrorState
        message={getErrorMessage(query.error)}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  if (items.length === 0) {
    return (
      <EmptyState
        icon={Compass}
        title="No developers to explore yet"
        description="Check back soon as more developers join the platform."
      />
    );
  }
  return (
    <div className="space-y-3">
      {items.map((developer) => (
        <DeveloperCard key={developer.id} developer={developer} />
      ))}
      <CursorLoadMore
        hasNextPage={Boolean(query.hasNextPage)}
        isFetchingNextPage={query.isFetchingNextPage}
        onLoadMore={() => void query.fetchNextPage()}
      />
    </div>
  );
}

function ExplorePostsList({
  query,
  emptyTitle,
}: {
  query: ReturnType<typeof useExplorePosts> | ReturnType<typeof useExploreProjects>;
  emptyTitle: string;
}) {
  if (query.isLoading) {
    return <DiscoveryListSkeleton />;
  }
  if (query.isError) {
    return (
      <ErrorState
        message={getErrorMessage(query.error)}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  if (items.length === 0) {
    return (
      <EmptyState
        icon={Compass}
        title={emptyTitle}
        description="Published posts and projects will appear here."
      />
    );
  }
  return (
    <div className="space-y-3">
      {items.map((post) => (
        <PostSummaryCard key={post.id} post={post} />
      ))}
      <CursorLoadMore
        hasNextPage={Boolean(query.hasNextPage)}
        isFetchingNextPage={query.isFetchingNextPage}
        onLoadMore={() => void query.fetchNextPage()}
      />
    </div>
  );
}
