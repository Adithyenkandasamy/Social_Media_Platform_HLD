'use client';

import {
  Briefcase,
  Globe,
  GraduationCap,
  Link2,
  Linkedin,
  Github,
  MapPin,
  ShieldAlert,
  ShieldOff,
  UserCheck,
  UserPlus,
  UserX,
  Clock,
} from 'lucide-react';
import Link from 'next/link';
import { useParams } from 'next/navigation';

import { EmptyState } from '@/components/shared/empty-state';
import { ErrorState } from '@/components/shared/error-state';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import {
  useBlockUserMutation,
  useFollowStatusQuery,
  useFollowUserMutation,
  usePublicProfileQuery,
  useToggleUserPostLikeMutation,
  useUnblockUserMutation,
  useUnfollowUserMutation,
  useUserPostsInfiniteQuery,
} from '@/features/profiles/api';
import { UserPostPreviewCard } from '@/features/profiles/components/user-post-preview-card';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import { useAuthStore } from '@/stores/auth-store';
import type { EmploymentType, SkillProficiency } from '@/types/api';

const PROFICIENCY_BADGE_VARIANT: Record<
  SkillProficiency,
  'default' | 'secondary' | 'outline' | 'success'
> = {
  BEGINNER: 'outline',
  INTERMEDIATE: 'secondary',
  ADVANCED: 'default',
  EXPERT: 'success',
};

const EMPLOYMENT_LABELS: Record<EmploymentType, string> = {
  FULL_TIME: 'Full-time',
  PART_TIME: 'Part-time',
  CONTRACT: 'Contract',
  FREELANCE: 'Freelance',
  INTERNSHIP: 'Internship',
  OPEN_SOURCE: 'Open source',
};

function formatDateRange(start: string, end: string | null, isCurrent = false): string {
  const fmt = (iso: string) => {
    const parsed = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(parsed.getTime())) return iso;
    return parsed.toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
  };
  return `${fmt(start)} – ${isCurrent ? 'Present' : end ? fmt(end) : 'Present'}`;
}

export default function PublicProfilePage() {
  const params = useParams<{ username: string }>();
  const username = decodeURIComponent(params.username ?? '');

  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const currentUser = useAuthStore((state) => state.currentUser);
  const isOwnProfile =
    Boolean(currentUser?.username) &&
    currentUser?.username.toLowerCase() === username.toLowerCase();

  const profileQuery = usePublicProfileQuery(username);
  const followStatusQuery = useFollowStatusQuery(
    username,
    isAuthenticated && !isOwnProfile,
  );

  const followStatus = followStatusQuery.data;
  const isBlockedRelationship = Boolean(
    followStatus?.has_blocked || followStatus?.is_blocked,
  );

  const postsQuery = useUserPostsInfiniteQuery(username, !isBlockedRelationship);

  const followMutation = useFollowUserMutation(username);
  const unfollowMutation = useUnfollowUserMutation(username);
  const blockMutation = useBlockUserMutation(username);
  const unblockMutation = useUnblockUserMutation(username);
  const toggleLikeMutation = useToggleUserPostLikeMutation(username);

  const handleFollowAction = async () => {
    if (!isAuthenticated) {
      toast({ title: 'Sign in required', description: 'Sign in to follow developers.' });
      return;
    }

    try {
      if (followStatus?.is_following || followStatus?.is_following_request_pending) {
        await unfollowMutation.mutateAsync();
        toast({
          title: followStatus.is_following_request_pending
            ? 'Follow request cancelled'
            : `Unfollowed @${username}`,
        });
      } else {
        const res = await followMutation.mutateAsync();
        toast({
          title:
            res.status === 'PENDING'
              ? `Follow request sent to @${username}`
              : `Following @${username}`,
          variant: 'success',
        });
      }
    } catch (error) {
      toast({
        title: 'Action failed',
        description: getErrorMessage(error, 'Could not update follow status.'),
        variant: 'destructive',
      });
    }
  };

  const handleBlockAction = async () => {
    if (!isAuthenticated) return;
    try {
      if (followStatus?.has_blocked) {
        await unblockMutation.mutateAsync();
        toast({ title: `Unblocked @${username}` });
      } else {
        await blockMutation.mutateAsync();
        toast({ title: `Blocked @${username}` });
      }
    } catch (error) {
      toast({
        title: 'Action failed',
        description: getErrorMessage(error, 'Could not update block status.'),
        variant: 'destructive',
      });
    }
  };

  if (profileQuery.isLoading) {
    return (
      <div className="mx-auto max-w-4xl space-y-6">
        <Skeleton className="h-52 w-full rounded-xl" />
        <Skeleton className="h-40 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  if (profileQuery.isError || !profileQuery.data) {
    return (
      <div className="mx-auto max-w-4xl">
        <ErrorState
          title={`Could not load @${username}`}
          message={getErrorMessage(profileQuery.error, 'Developer profile not found.')}
          onRetry={() => void profileQuery.refetch()}
        />
      </div>
    );
  }

  const profile = profileQuery.data;
  const posts = postsQuery.data?.pages.flatMap((page) => page.items) ?? [];

  const socialLinks = [
    { label: 'GitHub', url: profile.github_url, icon: Github },
    { label: 'LinkedIn', url: profile.linkedin_url, icon: Linkedin },
    { label: 'Portfolio', url: profile.portfolio_url, icon: Link2 },
    { label: 'Website', url: profile.website_url, icon: Globe },
  ].filter((item): item is { label: string; url: string; icon: typeof Github } =>
    Boolean(item.url),
  );

  const isFollowPending = followMutation.isPending || unfollowMutation.isPending;
  const isBlockPending = blockMutation.isPending || unblockMutation.isPending;

  return (
    <div className="mx-auto max-w-4xl space-y-6 pb-12">
      {/* Header Card */}
      <Card>
        <CardContent className="p-6">
          <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-start">
            <div className="flex items-start gap-4">
              <Avatar className="h-20 w-20">
                <AvatarImage src={profile.avatar_url} alt={profile.username} />
                <AvatarFallback className="text-lg">
                  {(profile.full_name || profile.username).slice(0, 2).toUpperCase()}
                </AvatarFallback>
              </Avatar>

              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-2xl font-bold tracking-tight text-foreground">
                    {profile.full_name || profile.username}
                  </h1>
                  <span className="font-mono text-sm text-muted-foreground">
                    @{profile.username}
                  </span>
                  {followStatus?.is_followed_by ? (
                    <Badge variant="outline" className="text-[11px]">
                      Follows you
                    </Badge>
                  ) : null}
                </div>

                {profile.headline ? (
                  <p className="text-sm font-medium text-foreground/90">
                    {profile.headline}
                  </p>
                ) : null}

                {profile.location ? (
                  <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{profile.location}</span>
                  </p>
                ) : null}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {isOwnProfile ? (
                <Link href="/profile">
                  <Button variant="secondary" size="sm">
                    Edit profile
                  </Button>
                </Link>
              ) : isAuthenticated ? (
                <>
                  {!isBlockedRelationship ? (
                    <Button
                      type="button"
                      size="sm"
                      variant={
                        followStatus?.is_following ||
                        followStatus?.is_following_request_pending
                          ? 'secondary'
                          : 'default'
                      }
                      isLoading={isFollowPending}
                      onClick={handleFollowAction}
                    >
                      {followStatus?.is_following ? (
                        <>
                          <UserCheck className="h-4 w-4" aria-hidden="true" />
                          Following
                        </>
                      ) : followStatus?.is_following_request_pending ? (
                        <>
                          <Clock className="h-4 w-4" aria-hidden="true" />
                          Requested
                        </>
                      ) : (
                        <>
                          <UserPlus className="h-4 w-4" aria-hidden="true" />
                          Follow
                        </>
                      )}
                    </Button>
                  ) : null}

                  <Button
                    type="button"
                    size="sm"
                    variant={followStatus?.has_blocked ? 'outline' : 'ghost'}
                    isLoading={isBlockPending}
                    onClick={handleBlockAction}
                    className={
                      followStatus?.has_blocked
                        ? ''
                        : 'text-muted-foreground hover:text-red-500'
                    }
                  >
                    {followStatus?.has_blocked ? (
                      <>
                        <ShieldOff className="h-4 w-4" aria-hidden="true" />
                        Unblock
                      </>
                    ) : (
                      <>
                        <UserX className="h-4 w-4" aria-hidden="true" />
                        Block
                      </>
                    )}
                  </Button>
                </>
              ) : (
                <Link href="/login">
                  <Button size="sm">Sign in to follow</Button>
                </Link>
              )}
            </div>
          </div>

          {profile.bio ? (
            <p className="mt-4 whitespace-pre-line text-sm leading-relaxed text-foreground/90">
              {profile.bio}
            </p>
          ) : null}

          {socialLinks.length > 0 ? (
            <div className="mt-4 flex flex-wrap gap-3 border-t border-border pt-4">
              {socialLinks.map((item) => {
                const Icon = item.icon;
                return (
                  <a
                    key={item.label}
                    href={item.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 py-1 text-xs font-medium text-muted-foreground transition-colors hover:border-ring/50 hover:text-foreground"
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{item.label}</span>
                  </a>
                );
              })}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {isBlockedRelationship ? (
        <EmptyState
          icon={ShieldAlert}
          title={
            followStatus?.has_blocked
              ? `You blocked @${username}`
              : `@${username}'s posts are unavailable`
          }
          description={
            followStatus?.has_blocked
              ? 'Unblock this developer to view their posts and follow them again.'
              : 'You cannot view posts from this developer.'
          }
        />
      ) : (
        <>
          {/* Skills */}
          {profile.skills.length > 0 ? (
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base">Skills</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {profile.skills.map((skill) => (
                  <Badge
                    key={skill.id}
                    variant={PROFICIENCY_BADGE_VARIANT[skill.proficiency]}
                    className="gap-1.5 font-mono text-xs"
                  >
                    <span>{skill.name}</span>
                    <span className="text-[10px] opacity-75">
                      · {skill.proficiency.toLowerCase()}
                    </span>
                  </Badge>
                ))}
              </CardContent>
            </Card>
          ) : null}

          {/* Experience & Education */}
          {(profile.experiences.length > 0 || profile.educations.length > 0) ? (
            <div className="grid gap-6 md:grid-cols-2">
              {profile.experiences.length > 0 ? (
                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle className="flex items-center gap-2 text-base">
                      <Briefcase className="h-4 w-4 text-primary" aria-hidden="true" />
                      Experience
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {profile.experiences.map((exp) => (
                      <div key={exp.id} className="space-y-1 border-l-2 border-border pl-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-semibold text-foreground">
                            {exp.role}
                          </h3>
                          <Badge variant="outline" className="text-[10px]">
                            {EMPLOYMENT_LABELS[exp.employment_type]}
                          </Badge>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {exp.company} ·{' '}
                          <span className="font-mono">
                            {formatDateRange(exp.start_date, exp.end_date, exp.is_current)}
                          </span>
                        </p>
                        {exp.description ? (
                          <p className="pt-1 text-xs leading-relaxed text-foreground/85">
                            {exp.description}
                          </p>
                        ) : null}
                      </div>
                    ))}
                  </CardContent>
                </Card>
              ) : null}

              {profile.educations.length > 0 ? (
                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle className="flex items-center gap-2 text-base">
                      <GraduationCap
                        className="h-4 w-4 text-primary"
                        aria-hidden="true"
                      />
                      Education
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {profile.educations.map((edu) => (
                      <div key={edu.id} className="space-y-1 border-l-2 border-border pl-3">
                        <h3 className="text-sm font-semibold text-foreground">
                          {edu.institution}
                        </h3>
                        <p className="text-xs text-foreground/90">
                          {edu.degree}
                          {edu.field_of_study ? ` · ${edu.field_of_study}` : ''}
                        </p>
                        <p className="font-mono text-xs text-muted-foreground">
                          {formatDateRange(edu.start_date, edu.end_date)}
                        </p>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              ) : null}
            </div>
          ) : null}

          {/* User Posts */}
          <section aria-label={`Posts by @${profile.username}`} className="space-y-4">
            <h2 className="text-lg font-semibold tracking-tight text-foreground">
              Posts
            </h2>

            {postsQuery.isLoading ? (
              <div className="space-y-4">
                <Skeleton className="h-44 w-full rounded-xl" />
                <Skeleton className="h-44 w-full rounded-xl" />
              </div>
            ) : postsQuery.isError ? (
              <ErrorState
                title="Could not load posts"
                message={getErrorMessage(postsQuery.error, 'Failed to load user posts.')}
                onRetry={() => void postsQuery.refetch()}
              />
            ) : posts.length === 0 ? (
              <EmptyState
                title="No posts yet"
                description={`@${profile.username} has not published any posts yet.`}
              />
            ) : (
              <div className="space-y-4">
                {posts.map((post) => (
                  <UserPostPreviewCard
                    key={post.id}
                    post={post}
                    canInteract={isAuthenticated}
                    isLiking={toggleLikeMutation.isPending}
                    onToggleLike={(postId, currentlyLiked) => {
                      toggleLikeMutation.mutate(
                        { postId, currentlyLiked },
                        {
                          onError: (err) => {
                            toast({
                              title: 'Could not update like',
                              description: getErrorMessage(err),
                              variant: 'destructive',
                            });
                          },
                        },
                      );
                    }}
                  />
                ))}

                {postsQuery.hasNextPage ? (
                  <div className="flex justify-center pt-2">
                    <Button
                      type="button"
                      variant="outline"
                      isLoading={postsQuery.isFetchingNextPage}
                      onClick={() => void postsQuery.fetchNextPage()}
                    >
                      Load more posts
                    </Button>
                  </div>
                ) : null}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
