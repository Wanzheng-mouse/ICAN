import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { request } from '@/api/client';
import { WsClient } from '@/api/ws';
import { apiPrefix, apiUrl } from '@/utils/apiUrl';
import { type NotificationItem } from '@/stores/useNotificationStore';
import { useAppStore } from '@/stores/useAppStore';

interface RawNotificationItem {
  id: string;
  type: 'alert' | 'task' | 'system' | 'report';
  title: string;
  content: string;
  read: boolean;
  createdAt?: string;
  created_at?: string;
  targetUrl?: string | null;
  target_url?: string | null;
}

function mapNotification(item: RawNotificationItem): NotificationItem {
  return {
    id: item.id,
    type: item.type,
    title: item.title,
    content: item.content,
    read: Boolean(item.read),
    createdAt: item.createdAt ?? item.created_at ?? '',
    targetUrl: item.targetUrl ?? item.target_url ?? undefined,
  };
}

export async function getNotifications(): Promise<NotificationItem[]> {
  const rows = await request<RawNotificationItem[]>({ url: apiUrl('/notifications') });
  return Array.isArray(rows) ? rows.map(mapNotification) : [];
}

export async function markNotificationRead(id: string): Promise<void> {
  await request({ url: apiUrl(`/notifications/${id}/read`), method: 'PATCH' });
}

export async function markAllNotificationsRead(): Promise<void> {
  await request({ url: apiUrl('/notifications/read-all'), method: 'POST' });
}

export function useNotifications() {
  const token = useAppStore((state) => state.token);
  return useQuery({
    queryKey: ['notifications'],
    queryFn: getNotifications,
    staleTime: 15_000,
    enabled: Boolean(token),
  });
}

export function useMarkNotificationRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: markNotificationRead,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  });
}

export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: markAllNotificationsRead,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  });
}

function resolveNotificationWsUrl(token: string): string {
  const configured = String(import.meta.env.VITE_WS_URL || '').replace(/\/$/, '');
  const suffix = `?token=${encodeURIComponent(token)}`;
  if (configured) return `${configured}${apiPrefix}/notifications/stream${suffix}`;
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}${apiPrefix}/notifications/stream${suffix}`;
}

export function useNotificationStream(): void {
  const token = useAppStore((state) => state.token);
  const queryClient = useQueryClient();
  useEffect(() => {
    if (!token) return;
    const client = new WsClient({
      url: resolveNotificationWsUrl(token),
      reconnectInterval: 2_000,
      heartbeatInterval: 60_000,
      onMessage: (payload) => {
        if ((payload as { type?: string })?.type === 'notification_changed') {
          void queryClient.invalidateQueries({ queryKey: ['notifications'] });
        }
      },
    });
    client.connect();
    return () => client.close();
  }, [queryClient, token]);
}
