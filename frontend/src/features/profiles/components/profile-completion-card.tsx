'use client';

import { CheckCircle2, CircleDashed } from 'lucide-react';

import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import type { ProfileCompletionResponse } from '@/types/api';

interface ProfileCompletionCardProps {
  completion: ProfileCompletionResponse;
}

function formatFieldLabel(field: string): string {
  return field
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function ProfileCompletionCard({ completion }: ProfileCompletionCardProps) {
  const clampedPercentage = Math.max(0, Math.min(100, Math.round(completion.percentage)));

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-4">
          <CardTitle className="text-base">Profile completion</CardTitle>
          <span className="font-mono text-sm font-semibold text-primary">
            {clampedPercentage}%
          </span>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div
          role="progressbar"
          aria-valuenow={clampedPercentage}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Profile completion percentage"
          className="h-2.5 w-full overflow-hidden rounded-full bg-muted"
        >
          <div
            className="h-full rounded-full bg-primary transition-all duration-300"
            style={{ width: `${clampedPercentage}%` }}
          />
        </div>

        {completion.missing_fields.length > 0 ? (
          <div className="space-y-2">
            <p className="text-xs font-medium text-muted-foreground">
              Add these to reach 100%:
            </p>
            <div className="flex flex-wrap gap-1.5">
              {completion.missing_fields.map((field) => (
                <Badge key={field} variant="outline" className="gap-1 text-xs">
                  <CircleDashed className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
                  {formatFieldLabel(field)}
                </Badge>
              ))}
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 text-xs font-medium text-emerald-500">
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            <span>Your developer profile is 100% complete.</span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
