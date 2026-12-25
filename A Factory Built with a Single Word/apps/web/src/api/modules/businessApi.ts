import { useMutation, useQuery, useQueryClient, type UseMutationResult, type UseQueryResult } from '@tanstack/react-query';
import { request } from '@/api/client';
import { apiUrl } from '@/utils/apiUrl';

// ============================================================
// Order 业务实体 API（项目级，跨仿真 Run 持久化）
// ============================================================

export interface OrderItemDTO {
  id?: string;
  sku: string;
  quantity: number;
  weight: number;
  package_type: string;
  source_location: string;
  destination: string;
}

export interface OrderDTO {
  id: string;
  project_id: string;
  scene_id?: string | null;
  order_no: string;
  type: 'inbound' | 'outbound';
  priority: number;
  status: string;
  current_stage: string;
  sku: string;
  quantity: number;
  package_type: string;
  weight: number;
  source_location: string;
  destination: string;
  deadline?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  completed_at?: string | null;
  items: OrderItemDTO[];
}

export interface OrderListResponse {
  items: OrderDTO[];
  total: number;
  page: number;
  page_size: number;
}

export interface OrderCreateInput {
  type: 'inbound' | 'outbound';
  priority?: number;
  items?: Array<Partial<OrderItemDTO>>;
  deadline?: string | null;
  source_location?: string;
  destination?: string;
}

// ---- 查询 ----

export function useProjectOrders(
  projectId: string | null | undefined,
  filters?: { page?: number; pageSize?: number; status?: string; type?: string; search?: string },
): UseQueryResult<OrderListResponse> {
  return useQuery({
    queryKey: ['orders', projectId, filters],
    queryFn: async () => {
      const params = new URLSearchParams();
      params.set('page', String(filters?.page ?? 1));
      params.set('page_size', String(filters?.pageSize ?? 20));
      if (filters?.status) params.set('status', filters.status);
      if (filters?.type) params.set('type', filters.type);
      if (filters?.search) params.set('search', filters.search);
      return request<OrderListResponse>({ url: apiUrl(`/projects/${projectId}/orders?${params.toString()}`) });
    },
    enabled: Boolean(projectId),
  });
}

export function useProjectOrder(projectId: string | null | undefined, orderId: string | null | undefined): UseQueryResult<OrderDTO> {
  return useQuery({
    queryKey: ['orders', projectId, orderId],
    queryFn: () => request<OrderDTO>({ url: apiUrl(`/projects/${projectId}/orders/${orderId}`) }),
    enabled: Boolean(projectId && orderId),
  });
}

// ---- Mutations ----

export function useCreateOrder(projectId: string | null | undefined): UseMutationResult<OrderDTO, Error, OrderCreateInput> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input) => request({ url: apiUrl(`/projects/${projectId}/orders`), method: 'POST', data: input }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orders', projectId] });
    },
  });
}

export function useUpdateOrder(projectId: string | null | undefined): UseMutationResult<OrderDTO, Error, { orderId: string; changes: Partial<Pick<OrderDTO, 'priority' | 'status'>> }> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ orderId, changes }) => request({ url: apiUrl(`/projects/${projectId}/orders/${orderId}`), method: 'PUT', data: changes }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orders', projectId] });
    },
  });
}

export function useCancelOrder(projectId: string | null | undefined): UseMutationResult<OrderDTO, Error, string> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (orderId) => request({ url: apiUrl(`/projects/${projectId}/orders/${orderId}/cancel`), method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orders', projectId] });
    },
  });
}

export function useDeleteOrder(projectId: string | null | undefined): UseMutationResult<{ ok: boolean }, Error, string> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (orderId) => request({ url: apiUrl(`/projects/${projectId}/orders/${orderId}`), method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['orders', projectId] });
    },
  });
}

// ============================================================
// Alert 业务实体 API
// ============================================================

export interface AlertDTO {
  id: string;
  project_id: string;
  run_id?: string | null;
  alert_type: string;
  level: string;
  status: 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED' | 'IGNORED';
  source_type: string;
  source_id?: string | null;
  message: string;
  payload: Record<string, unknown>;
  created_at?: string | null;
  updated_at?: string | null;
  resolved_at?: string | null;
}

export interface AlertListResponse {
  items: AlertDTO[];
  total: number;
  page: number;
  page_size: number;
}

export function useProjectAlerts(
  projectId: string | null | undefined,
  filters?: { page?: number; pageSize?: number; status?: string; level?: string; alertType?: string },
): UseQueryResult<AlertListResponse> {
  return useQuery({
    queryKey: ['alerts', projectId, filters],
    queryFn: async () => {
      const params = new URLSearchParams();
      params.set('page', String(filters?.page ?? 1));
      params.set('page_size', String(filters?.pageSize ?? 20));
      if (filters?.status) params.set('status', filters.status);
      if (filters?.level) params.set('level', filters.level);
      if (filters?.alertType) params.set('alert_type', filters.alertType);
      return request<AlertListResponse>({ url: apiUrl(`/projects/${projectId}/alerts?${params.toString()}`) });
    },
    enabled: Boolean(projectId),
  });
}

export function useAlertAction(projectId: string | null | undefined): UseMutationResult<AlertDTO, Error, { alertId: string; action: 'ack' | 'resolve' | 'ignore' }> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ alertId, action }) => request({ url: apiUrl(`/projects/${projectId}/alerts/${alertId}`), method: 'POST', data: { action } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts', projectId] });
    },
  });
}

// ============================================================
// Metrics summary
// ============================================================

export interface MetricsSummaryDTO {
  orders_total: number;
  orders_completed: number;
  order_completion_rate: number;
  alerts_open: number;
  completion_rate: number;
  throughput_per_hour: number;
  device_utilization: number;
  agv_idle_rate: number;
  average_battery: number;
  arm_utilization_rate: number;
  energy: number;
  congestion_count: number;
  deadlock_count: number;
  collision_avoided: number;
  latest_run_id?: string | null;
  latest_run_status?: string | null;
}

export function useProjectMetricsSummary(projectId: string | null | undefined): UseQueryResult<MetricsSummaryDTO> {
  return useQuery({
    queryKey: ['metrics', projectId, 'summary'],
    queryFn: () => request<MetricsSummaryDTO>({ url: apiUrl(`/projects/${projectId}/metrics/summary`) }),
    enabled: Boolean(projectId),
    refetchInterval: 10000,
  });
}
