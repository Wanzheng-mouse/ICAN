import { useEffect, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useProjectStore } from '@/stores/useProjectStore';
import { useProjects } from '@/api/modules/projectApi';
import type { ProjectRead } from '@/api/dtos/backend';

/**
 * 解析当前项目 ID — 全平台唯一权威来源。
 * 优先级：URL projectId > Store activeProjectId > 持久化 activeProjectId
 */
export function resolveProjectId(urlProjectId?: string | null): string | null {
  const { activeProjectId } = useProjectStore.getState();
  if (urlProjectId) return urlProjectId;
  return activeProjectId ?? null;
}

/** 同步 URL projectId → Store（URL 优先级最高） */
export function useSyncProjectFromUrl(urlProjectId?: string | null) {
  const setActiveProjectId = useProjectStore((s) => s.setActiveProjectId);
  const hydrateActiveProject = useProjectStore((s) => s.hydrateActiveProject);

  useEffect(() => {
    if (urlProjectId) {
      setActiveProjectId(urlProjectId);
    }
  }, [urlProjectId, setActiveProjectId]);

  useEffect(() => {
    void hydrateActiveProject();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}

/** 读取当前激活项目（含 hydration 状态） */
export function useActiveProject() {
  const activeProject = useProjectStore((s) => s.activeProject);
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const hydrated = useProjectStore((s) => s.hydrated);
  const isProjectLoading = useProjectStore((s) => s.isProjectLoading);
  const projectError = useProjectStore((s) => s.projectError);
  const hydrateActiveProject = useProjectStore((s) => s.hydrateActiveProject);

  // 持久化恢复后自动请求完整项目
  useEffect(() => {
    if (hydrated) return;
    void hydrateActiveProject();
  }, [hydrated, hydrateActiveProject]);

  return { activeProject, activeProjectId, hydrated, isProjectLoading, projectError, hydrateActiveProject };
}

/** 从项目列表解析当前项目对象（列表页用） */
export function useActiveProjectFromList(projects: ProjectRead[]) {
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  return useMemo(
    () => projects.find((p) => p.id === activeProjectId) ?? null,
    [projects, activeProjectId],
  );
}

/** 项目中心下拉数据（排除归档） */
export function useSelectableProjects() {
  const { data: projects = [] } = useProjects();
  const setActiveProject = useProjectStore((s) => s.setActiveProject);
  const activeProjectId = useProjectStore((s) => s.activeProjectId);

  const selectable = useMemo(() => projects.filter((p) => p.status !== 'archived'), [projects]);

  const switchProject = (project: ProjectRead) => {
    setActiveProject(project);
  };

  return { projects: selectable, activeProjectId, switchProject };
}

/** 获取某项目下场景列表（queryKey 按项目隔离，防止跨项目缓存污染） */
export function useProjectScenes(projectId: string | null | undefined) {
  return useQuery({
    queryKey: ['scenes', projectId],
    queryFn: async () => {
      const { getProjectScenes } = await import('@/api/modules/projectApi');
      return getProjectScenes(projectId!);
    },
    enabled: Boolean(projectId),
  });
}
