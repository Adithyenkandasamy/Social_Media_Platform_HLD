'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { CheckCircle2 } from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';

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
import { useResetPasswordMutation } from '@/features/auth/api';
import { type ResetPasswordFormValues, resetPasswordSchema } from '@/features/auth/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const resetMutation = useResetPasswordMutation();
  const [completedMessage, setCompletedMessage] = useState<string | null>(null);

  const initialToken = searchParams.get('token') ?? '';

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ResetPasswordFormValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: {
      token: initialToken,
      new_password: '',
      confirmPassword: '',
    },
  });

  useEffect(() => {
    if (initialToken) {
      setValue('token', initialToken);
    }
  }, [initialToken, setValue]);

  const serverError = resetMutation.error
    ? getErrorMessage(resetMutation.error, 'Unable to reset password.')
    : null;

  const onSubmit = async (values: ResetPasswordFormValues) => {
    try {
      const response = await resetMutation.mutateAsync({
        token: values.token.trim(),
        new_password: values.new_password,
      });
      const message = response.message || 'Password has been reset successfully.';
      setCompletedMessage(message);
      toast({
        title: 'Password updated',
        description: message,
        variant: 'success',
      });
    } catch {
      // Handled by resetMutation.error banner
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">Reset password</CardTitle>
        <CardDescription>
          Enter your reset token and choose a new password for your account.
        </CardDescription>
      </CardHeader>

      {completedMessage ? (
        <CardContent className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-500">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-medium">Password reset complete</p>
              <p className="mt-1 text-xs opacity-90">{completedMessage}</p>
            </div>
          </div>
          <Button type="button" className="w-full" onClick={() => router.push('/login')}>
            Sign in with new password
          </Button>
        </CardContent>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <CardContent className="space-y-4">
            {serverError ? (
              <div
                role="alert"
                className="rounded-lg border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-sm text-red-500"
              >
                {serverError}
              </div>
            ) : null}

            <div className="space-y-1.5">
              <label htmlFor="reset-token" className="text-sm font-medium text-foreground">
                Reset token
              </label>
              <Input
                id="reset-token"
                type="text"
                placeholder="Paste your password reset token"
                className="font-mono text-xs"
                aria-invalid={Boolean(errors.token)}
                aria-describedby={errors.token ? 'reset-token-error' : undefined}
                {...register('token')}
              />
              {errors.token ? (
                <p id="reset-token-error" className="text-xs text-red-500">
                  {errors.token.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="reset-new-password" className="text-sm font-medium text-foreground">
                New password
              </label>
              <Input
                id="reset-new-password"
                type="password"
                autoComplete="new-password"
                placeholder="At least 8 characters"
                aria-invalid={Boolean(errors.new_password)}
                aria-describedby={errors.new_password ? 'reset-new-password-error' : undefined}
                {...register('new_password')}
              />
              <p className="text-xs text-muted-foreground">
                Include uppercase, lowercase, and at least one number.
              </p>
              {errors.new_password ? (
                <p id="reset-new-password-error" className="text-xs text-red-500">
                  {errors.new_password.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="reset-confirm-password"
                className="text-sm font-medium text-foreground"
              >
                Confirm new password
              </label>
              <Input
                id="reset-confirm-password"
                type="password"
                autoComplete="new-password"
                placeholder="Re-enter your new password"
                aria-invalid={Boolean(errors.confirmPassword)}
                aria-describedby={
                  errors.confirmPassword ? 'reset-confirm-password-error' : undefined
                }
                {...register('confirmPassword')}
              />
              {errors.confirmPassword ? (
                <p id="reset-confirm-password-error" className="text-xs text-red-500">
                  {errors.confirmPassword.message}
                </p>
              ) : null}
            </div>
          </CardContent>

          <CardFooter className="flex flex-col gap-3">
            <Button
              type="submit"
              className="w-full"
              isLoading={isSubmitting || resetMutation.isPending}
            >
              Reset password
            </Button>
            <p className="text-center text-xs text-muted-foreground">
              Back to{' '}
              <Link href="/login" className="font-medium text-primary hover:underline">
                Sign in
              </Link>
            </p>
          </CardFooter>
        </form>
      )}
    </Card>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardHeader>
            <CardTitle className="text-xl">Reset password</CardTitle>
            <CardDescription>Loading reset form...</CardDescription>
          </CardHeader>
        </Card>
      }
    >
      <ResetPasswordForm />
    </Suspense>
  );
}
