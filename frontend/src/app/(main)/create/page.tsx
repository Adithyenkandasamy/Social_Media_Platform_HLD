'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import {
  FileText,
  FolderGit2,
  ImageIcon,
  LogIn,
  Plus,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { EmptyState } from '@/components/shared/empty-state';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import {
  createPost,
  createProjectPost,
  uploadPostMedia,
} from '@/features/posts/api';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import { cn } from '@/lib/utils/cn';
import { useAuthStore } from '@/stores/auth-store';
import type { PostResponse, PostStatus, PostType } from '@/types/api';

const MAX_MEDIA_FILES = 4;
const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024;
const ALLOWED_IMAGE_TYPES = new Set([
  'image/jpeg',
  'image/png',
  'image/webp',
  'image/gif',
]);

function isValidOptionalUrl(value: string | undefined): boolean {
  if (!value || value.trim() === '') return true;
  try {
    const parsed = new URL(value.trim());
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

const composerSchema = z
  .object({
    post_type: z.enum(['TEXT', 'MEDIA', 'PROJECT']),
    content: z.string().max(5000, 'Content cannot exceed 5,000 characters.').optional(),
    status: z.enum(['PUBLISHED', 'DRAFT']),
    project_title: z.string().max(120, 'Title cannot exceed 120 characters.').optional(),
    project_description: z
      .string()
      .max(3000, 'Description cannot exceed 3,000 characters.')
      .optional(),
    github_url: z.string().optional(),
    live_demo_url: z.string().optional(),
  })
  .superRefine((values, ctx) => {
    if (values.post_type === 'TEXT') {
      if (!values.content || values.content.trim().length === 0) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['content'],
          message: 'Post content is required for text posts.',
        });
      }
    }

    if (values.post_type === 'PROJECT') {
      if (!values.project_title || values.project_title.trim().length === 0) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['project_title'],
          message: 'Project title is required.',
        });
      }
      if (
        !values.project_description ||
        values.project_description.trim().length === 0
      ) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['project_description'],
          message: 'Project description is required.',
        });
      }
      if (!isValidOptionalUrl(values.github_url)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['github_url'],
          message: 'Enter a valid http:// or https:// URL.',
        });
      }
      if (!isValidOptionalUrl(values.live_demo_url)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['live_demo_url'],
          message: 'Enter a valid http:// or https:// URL.',
        });
      }
    }
  });

type ComposerFormValues = z.infer<typeof composerSchema>;

interface SelectedMediaItem {
  id: string;
  file: File;
  previewUrl: string;
  altText: string;
}

const POST_TYPE_OPTIONS: Array<{
  type: PostType;
  label: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  {
    type: 'TEXT',
    label: 'Text Post',
    description: 'Share thoughts, snippets, or technical notes',
    icon: FileText,
  },
  {
    type: 'MEDIA',
    label: 'Media',
    description: 'Upload screenshots, diagrams, or setup photos',
    icon: ImageIcon,
  },
  {
    type: 'PROJECT',
    label: 'Project Showcase',
    description: 'Highlight a repo, stack, and live demo',
    icon: FolderGit2,
  },
];

export default function CreatePostPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const isBootstrapping = useAuthStore((state) => state.isBootstrapping);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedMedia, setSelectedMedia] = useState<SelectedMediaItem[]>([]);
  const [mediaError, setMediaError] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<string | null>(null);

  const [technologies, setTechnologies] = useState<string[]>([]);
  const [techInput, setTechInput] = useState('');

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ComposerFormValues>({
    resolver: zodResolver(composerSchema),
    defaultValues: {
      post_type: 'TEXT',
      content: '',
      status: 'PUBLISHED',
      project_title: '',
      project_description: '',
      github_url: '',
      live_demo_url: '',
    },
  });

  const postType = watch('post_type');
  const status = watch('status');

  // Revoke object URLs on unmount to avoid memory leaks.
  const mediaRef = useRef<SelectedMediaItem[]>([]);
  mediaRef.current = selectedMedia;
  useEffect(() => {
    return () => {
      mediaRef.current.forEach((item) => URL.revokeObjectURL(item.previewUrl));
    };
  }, []);

  const handleSelectPostType = (nextType: PostType) => {
    setValue('post_type', nextType, { shouldValidate: false });
    setMediaError(null);
  };

  const handleFilesAdded = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setMediaError(null);

    const incoming = Array.from(fileList);
    if (selectedMedia.length + incoming.length > MAX_MEDIA_FILES) {
      setMediaError(`You can attach up to ${MAX_MEDIA_FILES} images per post.`);
      return;
    }

    const nextItems: SelectedMediaItem[] = [];
    for (const file of incoming) {
      if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
        setMediaError(
          `Unsupported file "${file.name}". Use JPEG, PNG, WebP, or GIF.`,
        );
        return;
      }
      if (file.size > MAX_FILE_SIZE_BYTES) {
        setMediaError(`"${file.name}" exceeds the 10 MB size limit.`);
        return;
      }
      nextItems.push({
        id: `${file.name}-${file.size}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        previewUrl: URL.createObjectURL(file),
        altText: '',
      });
    }

    setSelectedMedia((prev) => [...prev, ...nextItems]);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleRemoveMedia = (id: string) => {
    setSelectedMedia((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target) {
        URL.revokeObjectURL(target.previewUrl);
      }
      return prev.filter((item) => item.id !== id);
    });
  };

  const handleAltTextChange = (id: string, altText: string) => {
    setSelectedMedia((prev) =>
      prev.map((item) => (item.id === id ? { ...item, altText } : item)),
    );
  };

  const addTechnology = (rawValue: string) => {
    const candidates = rawValue
      .split(',')
      .map((part) => part.trim())
      .filter((part) => part.length > 0);

    if (candidates.length === 0) return;

    setTechnologies((prev) => {
      const existingLower = new Set(prev.map((t) => t.toLowerCase()));
      const next = [...prev];
      for (const candidate of candidates) {
        if (!existingLower.has(candidate.toLowerCase()) && next.length < 15) {
          existingLower.add(candidate.toLowerCase());
          next.push(candidate);
        }
      }
      return next;
    });
    setTechInput('');
  };

  const removeTechnology = (techToRemove: string) => {
    setTechnologies((prev) => prev.filter((tech) => tech !== techToRemove));
  };

  const onSubmit = async (values: ComposerFormValues) => {
    if (values.post_type === 'MEDIA' && selectedMedia.length === 0) {
      setMediaError('Select at least one image for a media post.');
      return;
    }

    try {
      let createdPost: PostResponse;

      if (values.post_type === 'PROJECT') {
        createdPost = await createProjectPost({
          content: values.content?.trim() || null,
          status: values.status as PostStatus,
          project_details: {
            title: values.project_title?.trim() ?? '',
            description: values.project_description?.trim() ?? '',
            github_url: values.github_url?.trim() || null,
            live_demo_url: values.live_demo_url?.trim() || null,
            technologies,
          },
        });
      } else {
        createdPost = await createPost({
          post_type: values.post_type,
          content: values.content?.trim() || null,
          status: values.status as PostStatus,
        });

        if (values.post_type === 'MEDIA' && selectedMedia.length > 0) {
          for (let index = 0; index < selectedMedia.length; index += 1) {
            const mediaItem = selectedMedia[index];
            if (!mediaItem) continue;
            setUploadProgress(
              `Uploading image ${index + 1} of ${selectedMedia.length}...`,
            );
            await uploadPostMedia(createdPost.id, {
              file: mediaItem.file,
              altText: mediaItem.altText,
              position: index,
            });
          }
        }
      }

      setUploadProgress(null);
      await queryClient.invalidateQueries({ queryKey: ['feed'] });
      toast({
        title:
          values.status === 'DRAFT' ? 'Draft saved' : 'Post published',
        variant: 'success',
      });
      router.push(`/posts/${createdPost.id}`);
    } catch (error) {
      setUploadProgress(null);
      toast({
        title: 'Failed to create post',
        description: getErrorMessage(error),
        variant: 'destructive',
      });
    }
  };

  if (!isBootstrapping && !isAuthenticated) {
    return (
      <div className="mx-auto max-w-2xl">
        <EmptyState
          icon={LogIn}
          title="Sign in to create a post"
          description="You need an authenticated developer account to publish posts, media, or project showcases."
          action={
            <Link
              href="/login"
              className="inline-flex h-9 items-center justify-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
            >
              Sign in
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">
          Create Post
        </h1>
        <p className="text-sm text-muted-foreground">
          Share a technical update, visual diagram, or project showcase.
        </p>
      </div>

      {/* Post Type Selector */}
      <div
        role="radiogroup"
        aria-label="Post type"
        className="grid gap-3 sm:grid-cols-3"
      >
        {POST_TYPE_OPTIONS.map((option) => {
          const Icon = option.icon;
          const isSelected = postType === option.type;
          return (
            <button
              key={option.type}
              type="button"
              role="radio"
              aria-checked={isSelected}
              onClick={() => handleSelectPostType(option.type)}
              className={cn(
                'flex flex-col items-start rounded-xl border p-3.5 text-left transition-colors',
                isSelected
                  ? 'border-primary bg-primary/10 text-foreground'
                  : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Icon
                  className={cn(
                    'h-4 w-4',
                    isSelected ? 'text-primary' : 'text-muted-foreground',
                  )}
                  aria-hidden="true"
                />
                <span>{option.label}</span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                {option.description}
              </p>
            </button>
          );
        })}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>
            {postType === 'TEXT'
              ? 'Write a text post'
              : postType === 'MEDIA'
                ? 'Share images or diagrams'
                : 'Showcase a project'}
          </CardTitle>
          <CardDescription>
            {postType === 'MEDIA'
              ? 'Images are uploaded right after the post is created.'
              : 'All fields are validated before publishing.'}
          </CardDescription>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            {/* Project Showcase Fields */}
            {postType === 'PROJECT' ? (
              <div className="space-y-4 rounded-lg border border-border bg-muted/30 p-4">
                <div className="space-y-1.5">
                  <label
                    htmlFor="project_title"
                    className="text-sm font-medium text-foreground"
                  >
                    Project title <span className="text-destructive">*</span>
                  </label>
                  <Input
                    id="project_title"
                    placeholder="e.g. Distributed Rate Limiter in Rust"
                    {...register('project_title')}
                  />
                  {errors.project_title ? (
                    <p className="text-xs text-destructive">
                      {errors.project_title.message}
                    </p>
                  ) : null}
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="project_description"
                    className="text-sm font-medium text-foreground"
                  >
                    Project description <span className="text-destructive">*</span>
                  </label>
                  <Textarea
                    id="project_description"
                    rows={4}
                    placeholder="What problem does it solve, and how is it architected?"
                    {...register('project_description')}
                  />
                  {errors.project_description ? (
                    <p className="text-xs text-destructive">
                      {errors.project_description.message}
                    </p>
                  ) : null}
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="github_url"
                      className="text-sm font-medium text-foreground"
                    >
                      GitHub URL
                    </label>
                    <Input
                      id="github_url"
                      type="url"
                      placeholder="https://github.com/user/repo"
                      {...register('github_url')}
                    />
                    {errors.github_url ? (
                      <p className="text-xs text-destructive">
                        {errors.github_url.message}
                      </p>
                    ) : null}
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="live_demo_url"
                      className="text-sm font-medium text-foreground"
                    >
                      Live demo URL
                    </label>
                    <Input
                      id="live_demo_url"
                      type="url"
                      placeholder="https://demo.example.com"
                      {...register('live_demo_url')}
                    />
                    {errors.live_demo_url ? (
                      <p className="text-xs text-destructive">
                        {errors.live_demo_url.message}
                      </p>
                    ) : null}
                  </div>
                </div>

                <div className="space-y-2">
                  <label
                    htmlFor="tech-input"
                    className="text-sm font-medium text-foreground"
                  >
                    Technologies
                  </label>
                  <div className="flex gap-2">
                    <Input
                      id="tech-input"
                      value={techInput}
                      onChange={(event) => setTechInput(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' || event.key === ',') {
                          event.preventDefault();
                          addTechnology(techInput);
                        }
                      }}
                      placeholder="Type a technology and press Enter (e.g. Next.js, FastAPI)"
                    />
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => addTechnology(techInput)}
                      disabled={!techInput.trim()}
                    >
                      <Plus className="h-4 w-4" aria-hidden="true" />
                      Add
                    </Button>
                  </div>

                  {technologies.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {technologies.map((tech) => (
                        <Badge
                          key={tech}
                          variant="secondary"
                          className="gap-1 pr-1 font-mono text-xs"
                        >
                          <span>{tech}</span>
                          <button
                            type="button"
                            onClick={() => removeTechnology(tech)}
                            className="rounded-sm p-0.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                            aria-label={`Remove ${tech}`}
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                </div>
              </div>
            ) : null}

            {/* Post Content / Caption */}
            <div className="space-y-1.5">
              <label
                htmlFor="content"
                className="text-sm font-medium text-foreground"
              >
                {postType === 'TEXT' ? (
                  <>
                    Post content <span className="text-destructive">*</span>
                  </>
                ) : (
                  'Caption / commentary (optional)'
                )}
              </label>
              <Textarea
                id="content"
                rows={postType === 'TEXT' ? 6 : 3}
                placeholder={
                  postType === 'TEXT'
                    ? 'Share a tip, architecture decision, or question...'
                    : 'Add context for your followers...'
                }
                {...register('content')}
              />
              {errors.content ? (
                <p className="text-xs text-destructive">{errors.content.message}</p>
              ) : null}
            </div>

            {/* Media Upload Picker */}
            {postType === 'MEDIA' ? (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-medium text-foreground">
                    Images ({selectedMedia.length}/{MAX_MEDIA_FILES})
                  </label>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={selectedMedia.length >= MAX_MEDIA_FILES}
                  >
                    <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                    Select images
                  </Button>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/jpeg,image/png,image/webp,image/gif"
                    multiple
                    className="hidden"
                    onChange={(event) => handleFilesAdded(event.target.files)}
                  />
                </div>

                {mediaError ? (
                  <p role="alert" className="text-xs text-destructive">
                    {mediaError}
                  </p>
                ) : null}

                {selectedMedia.length === 0 ? (
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="flex w-full flex-col items-center justify-center rounded-xl border border-dashed border-border bg-muted/30 px-6 py-10 text-center transition-colors hover:bg-muted/50"
                  >
                    <ImageIcon
                      className="mb-2 h-8 w-8 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <span className="text-sm font-medium text-foreground">
                      Click to upload images
                    </span>
                    <span className="mt-1 text-xs text-muted-foreground">
                      JPEG, PNG, WebP, or GIF up to 10 MB each
                    </span>
                  </button>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {selectedMedia.map((item, idx) => (
                      <div
                        key={item.id}
                        className="overflow-hidden rounded-lg border border-border bg-muted/20 p-2"
                      >
                        <div className="relative overflow-hidden rounded-md bg-muted">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={item.previewUrl}
                            alt={item.altText || `Selected image ${idx + 1}`}
                            className="h-40 w-full object-cover"
                          />
                          <button
                            type="button"
                            onClick={() => handleRemoveMedia(item.id)}
                            className="absolute right-2 top-2 inline-flex h-7 w-7 items-center justify-center rounded-md bg-black/70 text-white transition-colors hover:bg-black"
                            aria-label={`Remove image ${idx + 1}`}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <Input
                          value={item.altText}
                          onChange={(event) =>
                            handleAltTextChange(item.id, event.target.value)
                          }
                          placeholder="Alt text (optional)"
                          maxLength={500}
                          className="mt-2 h-8 text-xs"
                          aria-label={`Alt text for image ${idx + 1}`}
                        />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : null}

            {/* Status + Submit */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-muted-foreground">
                  Visibility:
                </span>
                <button
                  type="button"
                  onClick={() => setValue('status', 'PUBLISHED')}
                  className={cn(
                    'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
                    status === 'PUBLISHED'
                      ? 'bg-primary text-primary-foreground'
                      : 'bg-muted text-muted-foreground hover:text-foreground',
                  )}
                >
                  Published
                </button>
                <button
                  type="button"
                  onClick={() => setValue('status', 'DRAFT')}
                  className={cn(
                    'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
                    status === 'DRAFT'
                      ? 'bg-primary text-primary-foreground'
                      : 'bg-muted text-muted-foreground hover:text-foreground',
                  )}
                >
                  Draft
                </button>
              </div>

              <div className="flex items-center gap-2">
                {uploadProgress ? (
                  <span className="text-xs text-muted-foreground">
                    {uploadProgress}
                  </span>
                ) : null}
                <Button type="submit" isLoading={isSubmitting}>
                  {status === 'DRAFT' ? 'Save draft' : 'Publish post'}
                </Button>
              </div>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
