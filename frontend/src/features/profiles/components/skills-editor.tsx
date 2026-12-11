'use client';

import { Plus, Save, X } from 'lucide-react';
import { useEffect, useState } from 'react';

import { Badge } from '@/components/ui/badge';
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
import { useReplaceSkillsMutation } from '@/features/profiles/api';
import { SKILL_PROFICIENCY_VALUES } from '@/features/profiles/schemas';
import { toast } from '@/hooks/use-toast';
import { getErrorMessage } from '@/lib/api/errors';
import type { SkillItemRequest, SkillProficiency, SkillResponse } from '@/types/api';

interface SkillsEditorProps {
  initialSkills: SkillResponse[];
}

const PROFICIENCY_LABELS: Record<SkillProficiency, string> = {
  BEGINNER: 'Beginner',
  INTERMEDIATE: 'Intermediate',
  ADVANCED: 'Advanced',
  EXPERT: 'Expert',
};

export function SkillsEditor({ initialSkills }: SkillsEditorProps) {
  const replaceSkillsMutation = useReplaceSkillsMutation();

  const [skills, setSkills] = useState<SkillItemRequest[]>(() =>
    initialSkills.map((s) => ({ name: s.name, proficiency: s.proficiency })),
  );
  const [newSkillName, setNewSkillName] = useState('');
  const [newProficiency, setNewProficiency] = useState<SkillProficiency>('INTERMEDIATE');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    setSkills(initialSkills.map((s) => ({ name: s.name, proficiency: s.proficiency })));
    setDirty(false);
  }, [initialSkills]);

  const handleAddSkill = () => {
    const cleaned = newSkillName.trim().replace(/\s+/g, ' ');
    if (!cleaned) {
      setValidationError('Enter a skill name first.');
      return;
    }
    if (cleaned.length > 64) {
      setValidationError('Skill name must be at most 64 characters.');
      return;
    }
    if (skills.length >= 50) {
      setValidationError('You can add up to 50 skills.');
      return;
    }
    const exists = skills.some(
      (item) => item.name.toLowerCase() === cleaned.toLowerCase(),
    );
    if (exists) {
      setValidationError(`"${cleaned}" is already in your skills list.`);
      return;
    }

    setValidationError(null);
    setSkills((prev) => [...prev, { name: cleaned, proficiency: newProficiency }]);
    setNewSkillName('');
    setDirty(true);
  };

  const handleRemoveSkill = (nameToRemove: string) => {
    setSkills((prev) => prev.filter((item) => item.name !== nameToRemove));
    setDirty(true);
  };

  const handleProficiencyChange = (name: string, proficiency: SkillProficiency) => {
    setSkills((prev) =>
      prev.map((item) => (item.name === name ? { ...item, proficiency } : item)),
    );
    setDirty(true);
  };

  const handleSave = async () => {
    try {
      await replaceSkillsMutation.mutateAsync({ skills });
      setDirty(false);
      toast({
        title: 'Skills updated',
        description: 'Your technical stack has been saved.',
        variant: 'success',
      });
    } catch (error) {
      toast({
        title: 'Could not save skills',
        description: getErrorMessage(error, 'Failed to update skills.'),
        variant: 'destructive',
      });
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">Technical skills</CardTitle>
        <CardDescription>
          Add languages, frameworks, and tools with your proficiency level.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="flex flex-col gap-2 sm:flex-row">
          <div className="flex-1">
            <label htmlFor="new-skill-name" className="sr-only">
              Skill name
            </label>
            <Input
              id="new-skill-name"
              value={newSkillName}
              onChange={(event) => {
                setNewSkillName(event.target.value);
                if (validationError) setValidationError(null);
              }}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault();
                  handleAddSkill();
                }
              }}
              placeholder="e.g. TypeScript, PostgreSQL, Kubernetes"
            />
          </div>

          <div>
            <label htmlFor="new-skill-proficiency" className="sr-only">
              Proficiency level
            </label>
            <select
              id="new-skill-proficiency"
              value={newProficiency}
              onChange={(event) =>
                setNewProficiency(event.target.value as SkillProficiency)
              }
              className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:w-40"
            >
              {SKILL_PROFICIENCY_VALUES.map((level) => (
                <option key={level} value={level}>
                  {PROFICIENCY_LABELS[level]}
                </option>
              ))}
            </select>
          </div>

          <Button type="button" variant="secondary" onClick={handleAddSkill}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add
          </Button>
        </div>

        {validationError ? (
          <p role="alert" className="text-xs text-red-500">
            {validationError}
          </p>
        ) : null}

        {skills.length === 0 ? (
          <p className="rounded-lg border border-dashed border-border px-4 py-6 text-center text-sm text-muted-foreground">
            No skills added yet. Add your primary languages and frameworks above.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {skills.map((skill) => (
              <div
                key={skill.name}
                className="flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs"
              >
                <span className="font-mono font-medium text-foreground">
                  {skill.name}
                </span>
                <select
                  aria-label={`Proficiency for ${skill.name}`}
                  value={skill.proficiency}
                  onChange={(event) =>
                    handleProficiencyChange(
                      skill.name,
                      event.target.value as SkillProficiency,
                    )
                  }
                  className="rounded border border-border bg-background px-1.5 py-0.5 text-[11px] text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                >
                  {SKILL_PROFICIENCY_VALUES.map((level) => (
                    <option key={level} value={level}>
                      {PROFICIENCY_LABELS[level]}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => handleRemoveSkill(skill.name)}
                  aria-label={`Remove ${skill.name}`}
                  className="rounded p-0.5 text-muted-foreground transition-colors hover:bg-accent hover:text-red-500"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
        )}
      </CardContent>

      <CardFooter className="justify-between border-t border-border pt-4">
        <Badge variant="outline" className="font-mono">
          {skills.length} / 50 skills
        </Badge>
        <Button
          type="button"
          onClick={handleSave}
          disabled={!dirty}
          isLoading={replaceSkillsMutation.isPending}
        >
          <Save className="h-4 w-4" aria-hidden="true" />
          Save skills
        </Button>
      </CardFooter>
    </Card>
  );
}
