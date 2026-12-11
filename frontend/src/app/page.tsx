import { ArrowRight, Code2, Layers, Terminal } from 'lucide-react';
import Link from 'next/link';

import { Button } from '@/components/ui/button';

export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="border-b border-border">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2 font-mono text-sm font-semibold">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-border bg-surface-elevated text-primary">
              <Terminal className="h-4 w-4" aria-hidden="true" />
            </span>
            <span>dev.social</span>
          </div>
          <div className="flex items-center gap-2">
            <Link href="/login">
              <Button variant="ghost" size="sm">
                Sign in
              </Button>
            </Link>
            <Link href="/feed">
              <Button size="sm">
                Open Feed
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col justify-center px-4 py-16 sm:px-6">
        <div className="inline-flex w-fit items-center gap-2 rounded-full border border-border bg-surface px-3 py-1 font-mono text-xs text-muted-foreground">
          <Code2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span>Built for engineers, architects, and builders</span>
        </div>

        <h1 className="mt-6 text-4xl font-bold tracking-tight sm:text-5xl">
          Visual builds meet technical threads.
        </h1>

        <p className="mt-4 max-w-2xl text-base text-muted-foreground sm:text-lg">
          Share system architecture diagrams, project showcases, setup snapshots, and concise
          engineering updates in a noise-free developer network.
        </p>

        <div className="mt-8 flex flex-wrap items-center gap-3">
          <Link href="/feed">
            <Button size="lg">
              Explore Feed
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
          </Link>
          <Link href="/login">
            <Button variant="outline" size="lg">
              Sign in to your account
            </Button>
          </Link>
        </div>

        <div className="mt-14 grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-border bg-card p-5">
            <Layers className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="mt-3 text-sm font-semibold">Project Showcases</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Link repositories, live demos, and stack tags directly to your posts.
            </p>
          </div>
          <div className="rounded-xl border border-border bg-card p-5">
            <Terminal className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="mt-3 text-sm font-semibold">Technical Threads</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Discuss tradeoffs, debugging notes, and architecture decisions.
            </p>
          </div>
          <div className="rounded-xl border border-border bg-card p-5">
            <Code2 className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="mt-3 text-sm font-semibold">Developer Profiles</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Highlight verified skills, engineering experience, and shipped work.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
