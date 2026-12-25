import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';
import type { UserInfo } from './useAppStore';

export interface NotificationItem {
  id: string;
  type: 'alert' | 'task' | 'system' | 'report';
  title: string;
  content: string;
  read: boolean;
  createdAt: string;
  /** 跳转时携带 ID，例如 /simulation?simulationId=n1 */
  targetUrl?: string;
}

interface NotificationState {
  items: NotificationItem[];
  setItems: (items: NotificationItem[]) => void;
  markAllRead: (ids?: string[]) => void;
  markRead: (id: string) => void;
  unreadCount: () => number;
}

export function filterNotifications(
  items: NotificationItem[],
  preferences?: UserInfo['preferences'],
): NotificationItem[] {
  if (!preferences) return items;
  return items.filter((item) => {
    if (item.type === 'alert') return preferences.notifyAlert;
    if (item.type === 'system') return preferences.notifySystem;
    if (item.type === 'report') return preferences.notifyReport ?? true;
    return preferences.notifyTask;
  });
}

export const useNotificationStore = create<NotificationState>()(
  persist((set, get) => ({
  items: [], // 不再内置 Mock 通知：全部来自真实 API（getNotifications / WS notification_changed）
  setItems: (items) => set({ items }),
  markAllRead: (ids) => set((s) => ({
    items: s.items.map((n) => (!ids || ids.includes(n.id) ? { ...n, read: true } : n)),
  })),
  markRead: (id) => set((s) => ({ items: s.items.map((n) => (n.id === id ? { ...n, read: true } : n)) })),
  unreadCount: () => get().items.filter((n) => !n.read).length,
  }), {
    name: 'ican-notifications',
    storage: createJSONStorage(() => localStorage),
  }),
);
