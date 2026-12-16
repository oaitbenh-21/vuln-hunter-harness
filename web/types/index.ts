export type Severity = "critical" | "high" | "medium" | "low" | "informational";

export type FindingStatus =
  | "candidate"
  | "needs_review"
  | "validated"
  | "rejected"
  | "duplicate"
  | "informational";

export interface Evidence {
  kind: string;
  title: string;
  request: string;
  response: string;
  notes: string;
  path: string;
  captured_at: string;
}

export interface ValidationCheck {
  id: number;
  question: string;
  pass: boolean;
  reason: string;
}

export interface FindingValidation {
  finding_id?: string;
  title?: string;
  decision?: string;
  passed?: boolean;
  failed_questions?: number[];
  checks?: ValidationCheck[];
  confidence?: number;
  notes?: string[];
}

export interface Finding {
  id: string;
  target?: string;
  title: string;
  category: string;
  severity: Severity | string;
  confidence: number;
  status: FindingStatus | string;
  asset: string;
  endpoint: string;
  method: string;
  parameter: string;
  description: string;
  impact: string;
  preconditions: string;
  remediation: string;
  references: string[];
  reproduction: string[];
  evidence: Evidence[];
  cvss_vector: string;
  cvss_score: number;
  agent: string;
  tags: string[];
  validation: FindingValidation | Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Asset {
  host: string;
  url: string;
  status: number;
  title: string;
  server: string;
  tech: string[];
  headers: Record<string, string>;
  source: string;
  in_scope: boolean;
  first_seen: string;
  last_seen: string;
}

export interface EndpointRecord {
  id: string;
  target: string;
  url: string;
  method: string;
  status: number;
  contentType: string;
  source: string;
  asset: string;
  findings: string[];
}

export interface EvidenceRecord {
  id: string;
  target: string;
  findingId: string;
  findingTitle: string;
  kind: string;
  title: string;
  capturedAt: string;
  size: number;
  hasRequest: boolean;
  hasResponse: boolean;
  path: string;
}

export interface PlanTask {
  id: string;
  phase: string;
  module: string;
  agent: string;
  description: string;
  priority: number;
  status: "pending" | "in_progress" | "done" | "skipped" | "blocked";
  command: string;
  target: string;
  notes: string;
  updated_at: string;
}

export interface Program {
  slug: string;
  name: string;
  platform: string;
  description: string;
  authorized: boolean;
  authorizationReference: string;
  inScope: string[];
  outOfScope: string[];
  forbiddenActions: string[];
  rules: string[];
  rps: number;
  concurrency: number;
  maxRequestsPerMinute: number;
  status: "active" | "paused" | "archived";
  createdAt: string;
  updatedAt: string;
  assessmentCount?: number;
  findingCount?: number;
}

export type AgentRuntime = "opencode" | "claude";

export interface Assessment {
  id: string;
  program: string;
  target: string;
  name: string;
  objective?: string;
  agents: string[];
  mode: "passive" | "standard" | "deep";
  runMode: "auto" | "manual";
  /** LLM runtime chosen for this run: OpenCode or Claude Code (models/claude_local). */
  runtime: AgentRuntime;
  /** Model id for the chosen runtime (provider/model for OpenCode, bare id for Claude). */
  model?: string;
  status: "draft" | "running" | "awaiting_approval" | "completed" | "failed" | "cancelled";
  createdAt: string;
  startedAt: string | null;
  finishedAt: string | null;
  command: string;
  exitCode: number | null;
  summary: string;
  output: string;
}

export interface AgentTask {
  id: string;
  description: string;
  status: "pending" | "in_progress" | "done" | "skipped" | "blocked";
  priority: number;
  command: string;
}

export interface AgentInfo {
  name: string;
  description: string;
  mode: string;
  tools: string[];
  color: string;
  status: "idle" | "working" | "blocked";
  lastExecution: string | null;
  currentTask: string | null;
  tasksDone: number;
  tasksTotal: number;
  tasks: AgentTask[];
  findings: number;
  /** Effective default runtime label, e.g. "opencode" or "models/claude_local". Every agent can run on either runtime. */
  runtime?: string;
  runtimes?: string[];
  engine?: string[];
}

export interface ToolInfo {
  name: string;
  category: string;
  description: string;
  installed: boolean;
  version: string;
  path: string;
}

export interface Integration {
  name: string;
  type: string;
  configured: boolean;
  enabled: boolean;
  status: "connected" | "not_configured" | "unknown" | "error";
  detail: string;
}

export interface Wordlist {
  name: string;
  path: string;
  category: string;
  sizeBytes: number;
  entries: number;
  updatedAt: string;
}

export interface ActivityEvent {
  id: string;
  ts: string;
  actor: string;
  action: string;
  target: string;
  assessmentId: string;
  result: string;
  metadata?: Record<string, unknown>;
}

export interface Overview {
  metrics: {
    programs: number;
    activeAssessments: number;
    assets: number;
    endpoints: number;
    candidateFindings: number;
    confirmedFindings: number;
    reports: number;
  };
  severity: Record<Severity, number>;
  recentAssessments: Assessment[];
  agentStatus: AgentInfo[];
  recentFindings: Finding[];
  recentActivity: ActivityEvent[];
  taskProgress: { done: number; total: number; pending: number; inProgress: number; blocked: number };
  generatedAt: string;
}

export interface ApiError {
  code: string;
  message: string;
}
