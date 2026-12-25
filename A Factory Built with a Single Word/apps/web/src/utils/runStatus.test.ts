import { describe, expect, it } from 'vitest';
import { normalizeRunStatus } from '@/utils/runStatus';

describe('normalizeRunStatus（后端 run.status → 前端 SimStatus 统一映射）', () => {
  it('核心状态正确映射（不再把 completed/stopped/error 折叠为 idle）', () => {
    expect(normalizeRunStatus('running')).toBe('running');
    expect(normalizeRunStatus('paused')).toBe('paused');
    expect(normalizeRunStatus('completed')).toBe('completed');
    expect(normalizeRunStatus('stopped')).toBe('stopped');
    expect(normalizeRunStatus('error')).toBe('error');
    expect(normalizeRunStatus('created')).toBe('idle');
  });

  it('大小写与空值容错', () => {
    expect(normalizeRunStatus('COMPLETED')).toBe('completed');
    expect(normalizeRunStatus('Running')).toBe('running');
    expect(normalizeRunStatus(undefined)).toBe('idle');
    expect(normalizeRunStatus(null)).toBe('idle');
    expect(normalizeRunStatus('')).toBe('idle');
  });

  it('未知状态回退 idle（不抛错）', () => {
    expect(normalizeRunStatus('weird_status')).toBe('idle');
  });
});
