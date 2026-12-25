/** 仿真运行状态统一映射：后端 run.status → 前端 SimStatus。 */

export type SimStatus = 'idle' | 'running' | 'paused' | 'completed' | 'stopped' | 'error' | 'injected';

/** 后端 run.status → 前端 SimStatus 统一映射（completed/stopped/error 不再折叠为 idle）。 */
export function normalizeRunStatus(raw: string | undefined | null): SimStatus {
  switch (String(raw ?? '').toLowerCase()) {
    case 'running':
      return 'running';
    case 'paused':
      return 'paused';
    case 'completed':
      return 'completed';
    case 'stopped':
      return 'stopped';
    case 'error':
      return 'error';
    case 'injected':
      return 'injected';
    default:
      return 'idle';
  }
}
