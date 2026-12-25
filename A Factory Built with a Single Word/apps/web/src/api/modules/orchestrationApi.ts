/**
 * 任务编排 API
 */

import { useMutation, useQuery, useQueryClient, type UseMutationResult, type UseQueryResult } from '@tanstack/react-query';
import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';
import type { Agent, Task } from '@ican/contracts';
import type { AgentFlowEdge, AgentFlowNode } from '@/api/modules/orchestrationTypes';

export interface OrchestrationStrategyParams {
  taskAllocation: string;
  priorityRule: string;
  congestionFactor: number;
  retryCount: number;
  chargeThreshold: number;
  timeoutSec: number;
  allocationOptions?: string[];
  priorityRuleOptions?: string[];
}

export interface OrchestrationTaskGoal {
  userRequirement: string;
  parsedResult: {
    coreGoal: string;
    constraints: string[];
    priority: 'high' | 'normal' | 'low';
    expectedFinish: string;
  };
  uploadedFiles: Array<{ name: string; size: string }>;
}

export interface OrchestrationAbnormalBranch {
  key?: string;
  title: string;
  triggerCount?: number;
}

export interface OrchestrationFlowNodeDTO extends AgentFlowNode {
  agentRole?: Agent['role'];
}

export interface OrchestrationRobotDTO {
  id: string;
  name: string;
  state: string;
  battery: number;
  currentTaskId?: string | null;
  type: string;
}

export interface OrchestrationEventDTO {
  source: 'runtime' | 'run' | 'audit' | string;
  category: string;
  timeLabel: string;
  message: string;
}

export interface OrchestrationExecuteResponse {
  status: string;
  started_at: string;
  executed?: boolean;
  error?: string | null;
  decisions?: Array<{ action: string; target: string; reason: string; impact: string[] }>;
  runtime_params_updated?: boolean;
  strategy_applied?: { id: string; version: number; name: string } | null;
}

export async function getOrchestrationAgents(simulationId?: string | null): Promise<Agent[]> {
  return request({ url: apiUrl('/orchestration/agents'), params: simulationId ? { simulation_id: simulationId } : undefined });
}
export async function getOrchestrationQueue(simulationId?: string | null): Promise<Task[]> {
  return request({ url: apiUrl('/orchestration/queue'), params: simulationId ? { simulation_id: simulationId } : undefined });
}
export async function getOrchestrationFlowNodes(simulationId?: string | null): Promise<OrchestrationFlowNodeDTO[]> {
  return request({ url: apiUrl('/orchestration/flow-nodes'), params: simulationId ? { simulation_id: simulationId } : undefined });
}
export async function getOrchestrationFlowEdges(): Promise<AgentFlowEdge[]> {
  return request({ url: apiUrl('/orchestration/flow-edges') });
}
export async function getOrchestrationStrategy(simulationId?: string | null): Promise<OrchestrationStrategyParams> {
  return request({ url: apiUrl('/orchestration/strategy'), params: simulationId ? { simulation_id: simulationId } : undefined });
}
export async function updateOrchestrationStrategy(
  payload: Partial<OrchestrationStrategyParams> & { simulation_id: string },
): Promise<OrchestrationStrategyParams> {
  return request({ url: apiUrl('/orchestration/strategy'), method: 'PUT', data: payload });
}
export async function getOrchestrationGoal(projectId?: string | null): Promise<OrchestrationTaskGoal> {
  return request({ url: apiUrl('/orchestration/goal'), params: projectId ? { project_id: projectId } : undefined });
}
export async function getOrchestrationBranches(simulationId?: string | null): Promise<OrchestrationAbnormalBranch[]> {
  return request({ url: apiUrl('/orchestration/branches'), params: simulationId ? { simulation_id: simulationId } : undefined });
}
export async function getOrchestrationRobots(simulationId?: string | null): Promise<OrchestrationRobotDTO[]> {
  return request({ url: apiUrl('/orchestration/robots'), params: simulationId ? { simulation_id: simulationId } : undefined });
}
export async function getOrchestrationEvents(
  simulationId?: string | null,
  projectId?: string | null,
  limit = 30,
): Promise<OrchestrationEventDTO[]> {
  return request({
    url: apiUrl('/orchestration/events'),
    params: {
      ...(simulationId ? { simulation_id: simulationId } : {}),
      ...(projectId ? { project_id: projectId } : {}),
      limit,
    },
  });
}
export async function executeOrchestration(payload: Record<string, unknown>): Promise<OrchestrationExecuteResponse> {
  return request({ url: apiUrl('/orchestration/execute'), method: 'POST', data: payload });
}

export function useOrchestrationAgents(simulationId?: string | null, refetchMs?: number | false): UseQueryResult<Agent[]> {
  return useQuery({
    queryKey: ['orch', 'agents', simulationId],
    queryFn: () => getOrchestrationAgents(simulationId),
    refetchInterval: refetchMs ?? false,
  });
}
export function useOrchestrationQueue(simulationId?: string | null, refetchMs?: number | false): UseQueryResult<Task[]> {
  return useQuery({
    queryKey: ['orch', 'queue', simulationId],
    queryFn: () => getOrchestrationQueue(simulationId),
    refetchInterval: refetchMs ?? false,
  });
}
export function useOrchestrationFlowNodes(
  simulationId?: string | null,
  refetchMs?: number | false,
): UseQueryResult<OrchestrationFlowNodeDTO[]> {
  return useQuery({
    queryKey: ['orch', 'nodes', simulationId],
    queryFn: () => getOrchestrationFlowNodes(simulationId),
    refetchInterval: refetchMs ?? false,
  });
}
export function useOrchestrationFlowEdges(): UseQueryResult<AgentFlowEdge[]> {
  return useQuery({ queryKey: ['orch', 'edges'], queryFn: getOrchestrationFlowEdges });
}
export function useOrchestrationStrategy(simulationId?: string | null): UseQueryResult<OrchestrationStrategyParams> {
  return useQuery({ queryKey: ['orch', 'strategy', simulationId], queryFn: () => getOrchestrationStrategy(simulationId) });
}
export function useUpdateOrchestrationStrategy(): UseMutationResult<
  OrchestrationStrategyParams,
  Error,
  Partial<OrchestrationStrategyParams> & { simulation_id: string }
> {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: updateOrchestrationStrategy,
    onSuccess: (data, variables) => {
      qc.setQueryData(['orch', 'strategy', variables.simulation_id], data);
      qc.invalidateQueries({ queryKey: ['orch', 'events'] });
    },
  });
}
export function useOrchestrationGoal(projectId?: string | null): UseQueryResult<OrchestrationTaskGoal> {
  return useQuery({ queryKey: ['orch', 'goal', projectId], queryFn: () => getOrchestrationGoal(projectId) });
}
export function useOrchestrationBranches(
  simulationId?: string | null,
  refetchMs?: number | false,
): UseQueryResult<OrchestrationAbnormalBranch[]> {
  return useQuery({
    queryKey: ['orch', 'branches', simulationId],
    queryFn: () => getOrchestrationBranches(simulationId),
    refetchInterval: refetchMs ?? false,
  });
}
export function useOrchestrationRobots(
  simulationId?: string | null,
  refetchMs?: number | false,
): UseQueryResult<OrchestrationRobotDTO[]> {
  return useQuery({
    queryKey: ['orch', 'robots', simulationId],
    queryFn: () => getOrchestrationRobots(simulationId),
    enabled: Boolean(simulationId),
    refetchInterval: refetchMs ?? false,
  });
}
export function useOrchestrationEvents(
  simulationId?: string | null,
  projectId?: string | null,
  refetchMs?: number | false,
): UseQueryResult<OrchestrationEventDTO[]> {
  return useQuery({
    queryKey: ['orch', 'events', simulationId, projectId],
    queryFn: () => getOrchestrationEvents(simulationId, projectId),
    refetchInterval: refetchMs ?? false,
  });
}
export function useExecuteOrchestration(): UseMutationResult<
  OrchestrationExecuteResponse,
  Error,
  Record<string, unknown>
> {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: executeOrchestration,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['orch'] });
    },
  });
}
