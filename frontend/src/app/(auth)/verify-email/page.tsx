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
import { useVerifyEmailMutation } from '@/features/auth/api';
import { type VerifyEmailFormValues, verifyEmailSchema } from '@/features/auth/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';

function VerifyEmailForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const verifyMutation = useVerifyEmailMutation();
  const [verifiedMessage, setVerifiedMessage] = useState<string | null>(null);

  const initialToken = searchParams.get('token') ?? '';

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<VerifyEmailFormValues>({
    resolver: zodResolver(verifyEmailSchema),
    defaultValues: {
      token: initialToken,
    },
  });

  useEffect(() => {
    if (initialToken) {
      setValue('token', initialToken);
    }
  }, [initialToken, setValue]);

  const serverError = verifyMutation.error
    ? getErrorMessage(verifyMutation.error, 'Verification failed. Check your token.')
    : null;

  const onSubmit = async (values: VerifyEmailFormValues) => {
    try {
      const response = await verifyMutation.mutateAsync({
        token: values.token.trim(),
      });
      const message = response.message || 'Email verified successfully. You can now sign in.';
      setVerifiedMessage(message);
      toast({
        title: 'Email verified',
        description: message,
        variant: 'success',
      });
    } catch {
      // Handled by verifyMutation.error banner
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">Verify your email</CardTitle>
        <CardDescription>
          Paste the verification token from your email to activate your account.
        </CardDescription>
      </CardHeader>

      {verifiedMessage ? (
        <CardContent className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-500">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-medium">Verification complete</p>
              <p className="mt-1 text-xs opacity-90">{verifiedMessage}</p>
            </div>
          </div>
          <Button type="button" className="w-full" onClick={() => router.push('/login')}>
            Continue to sign in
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
              <label htmlFor="verify-token" className="text-sm font-medium text-foreground">
                Verification token
              </label>
              <Input
                id="verify-token"
                type="text"
                placeholder="Paste your verification token"
                className="font-mono text-xs"
                aria-invalid={Boolean(errors.token)}
                aria-describedby={errors.token ? 'verify-token-error' : undefined}
                {...register('token')}
              />
              {errors.token ? (
                <p id="verify-token-error" className="text-xs text-red-500">
                  {errors.token.message}
                </p>
              ) : null}
            </div>
          </CardContent>

          <CardFooter className="flex flex-col gap-3">
            <Button
              type="submit"
              className="w-full"
              isLoading={isSubmitting || verifyMutation.isPending}
            >
              Verify email
            </Button>
            <p className="text-center text-xs text-muted-foreground">
              Already verified?{' '}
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

export default function VerifyEmailPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardHeader>
            <CardTitle className="text-xl">Verify your email</CardTitle>
            <CardDescription>Loading verification form...</CardDescription>
          </CardHeader>
        </Card>
      }
    >
      <VerifyEmailForm />
    </Suspense>
  );
}
