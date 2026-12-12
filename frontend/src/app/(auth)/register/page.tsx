'use client';

import { zodResolver } from '@hookform/resolvers/zod';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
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
import { useRegisterMutation } from '@/features/auth/api';
import { type RegisterFormValues, registerSchema } from '@/features/auth/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';

export default function RegisterPage() {
  const router = useRouter();
  const registerMutation = useRegisterMutation();

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      email: '',
      username: '',
      password: '',
      confirmPassword: '',
    },
  });

  const serverError = registerMutation.error
    ? getErrorMessage(registerMutation.error, 'Unable to create account.')
    : null;

  const onSubmit = async (values: RegisterFormValues) => {
    try {
      const response = await registerMutation.mutateAsync({
        email: values.email.trim().toLowerCase(),
        username: values.username.trim().toLowerCase(),
        password: values.password,
      });
      if (response.user.is_verified) {
        toast({
          title: 'Account created',
          description: 'Your account is ready. You can sign in now.',
          variant: 'success',
        });
        router.push('/login');
      } else {
        toast({
          title: 'Account created',
          description: response.message || 'Check your email for a verification token.',
          variant: 'success',
        });
        router.push('/verify-email');
      }
    } catch {
      // Handled by registerMutation.error banner
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">Create developer account</CardTitle>
        <CardDescription>
          Join dev.social to share projects, architecture notes, and technical threads.
        </CardDescription>
      </CardHeader>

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
            <label htmlFor="register-email" className="text-sm font-medium text-foreground">
              Email
            </label>
            <Input
              id="register-email"
              type="email"
              autoComplete="email"
              placeholder="ada@dev.social"
              aria-invalid={Boolean(errors.email)}
              aria-describedby={errors.email ? 'register-email-error' : undefined}
              {...register('email')}
            />
            {errors.email ? (
              <p id="register-email-error" className="text-xs text-red-500">
                {errors.email.message}
              </p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-username" className="text-sm font-medium text-foreground">
              Username
            </label>
            <Input
              id="register-username"
              type="text"
              autoComplete="username"
              placeholder="ada_lovelace"
              className="font-mono"
              aria-invalid={Boolean(errors.username)}
              aria-describedby={errors.username ? 'register-username-error' : undefined}
              {...register('username')}
            />
            <p className="text-xs text-muted-foreground">
              3–32 characters: letters, numbers, and underscores.
            </p>
            {errors.username ? (
              <p id="register-username-error" className="text-xs text-red-500">
                {errors.username.message}
              </p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-password" className="text-sm font-medium text-foreground">
              Password
            </label>
            <Input
              id="register-password"
              type="password"
              autoComplete="new-password"
              placeholder="At least 8 characters"
              aria-invalid={Boolean(errors.password)}
              aria-describedby={errors.password ? 'register-password-error' : undefined}
              {...register('password')}
            />
            <p className="text-xs text-muted-foreground">
              Include uppercase, lowercase, and at least one number.
            </p>
            {errors.password ? (
              <p id="register-password-error" className="text-xs text-red-500">
                {errors.password.message}
              </p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="register-confirm-password"
              className="text-sm font-medium text-foreground"
            >
              Confirm password
            </label>
            <Input
              id="register-confirm-password"
              type="password"
              autoComplete="new-password"
              placeholder="Re-enter your password"
              aria-invalid={Boolean(errors.confirmPassword)}
              aria-describedby={
                errors.confirmPassword ? 'register-confirm-password-error' : undefined
              }
              {...register('confirmPassword')}
            />
            {errors.confirmPassword ? (
              <p id="register-confirm-password-error" className="text-xs text-red-500">
                {errors.confirmPassword.message}
              </p>
            ) : null}
          </div>
        </CardContent>

        <CardFooter className="flex flex-col gap-3">
          <Button
            type="submit"
            className="w-full"
            isLoading={isSubmitting || registerMutation.isPending}
          >
            Create account
          </Button>
          <p className="text-center text-xs text-muted-foreground">
            Already have an account?{' '}
            <Link href="/login" className="font-medium text-primary hover:underline">
              Sign in
            </Link>
          </p>
        </CardFooter>
      </form>
    </Card>
  );
}
