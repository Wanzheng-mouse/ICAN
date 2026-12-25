import { Tag, Tooltip } from 'antd';
import {
  ApiOutlined,
  CompassOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
  DatabaseOutlined,
  ThunderboltFilled,
} from '@ant-design/icons';

export interface AgentInfo {
  id: string;
  name: string;
  icon: 'wms' | 'dispatch' | 'nav' | 'ops' | 'energy' | 'safety';
  status: 'running' | 'idle' | 'warning' | 'error';
  task: string;
  metrics: Array<{ label: string; value: string }>;
}

const ICON_MAP = {
  wms: <DatabaseOutlined />,
  dispatch: <ApiOutlined />,
  nav: <CompassOutlined />,
  ops: <ThunderboltOutlined />,
  energy: <ThunderboltFilled />,
  safety: <SafetyCertificateOutlined />,
};

const STATUS_MAP = {
  running: { label: '运行中', color: '#34d399', text: '#86efac' },
  idle: { label: '待命', color: '#94a3b8', text: '#cbd5e1' },
  warning: { label: '告警', color: '#fbbf24', text: '#fcd34d' },
  error: { label: '异常', color: '#fb7185', text: '#fda4af' },
};

/**
 * 六智能体（仓储/调度/导航/操作/能源/安全）：
 * 所有指标来自 Simulation Engine 真实数据（tick.metrics / traffic / arm_metrics），
 * 禁止写死成功率、任务数、响应时间。
 */
// eslint-disable-next-line react-refresh/only-export-components -- pure snapshot mapper shared with the simulation page
export function buildAgentsFromTick(
  metrics: Record<string, number>,
  traffic?: Record<string, number>,
  armMetrics?: Array<{ id: string; task_count: number; success_count: number; success_rate: number; utilization: number }>,
  ordersTotal?: number,
): AgentInfo[] {
  const completedOrders = Math.round(metrics.orders_completed ?? (metrics.order_completion_rate ?? 0) * (ordersTotal ?? 0));
  const releasedOrders = Math.round(metrics.orders_released ?? ordersTotal ?? 0);
  const throughput = Math.round(metrics.item_throughput_per_hour ?? metrics.throughput_per_hour ?? 0);
  const armUtil = Math.round((metrics.arm_utilization_rate ?? 0) * 100);
  const armSuccess = (metrics.arm_completed_actions ?? 0) > 0
    ? Math.round(((metrics.arm_completed_actions ?? 0) - (metrics.arm_failure_count ?? 0)) / metrics.arm_completed_actions * 100)
    : 100;
  const nodeConflicts = Math.round(traffic?.node_conflict_prevented ?? 0);
  const deadlocks = Math.round(traffic?.deadlock_count ?? 0);
  const emergencyStops = Math.round(traffic?.emergency_stop_count ?? 0);

  return [
    {
      id: 'agent-wms',
      name: '仓储智能体',
      icon: 'wms',
      status: 'running',
      task: '订单 · 库存 · 库位',
      metrics: [
        { label: '订单完成', value: `${completedOrders}/${releasedOrders}` },
        { label: '吞吐量', value: `${throughput} 件/h` },
      ],
    },
    {
      id: 'agent-dispatch',
      name: '调度智能体',
      icon: 'dispatch',
      status: 'running',
      task: '任务拆解 · 设备分配',
      metrics: [
        { label: '活动任务', value: `${Math.round(metrics.active_tasks ?? 0)}` },
        { label: '完成率', value: `${Math.round((metrics.completion_rate ?? 0) * 100)}%` },
      ],
    },
    {
      id: 'agent-nav',
      name: '导航智能体',
      icon: 'nav',
      status: 'running',
      task: '路径规划 · 交通预约',
      metrics: [
        { label: '冲突避免', value: `${nodeConflicts}` },
        { label: '重规划', value: `${Math.round(traffic?.replanning_count ?? 0)}` },
      ],
    },
    {
      id: 'agent-ops',
      name: '操作智能体',
      icon: 'ops',
      status: armUtil > 0 ? 'running' : 'idle',
      task: '机械臂 · 传送带 · 包装',
      metrics: [
        { label: '机械臂利用率', value: `${armUtil}%` },
        { label: '成功率', value: `${armSuccess}%` },
      ],
    },
    {
      id: 'agent-energy',
      name: '能源智能体',
      icon: 'energy',
      status: 'running',
      task: '电量监控 · 充电调度',
      metrics: [
        { label: '平均电量', value: `${Math.round(metrics.avg_battery ?? 0)}%` },
        { label: '能耗', value: `${(metrics.energy_total_kwh ?? metrics.energy ?? 0).toFixed(1)}kWh` },
      ],
    },
    {
      id: 'agent-safety',
      name: '安全智能体',
      icon: 'safety',
      status: deadlocks > 0 || emergencyStops > 0 ? 'warning' : 'running',
      task: '冲突 · 死锁 · 异常',
      metrics: [
        { label: '死锁', value: `${deadlocks}` },
        { label: '紧急制动', value: `${emergencyStops}` },
      ],
    },
  ];
}

interface Props {
  agents?: AgentInfo[];
  running?: boolean;
  onSelectAgent?: (agent: AgentInfo) => void;
}

const FALLBACK_AGENTS: AgentInfo[] = [
  {
    id: 'agent-wms', name: '仓储智能体', icon: 'wms', status: 'idle',
    task: '订单 · 库存 · 库位', metrics: [{ label: '订单完成', value: '—' }, { label: '吞吐量', value: '—' }],
  },
  {
    id: 'agent-dispatch', name: '调度智能体', icon: 'dispatch', status: 'idle',
    task: '任务拆解 · 设备分配', metrics: [{ label: '活动任务', value: '—' }, { label: '完成率', value: '—' }],
  },
  {
    id: 'agent-nav', name: '导航智能体', icon: 'nav', status: 'idle',
    task: '路径规划 · 交通预约', metrics: [{ label: '冲突避免', value: '—' }, { label: '重规划', value: '—' }],
  },
  {
    id: 'agent-ops', name: '操作智能体', icon: 'ops', status: 'idle',
    task: '机械臂 · 传送带 · 包装', metrics: [{ label: '机械臂利用率', value: '—' }, { label: '成功率', value: '—' }],
  },
  {
    id: 'agent-energy', name: '能源智能体', icon: 'energy', status: 'idle',
    task: '电量监控 · 充电调度', metrics: [{ label: '平均电量', value: '—' }, { label: '能耗', value: '—' }],
  },
  {
    id: 'agent-safety', name: '安全智能体', icon: 'safety', status: 'idle',
    task: '冲突 · 死锁 · 异常', metrics: [{ label: '死锁', value: '—' }, { label: '紧急制动', value: '—' }],
  },
];

export function AgentPanel({ agents, running = false, onSelectAgent }: Props) {
  const displayAgents = (agents && agents.length > 0 ? agents : FALLBACK_AGENTS).map((a) => {
    if (running && a.status === 'idle') return { ...a, status: 'running' as const };
    if (!running && a.status === 'running') return { ...a, status: 'idle' as const };
    return a;
  });

  return (
    <div className="sim-agent-panel">
      <div className="sim-panel-title">
        多智能体协同
        <Tag className={running ? 'sim-live-tag' : undefined} style={{ fontSize: 11 }}>
          {running ? 'LIVE' : 'STANDBY'}
        </Tag>
      </div>
      {displayAgents.map((agent) => {
        const st = STATUS_MAP[agent.status];
        return (
          <Tooltip key={agent.id} title={`${agent.name} · ${st.label}`} placement="left">
            <div
              className={`sim-agent-card ${agent.status}`}
              onClick={() => onSelectAgent?.(agent)}
            >
              <div className="agent-card-header">
                <span className="agent-card-icon">{ICON_MAP[agent.icon]}</span>
                <span className="agent-card-name">{agent.name}</span>
                <span className="agent-card-status" style={{ color: st.text }}>
                  <span className="status-dot" style={{ background: st.color, marginRight: 0 }} />
                  {st.label}
                </span>
              </div>
              <div className="agent-card-task">负责：{agent.task}</div>
              <div className="agent-card-metrics">
                {agent.metrics.map((m) => (
                  <div key={m.label} className="agent-metric">
                    <div className="agent-metric-label">{m.label}</div>
                    <div className="agent-metric-value">{m.value}</div>
                  </div>
                ))}
              </div>
            </div>
          </Tooltip>
        );
      })}
    </div>
  );
}
