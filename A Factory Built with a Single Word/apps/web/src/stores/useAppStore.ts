import { create } from 'zustand';
import { persist, createJSONStorage, type StateStorage } from 'zustand/middleware';

const APP_STORE_KEY = 'ican-app';

const dualAuthStorage: StateStorage = {
  getItem: (name) => {
    const localRaw = localStorage.getItem(name);
    if (localRaw) {
      try {
        const parsed = JSON.parse(localRaw) as { state?: { token?: string | null; remember?: boolean } };
        if (parsed?.state?.remember && parsed?.state?.token) {
          return localRaw;
        }
      } catch {
        // ignore corrupted local storage payload
      }
    }
    const sessionRaw = sessionStorage.getItem(name);
    if (sessionRaw) return sessionRaw;
    return localRaw;
  },
  setItem: (name, value) => {
    try {
      const parsed = JSON.parse(value) as { state?: { remember?: boolean; token?: string | null } };
      const remember = Boolean(parsed?.state?.remember);
      const hasToken = Boolean(parsed?.state?.token);
      if (hasToken && remember) {
        localStorage.setItem(name, value);
        sessionStorage.removeItem(name);
      } else if (hasToken && !remember) {
        sessionStorage.setItem(name, value);
        // localStorage 只保留用户偏好字典，避免明文 token 跨进程残留
        const stateObj = (parsed as { state?: Record<string, unknown> }).state ?? {};
        const prefsOnly = JSON.stringify({
          ...parsed,
          state: {
            remember: false,
            user: null,
            token: null,
            preferencesByUserId: stateObj.preferencesByUserId ?? {},
          },
        });
        localStorage.setItem(name, prefsOnly);
      } else {
        sessionStorage.removeItem(name);
        localStorage.setItem(name, value);
      }
    } catch {
      localStorage.setItem(name, value);
    }
  },
  removeItem: (name) => {
    localStorage.removeItem(name);
    sessionStorage.removeItem(name);
  },
};

export interface UserInfo {
  id: string;
  name: string;
  email: string;
  department: string;
  company?: string;
  occupation?: string;
  last_login_at?: string;
  profile_updated_at?: string;
  avatar: string;
  role: 'admin' | 'operator' | 'viewer';
  preferences?: {
    theme: 'light' | 'dark' | 'system';
    defaultPage: string;
    demoMode: boolean;
    notifyAlert: boolean;
    notifyTask: boolean;
    notifySystem: boolean;
    notifyReport?: boolean;
  };
}

interface AppState {
  user: UserInfo | null;
  token: string | null;
  remember: boolean;              // true=localStorage(跨进程) false=browser-close 丢失
  preferencesByUserId: Record<string, NonNullable<UserInfo['preferences']>>;
  currentProjectId: string | null;
  currentScenarioId: string | null;
  currentSimulationId: string | null;
  currentEvolutionId: string | null;
  simulationConnectionState: 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'error';

  login: (user: UserInfo, token: string, remember?: boolean) => void;
  logout: () => void;
  setUser: (u: UserInfo) => void;

  setProjectContext: (ctx: { projectId?: string; scenarioId?: string; simulationId?: string; evolutionId?: string }) => void;
  clearProjectContext: () => void;
  setSimulationConnectionState: (state: 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'error') => void;
  updatePreferences: (p: Partial<NonNullable<UserInfo['preferences']>>) => void;
}

const defaultPreferences = {
  theme: 'light' as const,
  defaultPage: '/',
  demoMode: false,
  notifyAlert: true,
  notifyTask: true,
  notifySystem: true,
  notifyReport: true,
};

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      user: null,
      token: null,
      remember: false,
      preferencesByUserId: {},
      currentProjectId: null,
      currentScenarioId: null,
      currentSimulationId: null,
      currentEvolutionId: null,
      simulationConnectionState: 'idle',

      login: (user, token, remember = false) =>
        set((state) => {
          const preferences = {
            ...defaultPreferences,
            ...state.preferencesByUserId[user.id],
            ...user.preferences,
          };
          return {
            user: { ...user, preferences },
            token,
            remember,
            preferencesByUserId: { ...state.preferencesByUserId, [user.id]: preferences },
          };
        }),

      logout: () => {
        sessionStorage.removeItem(APP_STORE_KEY);
        set({
          user: null,
          token: null,
          remember: false,
          currentProjectId: null,
          currentScenarioId: null,
          currentSimulationId: null,
          currentEvolutionId: null,
        });
      },

      setUser: (u) => set({ user: u }),

      setProjectContext: (ctx) =>
        set((s) => {
          // 项目切换 → 清空旧项目残留的 scenario/simulation/evolution（防跨项目错配）
          const projectChanged =
            ctx.projectId !== undefined && ctx.projectId !== s.currentProjectId;
          return {
            currentProjectId: ctx.projectId ?? s.currentProjectId,
            currentScenarioId: projectChanged
              ? (ctx.scenarioId ?? null)
              : (ctx.scenarioId ?? s.currentScenarioId),
            currentSimulationId: projectChanged
              ? (ctx.simulationId ?? null)
              : (ctx.simulationId ?? s.currentSimulationId),
            currentEvolutionId: projectChanged
              ? (ctx.evolutionId ?? null)
              : (ctx.evolutionId ?? s.currentEvolutionId),
          };
        }),

      clearProjectContext: () =>
        set({
          currentProjectId: null,
          currentScenarioId: null,
          currentSimulationId: null,
          currentEvolutionId: null,
        }),

      setSimulationConnectionState: (state) => set({ simulationConnectionState: state }),

      updatePreferences: (p) =>
        set((s) => {
          if (!s.user) return { user: null };
          const preferences = { ...defaultPreferences, ...s.user.preferences, ...p };
          return {
            user: { ...s.user, preferences },
            preferencesByUserId: { ...s.preferencesByUserId, [s.user.id]: preferences },
          };
        }),
    }),
    {
      name: APP_STORE_KEY,
      version: 2,
      migrate: (persistedState, version) => {
        const state = (persistedState ?? {}) as Partial<AppState>;
        if (version < 2) {
          return { ...state, user: null, token: null, remember: false } as AppState;
        }
        return state as AppState;
      },
      storage: createJSONStorage(() => dualAuthStorage),
      // remember=true → localStorage 跨进程保留；remember=false → sessionStorage 刷新保留、关闭标签页清除
      partialize: (state) => ({
        user: state.user,
        token: state.token,
        remember: state.remember,
        preferencesByUserId: state.preferencesByUserId,
        currentProjectId: state.currentProjectId,
        currentScenarioId: state.currentScenarioId,
        currentSimulationId: state.currentSimulationId,
        currentEvolutionId: state.currentEvolutionId,
      }),
    },
  ),
);
