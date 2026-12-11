'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { GraduationCap, Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';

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
import {
  useCreateEducationMutation,
  useDeleteEducationMutation,
  useUpdateEducationMutation,
} from '@/features/profiles/api';
import {
  type EducationFormValues,
  educationSchema,
  emptyToNull,
} from '@/features/profiles/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import type { EducationResponse } from '@/types/api';

interface EducationSectionProps {
  educations: EducationResponse[];
}

function formatDateRange(start: string, end: string | null): string {
  const fmt = (iso: string) => {
    const parsed = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(parsed.getTime())) return iso;
    return parsed.toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
  };
  return `${fmt(start)} – ${end ? fmt(end) : 'Present'}`;
}

export function EducationSection({ educations }: EducationSectionProps) {
  const createMutation = useCreateEducationMutation();
  const updateMutation = useUpdateEducationMutation();
  const deleteMutation = useDeleteEducationMutation();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<EducationResponse | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<EducationFormValues>({
    resolver: zodResolver(educationSchema),
    defaultValues: {
      institution: '',
      degree: '',
      field_of_study: '',
      start_date: '',
      end_date: '',
    },
  });

  const openCreateDialog = () => {
    setEditingItem(null);
    reset({
      institution: '',
      degree: '',
      field_of_study: '',
      start_date: '',
      end_date: '',
    });
    setDialogOpen(true);
  };

  const openEditDialog = (item: EducationResponse) => {
    setEditingItem(item);
    reset({
      institution: item.institution,
      degree: item.degree,
      field_of_study: item.field_of_study ?? '',
      start_date: item.start_date.slice(0, 10),
      end_date: item.end_date ? item.end_date.slice(0, 10) : '',
    });
    setDialogOpen(true);
  };

  const onSubmit = async (values: EducationFormValues) => {
    const payload = {
      institution: values.institution.trim(),
      degree: values.degree.trim(),
      field_of_study: emptyToNull(values.field_of_study),
      start_date: values.start_date,
      end_date: emptyToNull(values.end_date),
    };

    try {
      if (editingItem) {
        await updateMutation.mutateAsync({ id: editingItem.id, payload });
        toast({ title: 'Education updated', variant: 'success' });
      } else {
        await createMutation.mutateAsync(payload);
        toast({ title: 'Education added', variant: 'success' });
      }
      setDialogOpen(false);
    } catch (error) {
      toast({
        title: 'Could not save education',
        description: getErrorMessage(error, 'Failed to save education entry.'),
        variant: 'destructive',
      });
    }
  };

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    try {
      await deleteMutation.mutateAsync(id);
      toast({ title: 'Education removed', variant: 'default' });
    } catch (error) {
      toast({
        title: 'Delete failed',
        description: getErrorMessage(error, 'Failed to delete education entry.'),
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
          <CardTitle className="text-lg">Education</CardTitle>
          <CardDescription>
            Degrees, bootcamps, and academic background.
          </CardDescription>
        </div>
        <Button type="button" size="sm" variant="secondary" onClick={openCreateDialog}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add education
        </Button>
      </CardHeader>

      <CardContent>
        {educations.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border px-4 py-8 text-center">
            <GraduationCap
              className="mb-2 h-6 w-6 text-muted-foreground"
              aria-hidden="true"
            />
            <p className="text-sm text-muted-foreground">
              No education entries yet. Add your university or training program.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {educations.map((edu) => (
              <div
                key={edu.id}
                className="flex flex-col justify-between gap-3 rounded-lg border border-border bg-surface/60 p-4 sm:flex-row sm:items-start"
              >
                <div className="space-y-1">
                  <h4 className="font-semibold text-foreground">{edu.institution}</h4>
                  <p className="text-sm text-foreground/90">
                    {edu.degree}
                    {edu.field_of_study ? ` · ${edu.field_of_study}` : ''}
                  </p>
                  <p className="font-mono text-xs text-muted-foreground">
                    {formatDateRange(edu.start_date, edu.end_date)}
                  </p>
                </div>

                <div className="flex shrink-0 items-center gap-1">
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    aria-label={`Edit ${edu.institution}`}
                    onClick={() => openEditDialog(edu)}
                  >
                    <Pencil className="h-4 w-4" aria-hidden="true" />
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    aria-label={`Delete ${edu.institution}`}
                    isLoading={deletingId === edu.id && deleteMutation.isPending}
                    onClick={() => handleDelete(edu.id)}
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
              {editingItem ? 'Edit education' : 'Add education'}
            </DialogTitle>
            <DialogDescription>
              Add your degree, field of study, and attendance dates.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit(onSubmit)} className="mt-4 space-y-4" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="edu-institution" className="text-sm font-medium">
                Institution
              </label>
              <Input
                id="edu-institution"
                placeholder="University of California, Berkeley"
                aria-invalid={Boolean(errors.institution)}
                {...register('institution')}
              />
              {errors.institution ? (
                <p className="text-xs text-red-500">{errors.institution.message}</p>
              ) : null}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="edu-degree" className="text-sm font-medium">
                  Degree
                </label>
                <Input
                  id="edu-degree"
                  placeholder="B.S."
                  aria-invalid={Boolean(errors.degree)}
                  {...register('degree')}
                />
                {errors.degree ? (
                  <p className="text-xs text-red-500">{errors.degree.message}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="edu-field" className="text-sm font-medium">
                  Field of study
                </label>
                <Input
                  id="edu-field"
                  placeholder="Computer Science"
                  aria-invalid={Boolean(errors.field_of_study)}
                  {...register('field_of_study')}
                />
                {errors.field_of_study ? (
                  <p className="text-xs text-red-500">{errors.field_of_study.message}</p>
                ) : null}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="edu-start" className="text-sm font-medium">
                  Start date
                </label>
                <Input
                  id="edu-start"
                  type="date"
                  aria-invalid={Boolean(errors.start_date)}
                  {...register('start_date')}
                />
                {errors.start_date ? (
                  <p className="text-xs text-red-500">{errors.start_date.message}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="edu-end" className="text-sm font-medium">
                  End date
                </label>
                <Input
                  id="edu-end"
                  type="date"
                  aria-invalid={Boolean(errors.end_date)}
                  {...register('end_date')}
                />
                {errors.end_date ? (
                  <p className="text-xs text-red-500">{errors.end_date.message}</p>
                ) : null}
              </div>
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
                {editingItem ? 'Save changes' : 'Add education'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
