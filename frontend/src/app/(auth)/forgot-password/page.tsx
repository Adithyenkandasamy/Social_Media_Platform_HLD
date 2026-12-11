'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import { MailCheck } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';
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
import { useForgotPasswordMutation } from '@/features/auth/api';
import {
  type ForgotPasswordFormValues,
  forgotPasswordSchema,
} from '@/features/auth/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';

export default function ForgotPasswordPage() {
  const forgotMutation = useForgotPasswordMutation();
  const [submittedMessage, setSubmittedMessage] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotPasswordFormValues>({
    resolver: zodResolver(forgotPasswordSchema),
    defaultValues: {
      email: '',
    },
  });

  const serverError = forgotMutation.error
    ? getErrorMessage(forgotMutation.error, 'Unable to request password reset.')
    : null;

  const onSubmit = async (values: ForgotPasswordFormValues) => {
    try {
      const response = await forgotMutation.mutateAsync({
        email: values.email.trim().toLowerCase(),
      });
      const message =
        response.message ||
        'If an account exists for that email, a password reset link has been sent.';
      setSubmittedMessage(message);
      toast({
        title: 'Reset request sent',
        description: message,
        variant: 'success',
      });
    } catch {
      // Handled by forgotMutation.error banner
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">Forgot password</CardTitle>
        <CardDescription>
          Enter your account email and we will send you a password reset token.
        </CardDescription>
      </CardHeader>

      {submittedMessage ? (
        <CardContent className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-500">
            <MailCheck className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-medium">Check your inbox</p>
              <p className="mt-1 text-xs opacity-90">{submittedMessage}</p>
            </div>
          </div>
          <div className="flex flex-col gap-2">
            <Link href="/reset-password" className="block">
              <Button type="button" className="w-full">
                Enter reset token
              </Button>
            </Link>
            <Link href="/login" className="block">
              <Button type="button" variant="ghost" className="w-full">
                Back to sign in
              </Button>
            </Link>
          </div>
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
              <label htmlFor="forgot-email" className="text-sm font-medium text-foreground">
                Email
              </label>
              <Input
                id="forgot-email"
                type="email"
                autoComplete="email"
                placeholder="ada@dev.social"
                aria-invalid={Boolean(errors.email)}
                aria-describedby={errors.email ? 'forgot-email-error' : undefined}
                {...register('email')}
              />
              {errors.email ? (
                <p id="forgot-email-error" className="text-xs text-red-500">
                  {errors.email.message}
                </p>
              ) : null}
            </div>
          </CardContent>

          <CardFooter className="flex flex-col gap-3">
            <Button
              type="submit"
              className="w-full"
              isLoading={isSubmitting || forgotMutation.isPending}
            >
              Send reset instructions
            </Button>
            <p className="text-center text-xs text-muted-foreground">
              Remembered your password?{' '}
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
