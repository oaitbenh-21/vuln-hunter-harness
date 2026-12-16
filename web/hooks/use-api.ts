"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet, apiMutate } from "@/lib/client/api";
import type {
  ActivityEvent,
  AgentInfo,
  Assessment,
  EndpointRecord,
  EvidenceRecord,
  Finding,
  Integration,
  Overview,
  Program,
  ToolInfo,
  Wordlist,
} from "@/types";
import type { ReportFile } from "@/lib/engine/reports";
import type { CommandInfo } from "@/lib/engine/agents";
import type { EngineStatus } from "@/lib/engine/status";
import type { StrategyTarget } from "@/lib/engine/strategy";

export function useOverview() {
  return useQuery({
    queryKey: ["overview"],
    queryFn: () => apiGet<Overview>("/api/overview"),
    refetchInterval: 10_000,
  });
}

export function usePrograms() {
  return useQuery({
    queryKey: ["programs"],
    queryFn: () => apiGet<{ programs: Program[] }>("/api/programs").then((r) => r.programs),
  });
}

export function useProgram(slug: string) {
  return useQuery({
    queryKey: ["program", slug],
    queryFn: () => apiGet<{ program: Program }>(`/api/programs/${encodeURIComponent(slug)}`).then((r) => r.program),
    enabled: Boolean(slug),
  });
}

export function useAssessments() {
  return useQuery({
    queryKey: ["assessments"],
    queryFn: () => apiGet<{ assessments: Assessment[] }>("/api/assessments").then((r) => r.assessments),
    refetchInterval: 4_000,
  });
}

export function useAssessment(id: string) {
  return useQuery({
    queryKey: ["assessment", id],
    queryFn: () => apiGet<{ assessment: Assessment }>(`/api/assessments/${id}`).then((r) => r.assessment),
    enabled: Boolean(id),
    refetchInterval: 3_000,
  });
}

export function useFindings(target?: string) {
  return useQuery({
    queryKey: ["findings", target ?? "all"],
    queryFn: () =>
      apiGet<{ findings: Finding[]; duplicates: string[][] }>(
        `/api/findings${target ? `?target=${encodeURIComponent(target)}` : ""}`,
      ),
  });
}

export function useFinding(target: string, id: string) {
  return useQuery({
    queryKey: ["finding", target, id],
    queryFn: () => apiGet<{ finding: Finding }>(`/api/findings/${target}/${encodeURIComponent(id)}`).then((r) => r.finding),
    enabled: Boolean(target && id),
  });
}

export function useAssets(target?: string) {
  return useQuery({
    queryKey: ["assets", target ?? "all"],
    queryFn: () =>
      apiGet<{ assets: import("@/lib/engine/assets").ScopedAsset[]; recon: import("@/lib/engine/assets").ReconSnapshot[]; dns: import("@/lib/engine/assets").DnsRecord[] }>(
        `/api/assets${target ? `?target=${encodeURIComponent(target)}` : ""}`,
      ),
  });
}

export function useEndpoints(target?: string) {
  return useQuery({
    queryKey: ["endpoints", target ?? "all"],
    queryFn: () =>
      apiGet<{ endpoints: EndpointRecord[] }>(
        `/api/endpoints${target ? `?target=${encodeURIComponent(target)}` : ""}`,
      ).then((r) => r.endpoints),
  });
}

export function useEvidence(target?: string) {
  return useQuery({
    queryKey: ["evidence", target ?? "all"],
    queryFn: () =>
      apiGet<{ evidence: EvidenceRecord[] }>(
        `/api/evidence${target ? `?target=${encodeURIComponent(target)}` : ""}`,
      ).then((r) => r.evidence),
  });
}

export function useReports(target?: string) {
  return useQuery({
    queryKey: ["reports", target ?? "all"],
    queryFn: () =>
      apiGet<{ reports: ReportFile[] }>(`/api/reports${target ? `?target=${encodeURIComponent(target)}` : ""}`).then(
        (r) => r.reports,
      ),
  });
}

export function useAgents() {
  return useQuery({
    queryKey: ["agents"],
    queryFn: () => apiGet<{ agents: AgentInfo[]; commands: CommandInfo[] }>("/api/agents"),
  });
}

export interface RuntimeModelsResponse {
  runtime: "opencode" | "claude";
  models: string[];
  current?: string;
  installed: boolean;
  defaultRuntime: "opencode" | "claude";
  /** OpenCode only: grouped models.dev catalog (free / Gemini / Codex). */
  catalog?: import("@/lib/engine/agent-runner").ModelCatalogGroups;
}

export function useRuntimeModels(runtime: "opencode" | "claude") {
  return useQuery({
    queryKey: ["runtime-models", runtime],
    queryFn: () => apiGet<RuntimeModelsResponse>(`/api/agents/models?runtime=${runtime}`),
    staleTime: 60_000,
  });
}

export function useTools() {
  return useQuery({
    queryKey: ["tools"],
    queryFn: () => apiGet<{ tools: ToolInfo[] }>("/api/tools").then((r) => r.tools),
  });
}

export function useIntegrations() {
  return useQuery({
    queryKey: ["integrations"],
    queryFn: () => apiGet<{ integrations: Integration[] }>("/api/integrations").then((r) => r.integrations),
  });
}

export function useWordlists() {
  return useQuery({
    queryKey: ["wordlists"],
    queryFn: () => apiGet<{ wordlists: Wordlist[] }>("/api/wordlists").then((r) => r.wordlists),
  });
}

export function useActivity(limit = 200) {
  return useQuery({
    queryKey: ["activity", limit],
    queryFn: () => apiGet<{ activity: ActivityEvent[] }>(`/api/activity?limit=${limit}`).then((r) => r.activity),
    refetchInterval: 8_000,
  });
}

export function useEngineStatus() {
  return useQuery({
    queryKey: ["engine-status"],
    queryFn: () => apiGet<{ status: EngineStatus }>("/api/status").then((r) => r.status),
    refetchInterval: 30_000,
  });
}

export function useSettings() {
  return useQuery({
    queryKey: ["settings"],
    queryFn: () =>
      apiGet<{ config: Record<string, unknown>; environment: Record<string, string>; configPath: string }>(
        "/api/settings",
      ),
  });
}

export function useInvalidate(keys: string[]) {
  const qc = useQueryClient();
  return () => keys.forEach((key) => void qc.invalidateQueries({ queryKey: [key] }));
}

export function useAssessmentAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action }: { id: string; action: "start" | "cancel" | "rerun" | "continue" }) =>
      apiMutate<{ assessment: Assessment }>(`/api/assessments/${id}/action`, "POST", { action }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["assessments"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
      void qc.invalidateQueries({ queryKey: ["activity"] });
    },
  });
}

export function useCreateAssessment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: unknown) => apiMutate<{ assessment: Assessment }>("/api/assessments", "POST", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["assessments"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useUpdateFinding(target: string, id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: unknown) =>
      apiMutate<{ finding: Finding }>(`/api/findings/${target}/${encodeURIComponent(id)}`, "PATCH", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: ["finding", target, id] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useStrategies(target?: string) {
  return useQuery({
    queryKey: ["strategy", target ?? "all"],
    queryFn: () =>
      apiGet<{ strategies: StrategyTarget[] }>(
        `/api/strategy${target ? `?target=${encodeURIComponent(target)}` : ""}`,
      ),
  });
}
