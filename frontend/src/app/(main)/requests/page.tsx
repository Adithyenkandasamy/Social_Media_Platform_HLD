'use client';

import {
  Ban,
  Check,
  LogIn,
  ShieldOff,
  UserPlus,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { EmptyState } from '@/components/shared/empty-state';
import { ErrorState } from '@/components/shared/error-state';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import {
  CursorLoadMore,
  DiscoveryListSkeleton,
  formatRelativeDate,
  getInitials,
} from '@/features/search/components/discovery-cards';
import {
  useAcceptFollowRequest,
  useBlockedUsers,
  useFollowRequests,
  useRejectFollowRequest,
  useUnblockUser,
} from '@/features/social/api';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import { useAuthStore } from '@/stores/auth-store';

export default function RequestsPage() {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const isBootstrapping = useAuthStore((state) => state.isBootstrapping);

  const [pendingRequestId, setPendingRequestId] = useState<string | null>(null);
  const [unblockingUsername, setUnblockingUsername] = useState<string | null>(null);

  const followRequestsQuery = useFollowRequests(isAuthenticated);
  const blockedUsersQuery = useBlockedUsers(isAuthenticated);

  const acceptMutation = useAcceptFollowRequest();
  const rejectMutation = useRejectFollowRequest();
  const unblockMutation = useUnblockUser();

  const requests = followRequestsQuery.data?.pages.flatMap((page) => page.items) ?? [];
  const blockedUsers =
    blockedUsersQuery.data?.pages.flatMap((page) => page.items) ?? [];

  const handleAccept = async (requestId: string, username: string) => {
    setPendingRequestId(requestId);
    try {
      await acceptMutation.mutateAsync(requestId);
      toast({
        title: `Accepted @${username}`,
        variant: 'success',
      });
    } catch (error) {
      toast({
        title: 'Failed to accept follow request',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    } finally {
      setPendingRequestId(null);
    }
  };

  const handleReject = async (requestId: string, username: string) => {
    setPendingRequestId(requestId);
    try {
      await rejectMutation.mutateAsync(requestId);
      toast({
        title: `Rejected @${username}`,
        variant: 'default',
      });
    } catch (error) {
      toast({
        title: 'Failed to reject follow request',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    } finally {
      setPendingRequestId(null);
    }
  };

  const handleUnblock = async (username: string) => {
    setUnblockingUsername(username);
    try {
      await unblockMutation.mutateAsync(username);
      toast({
        title: `Unblocked @${username}`,
        variant: 'success',
      });
    } catch (error) {
      toast({
        title: 'Failed to unblock user',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    } finally {
      setUnblockingUsername(null);
    }
  };

  if (isBootstrapping) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <DiscoveryListSkeleton count={4} />
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-3xl">
        <EmptyState
          icon={UserPlus}
          title="Sign in to manage follow requests"
          description="Review incoming follow requests and manage blocked accounts."
          action={
            <Link href="/login">
              <Button>
                <LogIn className="h-4 w-4" aria-hidden="true" />
                Sign in
              </Button>
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      {/* Incoming Follow Requests */}
      <section className="space-y-4">
        <div className="flex items-center gap-3">
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-foreground">
            <UserPlus className="h-6 w-6 text-primary" aria-hidden="true" />
            Follow Requests
          </h1>
          <Badge variant={requests.length > 0 ? 'default' : 'secondary'}>
            {requests.length} pending
          </Badge>
        </div>

        {followRequestsQuery.isLoading ? (
          <DiscoveryListSkeleton count={3} />
        ) : followRequestsQuery.isError ? (
          <ErrorState
            message={getErrorMessage(followRequestsQuery.error)}
            onRetry={() => void followRequestsQuery.refetch()}
          />
        ) : requests.length === 0 ? (
          <EmptyState
            icon={UserPlus}
            title="No pending follow requests"
            description="Incoming follow requests for private accounts will appear here."
          />
        ) : (
          <div className="space-y-3">
            {requests.map((item) => {
              const isBusy = pendingRequestId === item.id;
              return (
                <Card key={item.id}>
                  <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <Link
                      href={`/u/${item.follower.username}`}
                      className="flex min-w-0 flex-1 items-center gap-3"
                    >
                      <Avatar className="h-11 w-11 shrink-0">
                        <AvatarImage
                          src={item.follower.avatar_url}
                          alt={item.follower.username}
                        />
                        <AvatarFallback>
                          {getInitials(
                            item.follower.full_name,
                            item.follower.username,
                          )}
                        </AvatarFallback>
                      </Avatar>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="truncate font-semibold text-foreground">
                            {item.follower.full_name || item.follower.username}
                          </span>
                          <span className="truncate font-mono text-xs text-muted-foreground">
                            @{item.follower.username}
                          </span>
                        </div>
                        {item.follower.headline ? (
                          <p className="mt-0.5 truncate text-sm text-muted-foreground">
                            {item.follower.headline}
                          </p>
                        ) : null}
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          Requested {formatRelativeDate(item.created_at)}
                        </p>
                      </div>
                    </Link>

                    <div className="flex shrink-0 items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        disabled={isBusy}
                        isLoading={isBusy && acceptMutation.isPending}
                        onClick={() =>
                          void handleAccept(item.id, item.follower.username)
                        }
                      >
                        <Check className="h-4 w-4" aria-hidden="true" />
                        Accept
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={isBusy}
                        isLoading={isBusy && rejectMutation.isPending}
                        onClick={() =>
                          void handleReject(item.id, item.follower.username)
                        }
                      >
                        <X className="h-4 w-4" aria-hidden="true" />
                        Reject
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })}

            <CursorLoadMore
              hasNextPage={Boolean(followRequestsQuery.hasNextPage)}
              isFetchingNextPage={followRequestsQuery.isFetchingNextPage}
              onLoadMore={() => void followRequestsQuery.fetchNextPage()}
            />
          </div>
        )}
      </section>

      {/* Blocked Users */}
      <section className="space-y-4">
        <div className="flex items-center gap-3">
          <h2 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-foreground">
            <Ban className="h-5 w-5 text-muted-foreground" aria-hidden="true" />
            Blocked Users
          </h2>
          <Badge variant="secondary">{blockedUsers.length}</Badge>
        </div>

        {blockedUsersQuery.isLoading ? (
          <DiscoveryListSkeleton count={2} />
        ) : blockedUsersQuery.isError ? (
          <ErrorState
            message={getErrorMessage(blockedUsersQuery.error)}
            onRetry={() => void blockedUsersQuery.refetch()}
          />
        ) : blockedUsers.length === 0 ? (
          <EmptyState
            icon={ShieldOff}
            title="No blocked users"
            description="Accounts you block will appear here so you can unblock them at any time."
          />
        ) : (
          <div className="space-y-3">
            {blockedUsers.map((user) => {
              const isBusy = unblockingUsername === user.username;
              return (
                <Card key={user.id}>
                  <CardContent className="flex items-center justify-between gap-4 p-4">
                    <div className="flex min-w-0 flex-1 items-center gap-3">
                      <Avatar className="h-10 w-10 shrink-0">
                        <AvatarImage src={user.avatar_url} alt={user.username} />
                        <AvatarFallback>
                          {getInitials(user.full_name, user.username)}
                        </AvatarFallback>
                      </Avatar>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="truncate font-semibold text-foreground">
                            {user.full_name || user.username}
                          </span>
                          <span className="truncate font-mono text-xs text-muted-foreground">
                            @{user.username}
                          </span>
                        </div>
                        {user.headline ? (
                          <p className="mt-0.5 truncate text-sm text-muted-foreground">
                            {user.headline}
                          </p>
                        ) : null}
                      </div>
                    </div>

                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isBusy}
                      isLoading={isBusy && unblockMutation.isPending}
                      onClick={() => void handleUnblock(user.username)}
                    >
                      Unblock
                    </Button>
                  </CardContent>
                </Card>
              );
            })}

            <CursorLoadMore
              hasNextPage={Boolean(blockedUsersQuery.hasNextPage)}
              isFetchingNextPage={blockedUsersQuery.isFetchingNextPage}
              onLoadMore={() => void blockedUsersQuery.fetchNextPage()}
            />
          </div>
        )}
      </section>
    </div>
  );
}
