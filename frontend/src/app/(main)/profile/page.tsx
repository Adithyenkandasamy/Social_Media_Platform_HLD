'use client';

import { ExternalLink, LogIn } from 'lucide-react';
import Link from 'next/link';

import { EmptyState } from '@/components/shared/empty-state';
import { ErrorState } from '@/components/shared/error-state';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { useMyProfileQuery } from '@/features/profiles/api';
import { BasicInfoForm } from '@/features/profiles/components/basic-info-form';
import { EducationSection } from '@/features/profiles/components/education-section';
import { ExperienceSection } from '@/features/profiles/components/experience-section';
import { ProfileCompletionCard } from '@/features/profiles/components/profile-completion-card';
import { SkillsEditor } from '@/features/profiles/components/skills-editor';
import { getErrorMessage } from '@/lib/api/errors';
import { useAuthStore } from '@/stores/auth-store';

export default function MyProfilePage() {
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const { data: profile, isLoading, isError, error, refetch } = useMyProfileQuery(
    isAuthenticated,
  );

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-3xl">
        <EmptyState
          icon={LogIn}
          title="Sign in to edit your profile"
          description="Manage your developer bio, technical skills, work experience, and education."
          action={
            <Link href="/login">
              <Button>Sign in</Button>
            </Link>
          }
        />
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
        <Skeleton className="h-56 w-full rounded-xl" />
      </div>
    );
  }

  if (isError || !profile) {
    return (
      <div className="mx-auto max-w-3xl">
        <ErrorState
          title="Could not load your profile"
          message={getErrorMessage(error, 'Failed to fetch your profile data.')}
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 pb-12">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Developer Profile
          </h1>
          <p className="text-sm text-muted-foreground">
            Keep your stack, experience, and links up to date.
          </p>
        </div>

        <Link href={`/u/${encodeURIComponent(profile.username)}`}>
          <Button variant="outline" size="sm">
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            View public profile
          </Button>
        </Link>
      </div>

      <ProfileCompletionCard completion={profile.completion} />
      <BasicInfoForm profile={profile} />
      <SkillsEditor initialSkills={profile.skills} />
      <ExperienceSection experiences={profile.experiences} />
      <EducationSection educations={profile.educations} />
    </div>
  );
}
