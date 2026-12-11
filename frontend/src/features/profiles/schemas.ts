import { z } from 'zod';

const optionalUrlSchema = z
  .string()
  .trim()
  .max(500, 'URL must be at most 500 characters.')
  .refine(
    (val) => {
      if (!val) return true;
      try {
        const parsed = new URL(val);
        return parsed.protocol === 'http:' || parsed.protocol === 'https:';
      } catch {
        return false;
      }
    },
    { message: 'Enter a valid http:// or https:// URL.' },
  );

export const profileUpdateSchema = z.object({
  full_name: z.string().trim().max(120, 'Full name must be at most 120 characters.'),
  headline: z.string().trim().max(160, 'Headline must be at most 160 characters.'),
  bio: z.string().trim().max(2000, 'Bio must be at most 2000 characters.'),
  avatar_url: optionalUrlSchema,
  location: z.string().trim().max(120, 'Location must be at most 120 characters.'),
  github_url: optionalUrlSchema,
  linkedin_url: optionalUrlSchema,
  portfolio_url: optionalUrlSchema,
  website_url: optionalUrlSchema,
});

export type ProfileUpdateFormValues = z.infer<typeof profileUpdateSchema>;

export const SKILL_PROFICIENCY_VALUES = [
  'BEGINNER',
  'INTERMEDIATE',
  'ADVANCED',
  'EXPERT',
] as const;

export const skillItemSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Skill name is required.')
    .max(64, 'Skill name must be at most 64 characters.'),
  proficiency: z.enum(SKILL_PROFICIENCY_VALUES),
});

export type SkillItemFormValues = z.infer<typeof skillItemSchema>;

export const EMPLOYMENT_TYPE_VALUES = [
  'FULL_TIME',
  'PART_TIME',
  'CONTRACT',
  'FREELANCE',
  'INTERNSHIP',
  'OPEN_SOURCE',
] as const;

export const experienceSchema = z
  .object({
    company: z
      .string()
      .trim()
      .min(1, 'Company is required.')
      .max(120, 'Company must be at most 120 characters.'),
    role: z
      .string()
      .trim()
      .min(1, 'Role is required.')
      .max(120, 'Role must be at most 120 characters.'),
    description: z.string().trim().max(2000, 'Description must be at most 2000 characters.'),
    employment_type: z.enum(EMPLOYMENT_TYPE_VALUES),
    start_date: z.string().min(1, 'Start date is required.'),
    end_date: z.string(),
    is_current: z.boolean(),
  })
  .refine((data) => !(data.is_current && data.end_date.trim().length > 0), {
    message: 'End date must be empty when currently working here.',
    path: ['end_date'],
  })
  .refine(
    (data) => {
      if (!data.end_date.trim() || !data.start_date.trim()) return true;
      return data.end_date >= data.start_date;
    },
    {
      message: 'End date cannot be earlier than start date.',
      path: ['end_date'],
    },
  );

export type ExperienceFormValues = z.infer<typeof experienceSchema>;

export const educationSchema = z
  .object({
    institution: z
      .string()
      .trim()
      .min(1, 'Institution is required.')
      .max(160, 'Institution must be at most 160 characters.'),
    degree: z
      .string()
      .trim()
      .min(1, 'Degree is required.')
      .max(120, 'Degree must be at most 120 characters.'),
    field_of_study: z
      .string()
      .trim()
      .max(120, 'Field of study must be at most 120 characters.'),
    start_date: z.string().min(1, 'Start date is required.'),
    end_date: z.string(),
  })
  .refine(
    (data) => {
      if (!data.end_date.trim() || !data.start_date.trim()) return true;
      return data.end_date >= data.start_date;
    },
    {
      message: 'End date cannot be earlier than start date.',
      path: ['end_date'],
    },
  );

export type EducationFormValues = z.infer<typeof educationSchema>;

export function emptyToNull(value: string | undefined | null): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}
