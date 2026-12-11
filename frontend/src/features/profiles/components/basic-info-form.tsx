'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect } from 'react';
import { useForm } from 'react-hook-form';

import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { useUpdateMyProfileMutation } from '@/features/profiles/api';
import {
  emptyToNull,
  type ProfileUpdateFormValues,
  profileUpdateSchema,
} from '@/features/profiles/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import type { PrivateProfileResponse } from '@/types/api';

interface BasicInfoFormProps {
  profile: PrivateProfileResponse;
}

export function BasicInfoForm({ profile }: BasicInfoFormProps) {
  const updateMutation = useUpdateMyProfileMutation();

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<ProfileUpdateFormValues>({
    resolver: zodResolver(profileUpdateSchema),
    defaultValues: {
      full_name: profile.full_name ?? '',
      headline: profile.headline ?? '',
      bio: profile.bio ?? '',
      avatar_url: profile.avatar_url ?? '',
      location: profile.location ?? '',
      github_url: profile.github_url ?? '',
      linkedin_url: profile.linkedin_url ?? '',
      portfolio_url: profile.portfolio_url ?? '',
      website_url: profile.website_url ?? '',
    },
  });

  useEffect(() => {
    reset({
      full_name: profile.full_name ?? '',
      headline: profile.headline ?? '',
      bio: profile.bio ?? '',
      avatar_url: profile.avatar_url ?? '',
      location: profile.location ?? '',
      github_url: profile.github_url ?? '',
      linkedin_url: profile.linkedin_url ?? '',
      portfolio_url: profile.portfolio_url ?? '',
      website_url: profile.website_url ?? '',
    });
  }, [profile, reset]);

  const avatarPreview = watch('avatar_url');
  const fullNamePreview = watch('full_name');

  const onSubmit = async (values: ProfileUpdateFormValues) => {
    try {
      await updateMutation.mutateAsync({
        full_name: emptyToNull(values.full_name),
        headline: emptyToNull(values.headline),
        bio: emptyToNull(values.bio),
        avatar_url: emptyToNull(values.avatar_url),
        location: emptyToNull(values.location),
        github_url: emptyToNull(values.github_url),
        linkedin_url: emptyToNull(values.linkedin_url),
        portfolio_url: emptyToNull(values.portfolio_url),
        website_url: emptyToNull(values.website_url),
      });
      toast({
        title: 'Profile updated',
        description: 'Your developer profile details have been saved.',
        variant: 'success',
      });
    } catch (error) {
      toast({
        title: 'Update failed',
        description: getErrorMessage(error, 'Could not update profile.'),
        variant: 'destructive',
      });
    }
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-4">
          <Avatar className="h-14 w-14">
            <AvatarImage
              src={avatarPreview || profile.avatar_url}
              alt={profile.username}
            />
            <AvatarFallback>
              {(fullNamePreview || profile.username).slice(0, 2).toUpperCase()}
            </AvatarFallback>
          </Avatar>
          <div>
            <CardTitle className="text-lg">Basic information</CardTitle>
            <CardDescription className="font-mono text-xs">
              @{profile.username}
            </CardDescription>
          </div>
        </div>
      </CardHeader>

      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="profile-full-name" className="text-sm font-medium">
                Full name
              </label>
              <Input
                id="profile-full-name"
                placeholder="Ada Lovelace"
                aria-invalid={Boolean(errors.full_name)}
                {...register('full_name')}
              />
              {errors.full_name ? (
                <p className="text-xs text-red-500">{errors.full_name.message}</p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="profile-location" className="text-sm font-medium">
                Location
              </label>
              <Input
                id="profile-location"
                placeholder="San Francisco, CA / Remote"
                aria-invalid={Boolean(errors.location)}
                {...register('location')}
              />
              {errors.location ? (
                <p className="text-xs text-red-500">{errors.location.message}</p>
              ) : null}
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="profile-headline" className="text-sm font-medium">
              Headline
            </label>
            <Input
              id="profile-headline"
              placeholder="Staff Distributed Systems Engineer · Rust & Go"
              aria-invalid={Boolean(errors.headline)}
              {...register('headline')}
            />
            {errors.headline ? (
              <p className="text-xs text-red-500">{errors.headline.message}</p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label htmlFor="profile-bio" className="text-sm font-medium">
              Bio
            </label>
            <Textarea
              id="profile-bio"
              rows={4}
              placeholder="Tell other developers what you build, write about, and care about."
              aria-invalid={Boolean(errors.bio)}
              {...register('bio')}
            />
            {errors.bio ? (
              <p className="text-xs text-red-500">{errors.bio.message}</p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label htmlFor="profile-avatar-url" className="text-sm font-medium">
              Avatar URL
            </label>
            <Input
              id="profile-avatar-url"
              type="url"
              placeholder="https://avatars.githubusercontent.com/u/..."
              aria-invalid={Boolean(errors.avatar_url)}
              {...register('avatar_url')}
            />
            {errors.avatar_url ? (
              <p className="text-xs text-red-500">{errors.avatar_url.message}</p>
            ) : null}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="profile-github-url" className="text-sm font-medium">
                GitHub URL
              </label>
              <Input
                id="profile-github-url"
                type="url"
                placeholder="https://github.com/username"
                aria-invalid={Boolean(errors.github_url)}
                {...register('github_url')}
              />
              {errors.github_url ? (
                <p className="text-xs text-red-500">{errors.github_url.message}</p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="profile-linkedin-url" className="text-sm font-medium">
                LinkedIn URL
              </label>
              <Input
                id="profile-linkedin-url"
                type="url"
                placeholder="https://linkedin.com/in/username"
                aria-invalid={Boolean(errors.linkedin_url)}
                {...register('linkedin_url')}
              />
              {errors.linkedin_url ? (
                <p className="text-xs text-red-500">{errors.linkedin_url.message}</p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="profile-portfolio-url" className="text-sm font-medium">
                Portfolio URL
              </label>
              <Input
                id="profile-portfolio-url"
                type="url"
                placeholder="https://your-portfolio.dev"
                aria-invalid={Boolean(errors.portfolio_url)}
                {...register('portfolio_url')}
              />
              {errors.portfolio_url ? (
                <p className="text-xs text-red-500">{errors.portfolio_url.message}</p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="profile-website-url" className="text-sm font-medium">
                Website URL
              </label>
              <Input
                id="profile-website-url"
                type="url"
                placeholder="https://blog.example.com"
                aria-invalid={Boolean(errors.website_url)}
                {...register('website_url')}
              />
              {errors.website_url ? (
                <p className="text-xs text-red-500">{errors.website_url.message}</p>
              ) : null}
            </div>
          </div>
        </CardContent>

        <CardFooter className="justify-end gap-2 border-t border-border pt-4">
          <Button
            type="submit"
            disabled={!isDirty}
            isLoading={isSubmitting || updateMutation.isPending}
          >
            Save profile
          </Button>
        </CardFooter>
      </form>
    </Card>
  );
}
