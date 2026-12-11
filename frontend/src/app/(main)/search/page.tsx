'use client';

import {
  Clock,
  Code2,
  Compass,
  FolderGit2,
  History,
  Search as SearchIcon,
  Trash2,
  User,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useEffect, useState } from 'react';

import { EmptyState } from '@/components/shared/empty-state';
import { ErrorState } from '@/components/shared/error-state';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import {
  useClearSearchHistory,
  useRecordSearchHistory,
  useSearchDevelopers,
  useSearchHistory,
  useSearchPosts,
  useSearchProjects,
  useSearchSuggestions,
  useSearchTechnologies,
} from '@/features/search/api';
import {
  CursorLoadMore,
  DeveloperCard,
  DiscoveryListSkeleton,
  formatRelativeDate,
  getInitials,
  PostSummaryCard,
  TechnologyCard,
} from '@/features/search/components/discovery-cards';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import { cn } from '@/lib/utils/cn';
import { useAuthStore } from '@/stores/auth-store';
import type { PostType, SearchType } from '@/types/api';

type SearchTab = 'developers' | 'posts' | 'projects' | 'technologies';

const TAB_TO_SEARCH_TYPE: Record<SearchTab, SearchType> = {
  developers: 'DEVELOPERS',
  posts: 'POSTS',
  projects: 'PROJECTS',
  technologies: 'TECHNOLOGIES',
};

const SEARCH_TABS: Array<{ id: SearchTab; label: string }> = [
  { id: 'developers', label: 'Developers' },
  { id: 'posts', label: 'Posts' },
  { id: 'projects', label: 'Projects' },
  { id: 'technologies', label: 'Technologies' },
];

export default function SearchPage() {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);

  const [inputValue, setInputValue] = useState('');
  const [debouncedInput, setDebouncedInput] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState('');
  const [activeTab, setActiveTab] = useState<SearchTab>('developers');
  const [showSuggestions, setShowSuggestions] = useState(false);

  const [postSort, setPostSort] = useState<'relevance' | 'latest'>('relevance');
  const [postTypeFilter, setPostTypeFilter] = useState<PostType | undefined>(undefined);
  const [projectTechFilter, setProjectTechFilter] = useState('');

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedInput(inputValue.trim());
    }, 250);
    return () => clearTimeout(timer);
  }, [inputValue]);

  const suggestionsQuery = useSearchSuggestions(
    debouncedInput,
    showSuggestions && debouncedInput.length >= 1,
  );

  const developersQuery = useSearchDevelopers(
    submittedQuery,
    activeTab === 'developers' && submittedQuery.length >= 1,
  );
  const postsQuery = useSearchPosts(
    {
      query: submittedQuery,
      postType: postTypeFilter,
      sort: postSort,
    },
    activeTab === 'posts' && submittedQuery.length >= 1,
  );
  const projectsQuery = useSearchProjects(
    {
      query: submittedQuery,
      technology: projectTechFilter || undefined,
    },
    activeTab === 'projects' &&
      (submittedQuery.length >= 1 || projectTechFilter.trim().length >= 1),
  );
  const technologiesQuery = useSearchTechnologies(
    submittedQuery,
    activeTab === 'technologies' && submittedQuery.length >= 1,
  );

  const historyQuery = useSearchHistory(isAuthenticated);
  const recordHistoryMutation = useRecordSearchHistory();
  const clearHistoryMutation = useClearSearchHistory();

  const executeSearch = (rawQuery: string, targetTab: SearchTab = activeTab) => {
    const trimmed = rawQuery.trim();
    setShowSuggestions(false);
    setActiveTab(targetTab);
    setSubmittedQuery(trimmed);

    if (trimmed && isAuthenticated) {
      recordHistoryMutation.mutate({
        query: trimmed,
        search_type: TAB_TO_SEARCH_TYPE[targetTab],
      });
    }
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    executeSearch(inputValue, activeTab);
  };

  const handleClearInput = () => {
    setInputValue('');
    setDebouncedInput('');
    setSubmittedQuery('');
    setProjectTechFilter('');
    setShowSuggestions(false);
  };

  const handleSelectHistoryItem = (query: string, searchType: SearchType) => {
    const nextTab: SearchTab =
      searchType === 'POSTS'
        ? 'posts'
        : searchType === 'PROJECTS'
          ? 'projects'
          : searchType === 'TECHNOLOGIES'
            ? 'technologies'
            : 'developers';
    setInputValue(query);
    setDebouncedInput(query);
    executeSearch(query, nextTab);
  };

  const handleClearHistory = async () => {
    try {
      await clearHistoryMutation.mutateAsync();
      toast({ title: 'Search history cleared', variant: 'success' });
    } catch (error) {
      toast({
        title: 'Failed to clear history',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    }
  };

  const handleSelectTechnology = (techName: string) => {
    setProjectTechFilter(techName);
    setActiveTab('projects');
  };

  const suggestions = suggestionsQuery.data;
  const hasSuggestions =
    Boolean(suggestions) &&
    ((suggestions?.developers.length ?? 0) > 0 ||
      (suggestions?.technologies.length ?? 0) > 0 ||
      (suggestions?.projects.length ?? 0) > 0);

  const historyItems = historyQuery.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Search</h1>
          <p className="text-sm text-muted-foreground">
            Find developers, technical posts, project showcases, and technologies.
          </p>
        </div>
        <Link href="/explore">
          <Button variant="outline" size="sm">
            <Compass className="h-4 w-4" aria-hidden="true" />
            Explore trending
          </Button>
        </Link>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="space-y-4">
          {/* Search Bar + Debounced Suggestions */}
          <div className="relative">
            <form onSubmit={handleSubmit} className="flex gap-2">
              <div className="relative flex-1">
                <SearchIcon
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                  aria-hidden="true"
                />
                <Input
                  value={inputValue}
                  onChange={(event) => {
                    setInputValue(event.target.value);
                    setShowSuggestions(true);
                  }}
                  onFocus={() => {
                    if (debouncedInput.length >= 1) {
                      setShowSuggestions(true);
                    }
                  }}
                  placeholder="Search developers, posts, projects, or stack..."
                  className="pl-9 pr-9"
                  aria-label="Search query"
                />
                {inputValue ? (
                  <button
                    type="button"
                    onClick={handleClearInput}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-muted-foreground hover:text-foreground"
                    aria-label="Clear search"
                  >
                    <X className="h-4 w-4" />
                  </button>
                ) : null}
              </div>
              <Button type="submit">Search</Button>
            </form>

            {showSuggestions && debouncedInput.length >= 1 && (hasSuggestions || suggestionsQuery.isFetching) ? (
              <div className="absolute z-30 mt-1.5 w-full rounded-xl border border-border bg-card p-2 shadow-lg">
                {suggestionsQuery.isFetching && !suggestions ? (
                  <p className="px-3 py-2 text-xs text-muted-foreground">
                    Searching suggestions...
                  </p>
                ) : null}

                {suggestions?.developers.length ? (
                  <div className="mb-1">
                    <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                      Developers
                    </div>
                    {suggestions.developers.map((dev) => (
                      <Link
                        key={dev.id}
                        href={`/u/${dev.username}`}
                        onClick={() => setShowSuggestions(false)}
                        className="flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-sm hover:bg-accent"
                      >
                        <Avatar className="h-6 w-6">
                          <AvatarImage src={dev.avatar_url} alt={dev.username} />
                          <AvatarFallback>
                            {getInitials(dev.full_name, dev.username)}
                          </AvatarFallback>
                        </Avatar>
                        <span className="truncate font-medium">
                          {dev.full_name || dev.username}
                        </span>
                        <span className="font-mono text-xs text-muted-foreground">
                          @{dev.username}
                        </span>
                      </Link>
                    ))}
                  </div>
                ) : null}

                {suggestions?.technologies.length ? (
                  <div className="mb-1">
                    <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                      Technologies
                    </div>
                    {suggestions.technologies.map((tech) => (
                      <button
                        key={tech.id}
                        type="button"
                        onClick={() => {
                          setShowSuggestions(false);
                          setInputValue(tech.name);
                          setDebouncedInput(tech.name);
                          setProjectTechFilter(tech.name);
                          setActiveTab('projects');
                        }}
                        className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-sm hover:bg-accent"
                      >
                        <span className="inline-flex items-center gap-2 font-mono">
                          <Code2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                          {tech.name}
                        </span>
                        <span className="text-xs text-muted-foreground">
                          {tech.project_count} projects
                        </span>
                      </button>
                    ))}
                  </div>
                ) : null}

                {suggestions?.projects.length ? (
                  <div>
                    <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                      Projects
                    </div>
                    {suggestions.projects.map((proj) => (
                      <Link
                        key={proj.id}
                        href={`/posts/${proj.id}`}
                        onClick={() => setShowSuggestions(false)}
                        className="flex items-center justify-between rounded-lg px-2.5 py-1.5 text-sm hover:bg-accent"
                      >
                        <span className="inline-flex items-center gap-2 truncate">
                          <FolderGit2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                          <span className="truncate">{proj.title}</span>
                        </span>
                        <span className="font-mono text-xs text-muted-foreground">
                          @{proj.author_username}
                        </span>
                      </Link>
                    ))}
                  </div>
                ) : null}

                <div className="mt-1 border-t border-border pt-1">
                  <button
                    type="button"
                    onClick={() => executeSearch(inputValue, activeTab)}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium text-primary hover:bg-accent"
                  >
                    <SearchIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    Search all {activeTab} for &ldquo;{debouncedInput}&rdquo;
                  </button>
                </div>
              </div>
            ) : null}
          </div>

          {/* Search Tabs */}
          <div
            role="tablist"
            aria-label="Search categories"
            className="flex flex-wrap gap-1.5 border-b border-border pb-2"
          >
            {SEARCH_TABS.map((tab) => {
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

          {/* Tab-specific secondary filters */}
          {activeTab === 'posts' ? (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-muted-foreground">Sort:</span>
              {(['relevance', 'latest'] as const).map((sortOption) => (
                <Button
                  key={sortOption}
                  type="button"
                  size="sm"
                  variant={postSort === sortOption ? 'secondary' : 'ghost'}
                  onClick={() => setPostSort(sortOption)}
                >
                  {sortOption === 'relevance' ? 'Relevance' : 'Latest'}
                </Button>
              ))}
              <span className="ml-2 text-xs font-medium text-muted-foreground">Type:</span>
              {([undefined, 'TEXT', 'MEDIA', 'PROJECT'] as const).map((typeOption) => (
                <Button
                  key={typeOption ?? 'ALL'}
                  type="button"
                  size="sm"
                  variant={postTypeFilter === typeOption ? 'secondary' : 'ghost'}
                  onClick={() => setPostTypeFilter(typeOption)}
                >
                  {typeOption ?? 'All'}
                </Button>
              ))}
            </div>
          ) : null}

          {activeTab === 'projects' && projectTechFilter ? (
            <div className="flex items-center gap-2 text-sm">
              <span className="text-muted-foreground">Filtered by technology:</span>
              <Badge variant="default" className="gap-1.5 font-mono">
                {projectTechFilter}
                <button
                  type="button"
                  onClick={() => setProjectTechFilter('')}
                  aria-label="Remove technology filter"
                  className="hover:text-foreground"
                >
                  <X className="h-3 w-3" />
                </button>
              </Badge>
            </div>
          ) : null}

          {/* Results Area */}
          {!submittedQuery && !(activeTab === 'projects' && projectTechFilter) ? (
            <EmptyState
              icon={SearchIcon}
              title="Start searching"
              description="Enter a keyword above to search developers, posts, projects, or technologies."
            />
          ) : activeTab === 'developers' ? (
            <SearchDevelopersResults query={developersQuery} />
          ) : activeTab === 'posts' ? (
            <SearchPostsResults query={postsQuery} />
          ) : activeTab === 'projects' ? (
            <SearchPostsResults query={projectsQuery} emptyTitle="No matching projects" />
          ) : (
            <SearchTechnologiesResults
              query={technologiesQuery}
              onSelectTechnology={handleSelectTechnology}
            />
          )}
        </div>

        {/* Private Search History Sidebar */}
        <aside className="space-y-4">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                <History className="h-4 w-4 text-primary" aria-hidden="true" />
                Search History
              </CardTitle>
              {isAuthenticated && historyItems.length > 0 ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={handleClearHistory}
                  isLoading={clearHistoryMutation.isPending}
                  className="h-7 px-2 text-xs text-muted-foreground hover:text-red-500"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Clear
                </Button>
              ) : null}
            </CardHeader>
            <CardContent className="space-y-2">
              {!isAuthenticated ? (
                <div className="space-y-2 text-xs text-muted-foreground">
                  <p>Sign in to save and manage your private search history.</p>
                  <Link href="/login" className="inline-block">
                    <Button variant="outline" size="sm">
                      <User className="h-3.5 w-3.5" aria-hidden="true" />
                      Sign in
                    </Button>
                  </Link>
                </div>
              ) : historyQuery.isLoading ? (
                <p className="text-xs text-muted-foreground">Loading history...</p>
              ) : historyQuery.isError ? (
                <p className="text-xs text-red-500">
                  {getErrorMessage(historyQuery.error)}
                </p>
              ) : historyItems.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No recent searches yet. Your searches are private to your account.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {historyItems.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleSelectHistoryItem(item.query, item.search_type)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition-colors hover:bg-accent"
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <Clock
                          className="h-3.5 w-3.5 shrink-0 text-muted-foreground"
                          aria-hidden="true"
                        />
                        <span className="truncate text-foreground">{item.query}</span>
                      </span>
                      <span className="shrink-0 text-[10px] text-muted-foreground">
                        {formatRelativeDate(item.created_at)}
                      </span>
                    </button>
                  ))}
                  {historyQuery.hasNextPage ? (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => void historyQuery.fetchNextPage()}
                      isLoading={historyQuery.isFetchingNextPage}
                      className="w-full text-xs"
                    >
                      Load more history
                    </Button>
                  ) : null}
                </div>
              )}
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}

function SearchDevelopersResults({
  query,
}: {
  query: ReturnType<typeof useSearchDevelopers>;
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
        title="No matching developers"
        description="Try searching by username, full name, or technical skill."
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

function SearchPostsResults({
  query,
  emptyTitle = 'No matching posts',
}: {
  query: ReturnType<typeof useSearchPosts> | ReturnType<typeof useSearchProjects>;
  emptyTitle?: string;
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
        title={emptyTitle}
        description="Try broadening your keywords or adjusting filters."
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

function SearchTechnologiesResults({
  query,
  onSelectTechnology,
}: {
  query: ReturnType<typeof useSearchTechnologies>;
  onSelectTechnology: (techName: string) => void;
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
        title="No matching technologies"
        description="Try searching for a language, framework, or tool like Python, React, or PostgreSQL."
      />
    );
  }
  return (
    <div className="space-y-3">
      {items.map((tech) => (
        <TechnologyCard
          key={tech.id}
          technology={tech}
          onSelect={onSelectTechnology}
        />
      ))}
      <CursorLoadMore
        hasNextPage={Boolean(query.hasNextPage)}
        isFetchingNextPage={query.isFetchingNextPage}
        onLoadMore={() => void query.fetchNextPage()}
      />
    </div>
  );
}
