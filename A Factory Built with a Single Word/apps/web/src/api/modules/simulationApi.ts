/** 第四阶段仿真运行 API：创建、查询、控制、异常、设备与事件。 */
import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query';
import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';
import type { Agent, SimulationRun } from '@ican/contracts';
import type {
  AnomalyCreate,
  SimulationAgentRead,
  SimulationControl,
  SimulationCreate,
  SimulationRead,
} from '@/api/dtos/backend';
import { simulationReadToRun } from '@/api/mappers/simulationMapper';

function agentReadToAgent(agent: SimulationAgentRead): Agent {
  const latency = Number.parseFloat(agent.responseTime) || 0;
  return {
    id: agent.id,
    name: agent.name,
    role: 'operation',
    status: agent.status === 'running' ? 'running' : agent.status === 'fault' ? 'fault' : 'paused',
    load: agent.load,
    latency,
    successRate: agent.successRate,
    details: [
      { label: '职责', value: agent.role },
      { label: '任务数', value: agent.taskCount },
      { label: '响应时间', value: latency, unit: 'ms' },
    ],
    sparkline: [agent.load, Math.max(0, agent.load - 5), Math.min(100, agent.load + 3)],
  };
}

export async function createSimulation(params: SimulationCreate): Promise<SimulationRead> {
  return request({ url: apiUrl('/simulations'), method: 'POST', data: params });
}

export async function getSimulationDetail(id: string): Promise<SimulationRead> {
  return request({ url: apiUrl(`/simulations/${id}`) });
}

export async function getProjectSimulations(projectId: string): Promise<SimulationRead[]> {
  return request({ url: apiUrl(`/projects/${projectId}/simulations`) });
}

export async function getSimulation(id: string): Promise<SimulationRun> {
  return simulationReadToRun(await getSimulationDetail(id));
}

export async function controlSimulation(
  simulationId: string,
  action: SimulationControl['action'],
): Promise<SimulationRead> {
  return request({
    url: apiUrl(`/simulations/${simulationId}/control`),
    method: 'POST',
    data: { action } as SimulationControl,
  });
}

export async function injectAnomaly(
  simulationId: string,
  type: AnomalyCreate['type'],
  description?: string,
): Promise<SimulationRead> {
  return request({
    url: apiUrl(`/simulations/${simulationId}/anomalies`),
    method: 'POST',
    data: { type, description } as AnomalyCreate,
  });
}

export async function reassignSimulationTask(simulationId: string, taskId: string, robotId?: string, priority?: number): Promise<SimulationRead> {
  return request({
    url: apiUrl(`/simulations/${simulationId}/tasks/${taskId}/reassign`), method: 'POST',
    data: { robot_id: robotId, priority },
  });
}

export async function chargeSimulationRobot(simulationId: string, robotId: string): Promise<SimulationRead> {
  return request({ url: apiUrl(`/simulations/${simulationId}/devices/${robotId}/charge`), method: 'POST' });
}

export async function createSimulationOrder(simulationId: string, kind: 'inbound' | 'outbound', priority = 3): Promise<SimulationRead> {
  return request({ url: apiUrl(`/simulations/${simulationId}/orders`), method: 'POST', data: { kind, priority } });
}

export interface TaskPlanVersionMeta {
  version: number;
  source: string;
  change_summary: string;
  created_at?: string | null;
}

export interface TaskPlanTask {
  id: string;
  order_id: string;
  kind: 'pickup' | 'transport' | 'putaway' | 'receive';
  sku?: string;
  qty?: number;
  weight_kg?: number;
  priority: number;
  dependencies: string[];
  assigned_agv?: string | null;
  agv_required_type?: string;
  time_window: [number, number];
  workcell?: string | null;
  workcell_role?: string | null;
  suggested_route: string[];
}

export interface TaskPlanValidation {
  status: 'valid' | 'warning' | 'invalid' | 'unknown';
  issues: { severity: 'error' | 'warning'; message: string }[];
}

export interface TaskPlanRead {
  id?: string;
  project_id?: string;
  simulation_id: string;
  version: number;
  status: string;
  task_count: number;
  order_count: number;
  resource_summary?: Record<string, number>;
  dependency_summary?: Record<string, unknown>;
  planned_metrics?: Record<string, number>;
  created_at?: string | null;
  tasks?: TaskPlanTask[];
  validation?: TaskPlanValidation;
  explanations?: { task_id: string; agv: string | null; reason: string }[];
  versions?: TaskPlanVersionMeta[];
  note?: string;
}

export async function getTaskPlan(simulationId: string, version?: number): Promise<TaskPlanRead> {
  return request({
    url: apiUrl(`/simulations/${simulationId}/task-plan${version ? `?version=${version}` : ''}`),
  });
}

export async function reviewTaskPlan(simulationId: string): Promise<{ status: string; note?: string }> {
  return request({ url: apiUrl(`/simulations/${simulationId}/task-plan/review`), method: 'POST', data: {} });
}

export async function regenerateTaskPlan(simulationId: string, note?: string): Promise<{ status: string; version: number; note?: string }> {
  return request({ url: apiUrl(`/simulations/${simulationId}/task-plan/regenerate`), method: 'POST', data: { note } });
}

export async function rollbackTaskPlan(simulationId: string, version: number): Promise<{ status: string; version: number; note?: string }> {
  return request({ url: apiUrl(`/simulations/${simulationId}/task-plan/rollback`), method: 'POST', data: { version } });
}

export async function getSimulationAgents(simulationId: string): Promise<Agent[]> {
  const agents: SimulationAgentRead[] = await request({
    url: apiUrl(`/simulations/${simulationId}/agents`),
  });
  return agents.map(agentReadToAgent);
}

export function useCreateSimulation(): UseMutationResult<SimulationRead, Error, SimulationCreate> {
  return useMutation({ mutationFn: createSimulation });
}

export function useSimulationDetail(id?: string | null): UseQueryResult<SimulationRead> {
  return useQuery({
    queryKey: ['simulation', id, 'detail'],
    queryFn: () => getSimulationDetail(id!),
    enabled: Boolean(id),
    refetchOnWindowFocus: false,
  });
}

export function useProjectSimulations(projectId?: string | null): UseQueryResult<SimulationRead[]> {
  return useQuery({
    queryKey: ['project', projectId, 'simulations'],
    queryFn: () => getProjectSimulations(projectId!),
    enabled: Boolean(projectId),
  });
}

export function useSimulationAgents(id?: string | null): UseQueryResult<Agent[]> {
  return useQuery({
    queryKey: ['simulation', id, 'agents'],
    queryFn: () => getSimulationAgents(id!),
    enabled: Boolean(id),
  });
}

export function useSimulationRun(id?: string | null): UseQueryResult<SimulationRun> {
  return useQuery({
    queryKey: ['simulation', id, 'run'],
    queryFn: () => getSimulation(id!),
    enabled: Boolean(id),
  });
}

/** 项目当前激活 Run（运行中/暂停优先，否则最新）—— Evolution/Dashboard/Report 唯一事实链 */
export function useActiveSimulationRun(projectId?: string | null): UseQueryResult<SimulationRead | null> {
  return useQuery({
    queryKey: ['project', projectId, 'active-run'],
    queryFn: async () => {
      const res = await request<SimulationRead | null>({
        url: apiUrl(`/projects/${projectId}/simulation-runs/active`),
      });
      return res ?? null;
    },
    enabled: Boolean(projectId),
    refetchInterval: 15000,
  });
}

/** 运行中诊断快照（EvolutionSnapshot）：MODE 2 Running Snapshot */
export function useCreateRunSnapshot(projectId?: string | null) {
  return useMutation({
    mutationFn: async ({ runId }: { runId: string }) => {
      return request<Record<string, unknown>>({
        url: apiUrl(`/projects/${projectId}/simulation-runs/${runId}/snapshots`),
        method: 'POST',
      });
    },
  });
}

/** SimulationHealthChecker：逐段链路自检（Order→Task→AGV→Workcell→Robot→Cargo→Shipping→Metrics） */
export interface SimulationHealthChainItem {
  chain: string;
  status: 'PASS' | 'WARN' | 'FAIL';
  detail: string;
}

export function useSimulationHealth(simulationId?: string | null) {
  return useQuery({
    queryKey: ['simulation', simulationId, 'health'],
    queryFn: async () => {
      return request<{
        run_id: string;
        run_status: string;
        simulation_time: number;
        chain: SimulationHealthChainItem[];
        entity_consistency: { status: string; issues: string[] };
        metrics_consistency: { status: string; issues: string[] };
        summary: Record<string, unknown>;
      }>({ url: apiUrl(`/simulations/${simulationId}/health`) });
    },
    enabled: Boolean(simulationId),
    refetchInterval: 5000,
  });
}

export function useControlSimulation(): UseMutationResult<
  SimulationRead,
  Error,
  { action: SimulationControl['action']; simulationId: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ action, simulationId }) => controlSimulation(simulationId, action),
    onSuccess: (run) => {
      queryClient.setQueryData(['simulation', run.id, 'detail'], run);
      queryClient.setQueryData(['simulation', run.id, 'run'], simulationReadToRun(run));
      queryClient.invalidateQueries({ queryKey: ['simulation', run.id, 'agents'] });
    },
  });
}

export function useInjectAnomaly(): UseMutationResult<
  SimulationRead,
  Error,
  { type: AnomalyCreate['type']; simulationId: string; description?: string }
> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ type, simulationId, description }) =>
      injectAnomaly(simulationId, type, description),
    onSuccess: (run) => {
      queryClient.setQueryData(['simulation', run.id, 'detail'], run);
      queryClient.invalidateQueries({ queryKey: ['simulation', run.id, 'events'] });
    },
  });
}
