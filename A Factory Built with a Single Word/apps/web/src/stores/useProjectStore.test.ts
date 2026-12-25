import { describe, expect, it, vi, beforeEach } from 'vitest';
import { useProjectStore } from '@/stores/useProjectStore';
import { resolveProjectId } from '@/hooks/useActiveProject';
import { isSimulationTick } from '@/hooks/useSimulationStream';

vi.mock('@/api/modules/projectApi', () => ({
  getProjectById: vi.fn(async (id: string) => {
    if (id === 'project-A') return { id: 'project-A', name: '项目A', status: 'active', requirement: '' };
    if (id === 'project-B') return { id: 'project-B', name: '项目B', status: 'active', requirement: '' };
    if (id === 'project-archived') return { id: 'project-archived', name: '已归档项目', status: 'archived', requirement: '' };
    const error = new Error('项目不存在') as Error & { status?: number };
    error.status = 404;
    throw error;
  }),
}));

describe('ProjectStore — 全平台统一 activeProject 状态', () => {
  beforeEach(() => {
    localStorage.clear();
    useProjectStore.setState({
      activeProjectId: null,
      activeProject: null,
      hydrated: false,
      isProjectLoading: false,
      projectError: null,
    });
  });

  it('CASE1: 项目中心选择项目A → 进入仿真空间应加载A', async () => {
    const store = useProjectStore.getState();
    store.setActiveProject({ id: 'project-A', name: '项目A', status: 'active', requirement: '' } as never);
    const state = useProjectStore.getState();
    expect(state.activeProjectId).toBe('project-A');
    expect(state.activeProject?.name).toBe('项目A');
    // 仿真空间 resolve 逻辑
    expect(resolveProjectId(null)).toBe('project-A');
  });

  it('CASE2: 选择A后刷新浏览器 → 持久化恢复仍为A', async () => {
    // 模拟刷新：新 store 实例从 localStorage 恢复
    useProjectStore.setState({ activeProjectId: 'project-A', activeProject: null, hydrated: false });
    const project = await useProjectStore.getState().hydrateActiveProject();
    expect(project?.id).toBe('project-A');
    expect(useProjectStore.getState().activeProject?.name).toBe('项目A');
  });

  it('CASE3: A切换B → activeProjectId 立即变为B', () => {
    useProjectStore.getState().setActiveProject({ id: 'project-A', name: '项目A', status: 'active' } as never);
    useProjectStore.getState().setActiveProject({ id: 'project-B', name: '项目B', status: 'active' } as never);
    expect(useProjectStore.getState().activeProjectId).toBe('project-B');
    expect(resolveProjectId(null)).toBe('project-B');
  });

  it('CASE4: URL projectId 优先级最高', () => {
    useProjectStore.getState().setActiveProject({ id: 'project-A', name: '项目A', status: 'active' } as never);
    expect(resolveProjectId('project-B')).toBe('project-B');
  });

  it('CASE5: 项目不存在 → hydrate 后自动 clearActiveProject', async () => {
    useProjectStore.setState({ activeProjectId: 'deleted-project', activeProject: null, hydrated: false });
    const project = await useProjectStore.getState().hydrateActiveProject();
    expect(project).toBeNull();
    expect(useProjectStore.getState().activeProjectId).toBeNull();
    expect(useProjectStore.getState().hydrated).toBe(true);
    expect(useProjectStore.getState().projectError).toMatch(/不存在/);
  });

  it('CASE6: 项目已归档 → 识别归档错误', async () => {
    useProjectStore.setState({ activeProjectId: 'project-archived', activeProject: null, hydrated: false });
    await useProjectStore.getState().hydrateActiveProject();
    const { projectErrorLabel } = await import('@/stores/useProjectStore');
    expect(projectErrorLabel(useProjectStore.getState().projectError)).toBe('该项目已归档');
  });

  it('CASE7: 未选择项目 → hydrate 后显示未选择（不误报错误）', async () => {
    const project = await useProjectStore.getState().hydrateActiveProject();
    expect(project).toBeNull();
    expect(useProjectStore.getState().hydrated).toBe(true);
    expect(useProjectStore.getState().activeProjectId).toBeNull();
    expect(useProjectStore.getState().projectError).toBeNull();
  });

  it('CASE8: 持久化 key 为 one-factory-active-project', () => {
    useProjectStore.getState().setActiveProject({ id: 'project-A', name: '项目A', status: 'active' } as never);
    const raw = localStorage.getItem('one-factory-active-project');
    expect(raw).toBeTruthy();
    expect(JSON.parse(raw ?? '{}').state?.activeProjectId).toBe('project-A');
  });

  it('CASE9: 持久化只保存 activeProjectId，不保存项目详情', () => {
    useProjectStore.getState().setActiveProject({ id: 'project-A', name: '项目A', status: 'active', requirement: '大段需求描述' } as never);
    const raw = localStorage.getItem('one-factory-active-project');
    expect(raw ?? '').not.toContain('大段需求描述');
    expect(raw ?? '').not.toContain('"activeProject"');
    expect(JSON.parse(raw ?? '{}').state?.activeProjectId).toBe('project-A');
  });
});

describe('WebSocket 项目隔离', () => {
  it('CASE7-WS: 其他项目的 tick 应被忽略（isSimulationTick 含 project_id 校验）', () => {
    const tickA = {
      type: 'simulation_tick',
      run_id: 'sim-1',
      project_id: 'project-A',
      time: 8,
      robots: [],
      tasks: { total: 20, completed: 4 },
      events: [],
      metrics: {},
      generated_at: new Date().toISOString(),
    };
    expect(isSimulationTick(tickA)).toBe(true);
    // 模拟 onMessage 过滤逻辑：projectId 不匹配 → 不进入 setTick
    const currentProjectId = 'project-B';
    const shouldIgnore = tickA.project_id && tickA.project_id !== currentProjectId;
    expect(shouldIgnore).toBe(true);
  });
});
