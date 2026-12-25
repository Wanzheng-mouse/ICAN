import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import type { ProjectRead } from '@/api/dtos/backend';
import { getProjectById } from '@/api/modules/projectApi';

/** 开发模式调试日志（生产环境自动关闭） */
function debugLog(tag: string, ...args: unknown[]) {
  if (import.meta.env.PROD) return;
  // eslint-disable-next-line no-console
  console.log(`[${tag}]`, ...args);
}

interface ProjectState {
  /** 当前激活项目 ID（唯一权威来源） */
  activeProjectId: string | null;
  /** 当前激活项目完整对象 */
  activeProject: ProjectRead | null;
  /** 是否已完成 hydration（从持久化恢复） */
  hydrated: boolean;
  /** 项目加载中 */
  isProjectLoading: boolean;
  /** 项目加载错误 */
  projectError: string | null;

  setActiveProjectId: (id: string | null) => void;
  setActiveProject: (project: ProjectRead) => void;
  clearActiveProject: () => void;
  hydrateActiveProject: () => Promise<ProjectRead | null>;
  setProjectLoading: (loading: boolean) => void;
}

export const useProjectStore = create<ProjectState>()(
  persist(
    (set, get) => ({
      activeProjectId: null,
      activeProject: null,
      hydrated: false,
      isProjectLoading: false,
      projectError: null,

      setActiveProjectId: (id) => set({ activeProjectId: id, activeProject: null, projectError: null }),

      setActiveProject: (project) =>
        set({ activeProjectId: project.id, activeProject: project, hydrated: true, projectError: null }),

      clearActiveProject: () =>
        set({ activeProjectId: null, activeProject: null, hydrated: true, projectError: null }),

      setProjectLoading: (loading) => set({ isProjectLoading: loading }),

      hydrateActiveProject: async () => {
        const { activeProjectId, activeProject } = get();
        debugLog('ProjectContext', 'hydrate start', {
          activeProjectId,
          persistedProjectId: activeProjectId,
        });
        set({ isProjectLoading: true, projectError: null });

        // 已有完整项目对象 → 直接使用
        if (activeProjectId && activeProject?.id === activeProjectId) {
          set({ hydrated: true, isProjectLoading: false });
          return activeProject;
        }

        // 有 ID 但无对象 → 请求后端恢复
        if (activeProjectId) {
          try {
            const project = await getProjectById(activeProjectId);
            debugLog('ProjectContext', 'hydrate ok', { id: project.id, name: project.name });
            // 项目已归档 → 清除激活状态并提示
            if (project.status === 'archived') {
              const archivedMsg = '项目已归档';
              set({ activeProjectId: null, activeProject: null, hydrated: true, isProjectLoading: false, projectError: archivedMsg });
              return null;
            }
            set({ activeProject: project, hydrated: true, isProjectLoading: false });
            return project;
          } catch (error) {
            const msg = error instanceof Error ? error.message : '项目加载失败';
            debugLog('ProjectContext', 'hydrate failed', { msg });
            // 项目不存在/被删除/无权限 → 自动清除
            set({ activeProjectId: null, activeProject: null, hydrated: true, isProjectLoading: false, projectError: msg });
            return null;
          }
        }

        set({ hydrated: true, isProjectLoading: false });
        return null;
      },
    }),
    {
      name: 'one-factory-active-project',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({ activeProjectId: state.activeProjectId }),
    },
  ),
);

/** 项目加载失败时显示的错误提示（业务语义） */
export function projectErrorLabel(error: string | null): string | null {
  if (!error) return null;
  if (/404|不存在|deleted/i.test(error)) return '项目不存在或已被删除';
  if (/403|无权|permission/i.test(error)) return '没有访问该项目的权限';
  if (/409|archived|归档/i.test(error)) return '该项目已归档';
  return '项目加载失败';
}
