'use client';

import {
  AtSign,
  Bell,
  Check,
  CheckCheck,
  Heart,
  LogIn,
  MessageCircle,
  Trash2,
  UserCheck,
  UserPlus,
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
  useClearNotifications,
  useDeleteNotification,
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotifications,
  useUnreadNotificationCount,
} from '@/features/notifications/api';
import {
  CursorLoadMore,
  DiscoveryListSkeleton,
  formatRelativeDate,
  getInitials,
} from '@/features/search/components/discovery-cards';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import { cn } from '@/lib/utils/cn';
import { useAuthStore } from '@/stores/auth-store';
import type { NotificationResponse, NotificationType } from '@/types/api';

const NOTIFICATION_TYPE_OPTIONS: Array<{
  value: NotificationType | 'ALL';
  label: string;
}> = [
  { value: 'ALL', label: 'All types' },
  { value: 'FOLLOW', label: 'Follows' },
  { value: 'FOLLOW_REQUEST', label: 'Requests' },
  { value: 'FOLLOW_ACCEPTED', label: 'Accepted' },
  { value: 'POST_LIKE', label: 'Likes' },
  { value: 'POST_COMMENT', label: 'Comments' },
  { value: 'COMMENT_REPLY', label: 'Replies' },
  { value: 'MENTION', label: 'Mentions' },
];

function getNotificationIcon(type: NotificationType) {
  switch (type) {
    case 'FOLLOW':
      return UserPlus;
    case 'FOLLOW_REQUEST':
      return UserPlus;
    case 'FOLLOW_ACCEPTED':
      return UserCheck;
    case 'POST_LIKE':
      return Heart;
    case 'POST_COMMENT':
    case 'COMMENT_REPLY':
      return MessageCircle;
    case 'MENTION':
      return AtSign;
  }
}

function getDefaultNotificationText(item: NotificationResponse): string {
  const actorLabel = item.actor ? `@${item.actor.username}` : 'Someone';
  if (item.message) return item.message;
  switch (item.notification_type) {
    case 'FOLLOW':
      return `${actorLabel} started following you.`;
    case 'FOLLOW_REQUEST':
      return `${actorLabel} requested to follow you.`;
    case 'FOLLOW_ACCEPTED':
      return `${actorLabel} accepted your follow request.`;
    case 'POST_LIKE':
      return `${actorLabel} liked your post.`;
    case 'POST_COMMENT':
      return `${actorLabel} commented on your post.`;
    case 'COMMENT_REPLY':
      return `${actorLabel} replied to your comment.`;
    case 'MENTION':
      return `${actorLabel} mentioned you.`;
  }
}

function getNotificationTargetHref(item: NotificationResponse): string | null {
  if (item.notification_type === 'FOLLOW_REQUEST') {
    return '/requests';
  }
  if (item.entity_type === 'POST' && item.entity_id) {
    return `/posts/${item.entity_id}`;
  }
  if (item.actor) {
    return `/u/${item.actor.username}`;
  }
  return null;
}

export default function NotificationsPage() {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const isBootstrapping = useAuthStore((state) => state.isBootstrapping);

  const [typeFilter, setTypeFilter] = useState<NotificationType | 'ALL'>('ALL');
  const [unreadOnly, setUnreadOnly] = useState(false);

  const filters = {
    notificationType: typeFilter === 'ALL' ? undefined : typeFilter,
    isRead: unreadOnly ? false : undefined,
  };

  const notificationsQuery = useNotifications(filters, isAuthenticated);
  const unreadCountQuery = useUnreadNotificationCount(isAuthenticated);

  const markReadMutation = useMarkNotificationRead();
  const markAllReadMutation = useMarkAllNotificationsRead();
  const deleteMutation = useDeleteNotification();
  const clearAllMutation = useClearNotifications();

  const unreadCount = unreadCountQuery.data?.unread_count ?? 0;
  const items = notificationsQuery.data?.pages.flatMap((page) => page.items) ?? [];

  const handleMarkRead = async (notificationId: string) => {
    try {
      await markReadMutation.mutateAsync(notificationId);
    } catch (error) {
      toast({
        title: 'Failed to mark notification read',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await markAllReadMutation.mutateAsync();
      toast({ title: 'All notifications marked as read', variant: 'success' });
    } catch (error) {
      toast({
        title: 'Failed to mark all as read',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    }
  };

  const handleDelete = async (notificationId: string) => {
    try {
      await deleteMutation.mutateAsync(notificationId);
      toast({ title: 'Notification deleted', variant: 'default' });
    } catch (error) {
      toast({
        title: 'Failed to delete notification',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    }
  };

  const handleClearAll = async () => {
    try {
      await clearAllMutation.mutateAsync();
      toast({ title: 'All notifications cleared', variant: 'success' });
    } catch (error) {
      toast({
        title: 'Failed to clear notifications',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    }
  };

  if (isBootstrapping) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <DiscoveryListSkeleton count={4} />
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-3xl">
        <EmptyState
          icon={Bell}
          title="Sign in to view notifications"
          description="Keep track of likes, comments, mentions, and follow activity."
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
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-foreground">
            <Bell className="h-6 w-6 text-primary" aria-hidden="true" />
            Notifications
          </h1>
          <Badge variant={unreadCount > 0 ? 'default' : 'secondary'}>
            {unreadCount} unread
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={unreadCount === 0}
            isLoading={markAllReadMutation.isPending}
            onClick={handleMarkAllRead}
          >
            <CheckCheck className="h-4 w-4" aria-hidden="true" />
            Mark all read
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={items.length === 0}
            isLoading={clearAllMutation.isPending}
            onClick={handleClearAll}
            className="text-muted-foreground hover:text-red-500"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Clear all
          </Button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-1.5">
          {NOTIFICATION_TYPE_OPTIONS.map((option) => (
            <Button
              key={option.value}
              type="button"
              size="sm"
              variant={typeFilter === option.value ? 'secondary' : 'ghost'}
              onClick={() => setTypeFilter(option.value)}
            >
              {option.label}
            </Button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            size="sm"
            variant={!unreadOnly ? 'secondary' : 'ghost'}
            onClick={() => setUnreadOnly(false)}
          >
            All
          </Button>
          <Button
            type="button"
            size="sm"
            variant={unreadOnly ? 'secondary' : 'ghost'}
            onClick={() => setUnreadOnly(true)}
          >
            Unread only
          </Button>
        </div>
      </div>

      {/* Notification List */}
      {notificationsQuery.isLoading ? (
        <DiscoveryListSkeleton count={5} />
      ) : notificationsQuery.isError ? (
        <ErrorState
          message={getErrorMessage(notificationsQuery.error)}
          onRetry={() => void notificationsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon={Bell}
          title={unreadOnly ? 'No unread notifications' : 'No notifications yet'}
          description={
            unreadOnly
              ? 'You are all caught up!'
              : 'When developers interact with you or your posts, notifications will appear here.'
          }
        />
      ) : (
        <div className="space-y-2.5">
          {items.map((item) => {
            const Icon = getNotificationIcon(item.notification_type);
            const targetHref = getNotificationTargetHref(item);
            const description = getDefaultNotificationText(item);

            return (
              <Card
                key={item.notification_id}
                className={cn(
                  'transition-colors',
                  !item.is_read ? 'border-primary/40 bg-primary/5' : '',
                )}
              >
                <CardContent className="flex items-start justify-between gap-3 p-4">
                  <div className="flex min-w-0 flex-1 items-start gap-3">
                    {item.actor ? (
                      <Link href={`/u/${item.actor.username}`}>
                        <Avatar className="h-10 w-10">
                          <AvatarImage
                            src={item.actor.avatar_url}
                            alt={item.actor.username}
                          />
                          <AvatarFallback>
                            {getInitials(item.actor.full_name, item.actor.username)}
                          </AvatarFallback>
                        </Avatar>
                      </Link>
                    ) : (
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-border bg-muted text-primary">
                        <Icon className="h-4 w-4" aria-hidden="true" />
                      </div>
                    )}

                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center gap-2">
                        <Icon
                          className="h-3.5 w-3.5 shrink-0 text-primary"
                          aria-hidden="true"
                        />
                        {targetHref ? (
                          <Link
                            href={targetHref}
                            className="text-sm font-medium text-foreground hover:underline"
                          >
                            {description}
                          </Link>
                        ) : (
                          <p className="text-sm font-medium text-foreground">
                            {description}
                          </p>
                        )}
                      </div>
                      <div className="flex items-center gap-2 text-xs text-muted-foreground">
                        <span>{formatRelativeDate(item.created_at)}</span>
                        {!item.is_read ? (
                          <Badge variant="default" className="px-1.5 py-0 text-[10px]">
                            Unread
                          </Badge>
                        ) : null}
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1">
                    {!item.is_read ? (
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        title="Mark as read"
                        aria-label="Mark notification as read"
                        onClick={() => void handleMarkRead(item.notification_id)}
                        disabled={markReadMutation.isPending}
                      >
                        <Check className="h-4 w-4" />
                      </Button>
                    ) : null}
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      title="Delete notification"
                      aria-label="Delete notification"
                      onClick={() => void handleDelete(item.notification_id)}
                      disabled={deleteMutation.isPending}
                      className="text-muted-foreground hover:text-red-500"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}

          <CursorLoadMore
            hasNextPage={Boolean(notificationsQuery.hasNextPage)}
            isFetchingNextPage={notificationsQuery.isFetchingNextPage}
            onLoadMore={() => void notificationsQuery.fetchNextPage()}
          />
        </div>
      )}
    </div>
  );
}
