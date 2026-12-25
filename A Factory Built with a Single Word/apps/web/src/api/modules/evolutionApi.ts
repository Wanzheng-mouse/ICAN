import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { UseQueryResult } from '@tanstack/react-query';
import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';

export interface EvolutionExperimentDTO {
  id: string;
  project_id: string;
  scenario_id: string;
  baseline_run_id: string;
  baseline_strategy_id?: string | null;
  status: string;
  optimizer: string;
  mode: string;
  population_size: number;
  generations: number;
  current_generation: number;
  seeds: number;
  objectives: Array<Record<string, unknown>>;
  constraints: Array<Record<string, unknown>>;
  variables: string[];
  fixed_variables: Record<string, unknown>;
  intent_text: string;
  diagnosis: Array<{
    id: string; type: string; label: string; severity: string;
    metric: string; value: number; baseline: number; impact: string;
    recommended_variables: string[];
  }>;
  baseline_snapshot: { metrics?: Record<string, number>; agent_metrics?: Record<string, unknown> };
  ai_summary: string;
  candidate_count: number;
  valid_count: number;
  selected_candidate?: { id: string; parameters: Record<string, number>; metrics: Record<string, number> } | null;
  created_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface EvolutionCandidateDTO {
  id: string;
  generation: number;
  parameters: Record<string, number>;
  status: string;
  metrics: Record<string, number>;
  fitness: Record<string, number>;
  constraint_violations: string[];
  pareto_rank?: number | null;
  crowding_distance?: number | null;
  reason: string;
}

/** 创建进化实验（baseline → 快照 → 诊断 → 默认目标/约束/变量） */
export function useCreateEvolutionExperiment(projectId?: string | null) {
  return useMutation({
    mutationFn: async (payload: Record<string, unknown>) => {
      return request<EvolutionExperimentDTO>({
        url: apiUrl(`/projects/${projectId}/evolutions`),
        method: 'POST',
        data: payload,
      });
    },
  });
}

/** 实验详情（轮询进度） */
export function useEvolutionExperiment(experimentId?: string | null, refetchMs?: number): UseQueryResult<EvolutionExperimentDTO> {
  return useQuery({
    queryKey: ['evolution', experimentId],
    queryFn: async () => request<EvolutionExperimentDTO>({ url: apiUrl(`/evolution-experiments/${experimentId}`) }),
    enabled: Boolean(experimentId),
    refetchInterval: refetchMs ?? 4000,
  });
}

/** 实验历史 */
export function useProjectEvolutions(projectId?: string | null): UseQueryResult<Array<Record<string, unknown>>> {
  return useQuery({
    queryKey: ['evolutions', projectId],
    queryFn: async () => request<Array<Record<string, unknown>>>({ url: apiUrl(`/projects/${projectId}/evolutions`) }),
    enabled: Boolean(projectId),
  });
}

export function useStartEvolution(experimentId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => request<EvolutionExperimentDTO>({ url: apiUrl(`/evolutions/${experimentId}/start`), method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evolution', experimentId] }),
  });
}

export function usePauseEvolution(experimentId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => request<{ status: string }>({ url: apiUrl(`/evolutions/${experimentId}/pause`), method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evolution', experimentId] }),
  });
}

export function useResumeEvolution(experimentId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => request<EvolutionExperimentDTO>({ url: apiUrl(`/evolutions/${experimentId}/resume`), method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evolution', experimentId] }),
  });
}

export function useCancelEvolution(experimentId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => request<{ status: string }>({ url: apiUrl(`/evolutions/${experimentId}/cancel`), method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evolution', experimentId] }),
  });
}

export function useEvolutionCandidates(experimentId?: string | null): UseQueryResult<EvolutionCandidateDTO[]> {
  return useQuery({
    queryKey: ['evolution', experimentId, 'candidates'],
    queryFn: async () => request<EvolutionCandidateDTO[]>({ url: apiUrl(`/evolutions/${experimentId}/candidates`) }),
    enabled: Boolean(experimentId),
    refetchInterval: 4000,
  });
}

export function useEvolutionPareto(experimentId?: string | null) {
  return useQuery({
    queryKey: ['evolution', experimentId, 'pareto'],
    queryFn: async () =>
      request<{ front: Array<Record<string, number | null>>; objectives: unknown[] }>({
        url: apiUrl(`/evolutions/${experimentId}/pareto`),
      }),
    enabled: Boolean(experimentId),
    refetchInterval: 4000,
  });
}

export function useParseIntent(experimentId?: string | null) {
  return useMutation({
    mutationFn: async (text: string) =>
      request<Record<string, unknown>>({
        url: apiUrl(`/evolutions/${experimentId}/ai/parse-intent`),
        method: 'POST',
        data: { text },
      }),
  });
}

export function useAIExplain(experimentId?: string | null) {
  return useMutation({
    mutationFn: async (candidateId: string) =>
      request<Record<string, unknown>>({
        url: apiUrl(`/evolutions/${experimentId}/ai/explain/${candidateId}`),
        method: 'POST',
      }),
  });
}

export function useRecommend(experimentId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      request<{ recommendations: Array<Record<string, unknown>>; note?: string }>({
        url: apiUrl(`/evolutions/${experimentId}/recommend`),
        method: 'POST',
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['evolution', experimentId] }),
  });
}

export function useApplyCandidate(experimentId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ candidateId, name }: { candidateId: string; name?: string }) =>
      request<{ strategy_version: Record<string, unknown> }>({
        url: apiUrl(`/evolutions/${experimentId}/apply/${candidateId}`),
        method: 'POST',
        data: { name: name ?? '进化方案' },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['evolution', experimentId] });
    },
  });
}

/** 策略版本列表（策略树） */
export function useProjectStrategies(projectId?: string | null): UseQueryResult<Array<Record<string, unknown>>> {
  return useQuery({
    queryKey: ['strategies', projectId],
    queryFn: async () => request<Array<Record<string, unknown>>>({ url: apiUrl(`/projects/${projectId}/strategies`) }),
    enabled: Boolean(projectId),
  });
}

export function useActivateStrategy(projectId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (versionId: string) =>
      request<{ id: string; status: string; version: number }>({
        url: apiUrl(`/projects/${projectId}/strategies/${versionId}/activate`),
        method: 'POST',
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['strategies', projectId] }),
  });
}

export function useRollbackStrategy(projectId?: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (versionId: string) =>
      request<{ id: string; status: string; version: number }>({
        url: apiUrl(`/projects/${projectId}/strategies/${versionId}/rollback`),
        method: 'POST',
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['strategies', projectId] }),
  });
}
