import { Terminal } from 'lucide-react';
import Link from 'next/link';

export default function AuthLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background px-4 py-12 text-foreground">
      <div className="mb-8 flex flex-col items-center gap-2 text-center">
        <Link
          href="/"
          className="flex items-center gap-2.5 font-mono text-lg font-semibold tracking-tight text-foreground transition-opacity hover:opacity-85"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-surface-elevated text-primary shadow-sm">
            <Terminal className="h-5 w-5" aria-hidden="true" />
          </span>
          <span>dev.social</span>
        </Link>
        <p className="text-xs text-muted-foreground">
          Developer social network for code, architecture, and projects
        </p>
      </div>

      <div className="w-full max-w-md">{children}</div>
    </div>
  );
}
