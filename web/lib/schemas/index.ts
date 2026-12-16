import { z } from "zod";

const scopeEntry = z
  .string()
  .trim()
  .min(1, "Scope entries cannot be empty")
  .max(255)
  .regex(/^[^\s<>"']+$/, "Scope entries cannot contain spaces or angle brackets");

export const programCreateSchema = z.object({
  slug: z
    .string()
    .trim()
    .toLowerCase()
    .min(2)
    .max(64)
    .regex(/^[a-z0-9][a-z0-9._-]*$/, "Use lowercase letters, numbers, dots, dashes or underscores"),
  name: z.string().trim().min(2).max(120),
  platform: z.string().trim().max(60).default("private"),
  description: z.string().trim().max(4000).default(""),
  authorized: z.boolean().default(false),
  authorizationReference: z.string().trim().max(500).default(""),
  inScope: z.array(scopeEntry).min(1, "At least one in-scope asset is required").max(500),
  outOfScope: z.array(scopeEntry).max(500).default([]),
  rules: z.array(z.string().trim().max(500)).max(200).default([]),
  rps: z.number().min(0.1).max(100).default(5),
  concurrency: z.number().int().min(1).max(50).default(3),
  maxRequestsPerMinute: z.number().int().min(1).max(10_000).default(120),
});

export const programUpdateSchema = programCreateSchema.partial().extend({
  status: z.enum(["active", "paused", "archived"]).optional(),
});

export const assessmentCreateSchema = z.object({
  program: z.string().trim().min(2).max(64),
  name: z.string().trim().min(2).max(120),
  objective: z.string().trim().max(4000).optional(),
  agents: z.array(z.string().trim().min(1).max(60)).min(1).max(12),
  mode: z.enum(["passive", "standard", "deep"]).default("passive"),
  runMode: z.enum(["auto", "manual"]).default("auto"),
  runtime: z.enum(["opencode", "claude"]).optional(),
  model: z
    .string()
    .trim()
    .max(200)
    .regex(/^[A-Za-z0-9][A-Za-z0-9._\-/:[\]@+]*$/, "Model id cannot contain spaces")
    .optional(),
  confirmAuthorization: z.literal(true, {
    message: "You must confirm authorization before launching an assessment",
  }),
});

export const findingPatchSchema = z.object({
  status: z.enum(["candidate", "needs_review", "validated", "rejected", "duplicate", "informational"]).optional(),
  severity: z.enum(["critical", "high", "medium", "low", "informational"]).optional(),
  comments: z.string().trim().max(4000).optional(),
  reviewer: z.string().trim().max(120).optional(),
});

export const loginSchema = z.object({
  password: z.string().min(1).max(256),
});

export const setupSchema = z
  .object({
    password: z.string().min(12, "Use at least 12 characters").max(256),
    confirm: z.string().min(1),
  })
  .refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });

export const settingsUpdateSchema = z.object({
  http: z
    .object({
      timeout_seconds: z.number().min(1).max(120).optional(),
      max_retries: z.number().int().min(0).max(10).optional(),
      max_redirects: z.number().int().min(0).max(20).optional(),
    })
    .optional(),
  safety: z
    .object({
      max_requests_per_minute: z.number().int().min(1).max(10_000).optional(),
      global_concurrency: z.number().int().min(1).max(50).optional(),
    })
    .optional(),
  llm: z
    .object({
      base_url: z.string().trim().max(500).optional(),
      api_key: z.string().trim().max(500).optional(),
      model: z.string().trim().min(1).max(200).optional(),
      runtime: z.enum(["opencode", "claude"]).optional(),
      opencode_model: z.string().trim().min(1).max(200).optional(),
    })
    .optional(),
});

export const wordlistUploadSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1)
    .max(120)
    .regex(/^[A-Za-z0-9][A-Za-z0-9._-]*\.txt$/, "Only .txt files are allowed"),
  content: z.string().min(1).max(5_000_000),
});

export const assessmentActionSchema = z.object({
  action: z.enum(["start", "cancel", "rerun", "continue"]),
});

export type ProgramCreateInput = z.infer<typeof programCreateSchema>;
export type ProgramUpdateInput = z.infer<typeof programUpdateSchema>;
export type AssessmentCreateInput = z.infer<typeof assessmentCreateSchema>;
export type FindingPatchInput = z.infer<typeof findingPatchSchema>;
export type SettingsUpdateInput = z.infer<typeof settingsUpdateSchema>;
export type WordlistUploadInput = z.infer<typeof wordlistUploadSchema>;
