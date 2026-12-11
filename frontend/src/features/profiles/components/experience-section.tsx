'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { Briefcase, Pencil, Plus, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import {
  useCreateExperienceMutation,
  useDeleteExperienceMutation,
  useUpdateExperienceMutation,
} from '@/features/profiles/api';
import {
  EMPLOYMENT_TYPE_VALUES,
  emptyToNull,
  type ExperienceFormValues,
  experienceSchema,
} from '@/features/profiles/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import type { EmploymentType, ExperienceResponse } from '@/types/api';

interface ExperienceSectionProps {
  experiences: ExperienceResponse[];
}

const EMPLOYMENT_LABELS: Record<EmploymentType, string> = {
  FULL_TIME: 'Full-time',
  PART_TIME: 'Part-time',
  CONTRACT: 'Contract',
  FREELANCE: 'Freelance',
  INTERNSHIP: 'Internship',
  OPEN_SOURCE: 'Open source',
};

function formatDateRange(start: string, end: string | null, isCurrent: boolean): string {
  const fmt = (iso: string) => {
    const parsed = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(parsed.getTime())) return iso;
    return parsed.toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
  };
  return `${fmt(start)} – ${isCurrent ? 'Present' : end ? fmt(end) : 'Present'}`;
}

export function ExperienceSection({ experiences }: ExperienceSectionProps) {
  const createMutation = useCreateExperienceMutation();
  const updateMutation = useUpdateExperienceMutation();
  const deleteMutation = useDeleteExperienceMutation();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ExperienceResponse | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ExperienceFormValues>({
    resolver: zodResolver(experienceSchema),
    defaultValues: {
      company: '',
      role: '',
      description: '',
      employment_type: 'FULL_TIME',
      start_date: '',
      end_date: '',
      is_current: false,
    },
  });

  const isCurrent = watch('is_current');

  useEffect(() => {
    if (isCurrent) {
      setValue('end_date', '');
    }
  }, [isCurrent, setValue]);

  const openCreateDialog = () => {
    setEditingItem(null);
    reset({
      company: '',
      role: '',
      description: '',
      employment_type: 'FULL_TIME',
      start_date: '',
      end_date: '',
      is_current: false,
    });
    setDialogOpen(true);
  };

  const openEditDialog = (item: ExperienceResponse) => {
    setEditingItem(item);
    reset({
      company: item.company,
      role: item.role,
      description: item.description ?? '',
      employment_type: item.employment_type,
      start_date: item.start_date.slice(0, 10),
      end_date: item.end_date ? item.end_date.slice(0, 10) : '',
      is_current: item.is_current,
    });
    setDialogOpen(true);
  };

  const onSubmit = async (values: ExperienceFormValues) => {
    const payload = {
      company: values.company.trim(),
      role: values.role.trim(),
      description: emptyToNull(values.description),
      employment_type: values.employment_type,
      start_date: values.start_date,
      end_date: values.is_current ? null : emptyToNull(values.end_date),
      is_current: values.is_current,
    };

    try {
      if (editingItem) {
        await updateMutation.mutateAsync({ id: editingItem.id, payload });
        toast({ title: 'Experience updated', variant: 'success' });
      } else {
        await createMutation.mutateAsync(payload);
        toast({ title: 'Experience added', variant: 'success' });
      }
      setDialogOpen(false);
    } catch (error) {
      toast({
        title: 'Could not save experience',
        description: getErrorMessage(error, 'Failed to save experience entry.'),
        variant: 'destructive',
      });
    }
  };

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    try {
      await deleteMutation.mutateAsync(id);
      toast({ title: 'Experience removed', variant: 'default' });
    } catch (error) {
      toast({
        title: 'Delete failed',
        description: getErrorMessage(error, 'Failed to delete experience.'),
        variant: 'destructive',
      });
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-4 space-y-0">
        <div>
          <CardTitle className="text-lg">Experience</CardTitle>
          <CardDescription>
            Roles, engineering teams, and open-source contributions.
          </CardDescription>
        </div>
        <Button type="button" size="sm" variant="secondary" onClick={openCreateDialog}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add role
        </Button>
      </CardHeader>

      <CardContent>
        {experiences.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border px-4 py-8 text-center">
            <Briefcase className="mb-2 h-6 w-6 text-muted-foreground" aria-hidden="true" />
            <p className="text-sm text-muted-foreground">
              No experience entries yet. Add your work history or open-source work.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {experiences.map((exp) => (
              <div
                key={exp.id}
                className="flex flex-col justify-between gap-3 rounded-lg border border-border bg-surface/60 p-4 sm:flex-row sm:items-start"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h4 className="font-semibold text-foreground">{exp.role}</h4>
                    <Badge variant="outline" className="text-[11px]">
                      {EMPLOYMENT_LABELS[exp.employment_type]}
                    </Badge>
                  </div>
                  <p className="text-sm text-muted-foreground">
                    {exp.company} ·{' '}
                    <span className="font-mono text-xs">
                      {formatDateRange(exp.start_date, exp.end_date, exp.is_current)}
                    </span>
                  </p>
                  {exp.description ? (
                    <p className="pt-1 text-sm text-foreground/90 whitespace-pre-line">
                      {exp.description}
                    </p>
                  ) : null}
                </div>

                <div className="flex shrink-0 items-center gap-1">
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    aria-label={`Edit ${exp.role} at ${exp.company}`}
                    onClick={() => openEditDialog(exp)}
                  >
                    <Pencil className="h-4 w-4" aria-hidden="true" />
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    aria-label={`Delete ${exp.role} at ${exp.company}`}
                    isLoading={deletingId === exp.id && deleteMutation.isPending}
                    onClick={() => handleDelete(exp.id)}
                    className="text-muted-foreground hover:text-red-500"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {editingItem ? 'Edit experience' : 'Add experience'}
            </DialogTitle>
            <DialogDescription>
              Share your role, organization, and impact.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit(onSubmit)} className="mt-4 space-y-4" noValidate>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="exp-role" className="text-sm font-medium">
                  Role
                </label>
                <Input
                  id="exp-role"
                  placeholder="Senior Backend Engineer"
                  aria-invalid={Boolean(errors.role)}
                  {...register('role')}
                />
                {errors.role ? (
                  <p className="text-xs text-red-500">{errors.role.message}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="exp-company" className="text-sm font-medium">
                  Company
                </label>
                <Input
                  id="exp-company"
                  placeholder="Acme Cloud"
                  aria-invalid={Boolean(errors.company)}
                  {...register('company')}
                />
                {errors.company ? (
                  <p className="text-xs text-red-500">{errors.company.message}</p>
                ) : null}
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="exp-type" className="text-sm font-medium">
                Employment type
              </label>
              <select
                id="exp-type"
                {...register('employment_type')}
                className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {EMPLOYMENT_TYPE_VALUES.map((value) => (
                  <option key={value} value={value}>
                    {EMPLOYMENT_LABELS[value]}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="exp-start" className="text-sm font-medium">
                  Start date
                </label>
                <Input
                  id="exp-start"
                  type="date"
                  aria-invalid={Boolean(errors.start_date)}
                  {...register('start_date')}
                />
                {errors.start_date ? (
                  <p className="text-xs text-red-500">{errors.start_date.message}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="exp-end" className="text-sm font-medium">
                  End date
                </label>
                <Input
                  id="exp-end"
                  type="date"
                  disabled={isCurrent}
                  aria-invalid={Boolean(errors.end_date)}
                  {...register('end_date')}
                />
                {errors.end_date ? (
                  <p className="text-xs text-red-500">{errors.end_date.message}</p>
                ) : null}
              </div>
            </div>

            <label className="flex items-center gap-2 text-sm text-foreground">
              <input
                type="checkbox"
                className="h-4 w-4 rounded border-input bg-background accent-primary"
                {...register('is_current')}
              />
              I currently work here
            </label>

            <div className="space-y-1.5">
              <label htmlFor="exp-description" className="text-sm font-medium">
                Description
              </label>
              <Textarea
                id="exp-description"
                rows={3}
                placeholder="Key systems built, architecture decisions, or metrics."
                aria-invalid={Boolean(errors.description)}
                {...register('description')}
              />
              {errors.description ? (
                <p className="text-xs text-red-500">{errors.description.message}</p>
              ) : null}
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setDialogOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                isLoading={
                  isSubmitting || createMutation.isPending || updateMutation.isPending
                }
              >
                {editingItem ? 'Save changes' : 'Add experience'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
