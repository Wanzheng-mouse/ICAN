import { useMemo } from 'react';
import { Empty, Tag, Tabs, Tooltip } from 'antd';
import type { MetricDef } from '@/components/MetricCard';

interface Props {
  metrics?: Record<string, number | string | undefined>;
  /** 是否有有效运行数据（runtime 已初始化） */
  hasRuntime?: boolean;
  running?: boolean;
  simulationTime?: number;
}

function fmt(value: number | string | undefined, digits = 0, suffix = ''): string {
  if (value === undefined || value === null || Number.isNaN(Number(value))) return '—';
  const num = Number(value);
  return `${num.toFixed(digits)}${suffix}`;
}

function pct(value: number | string | undefined): string {
  if (value === undefined || value === null || Number.isNaN(Number(value))) return '—';
  return `${(Number(value) * 100).toFixed(0)}%`;
}

function MetricCell({ label, value, tip }: { label: string; value: string; tip?: string }) {
  return (
    <Tooltip title={tip}>
      <div className="metrics-tab-cell">
        <span className="metrics-tab-label">{label}</span>
        <b className="metrics-tab-value">{value}</b>
      </div>
    </Tooltip>
  );
}

/** 唯一事实链 MetricsPanel：所有数字只来自后端 MetricsSnapshot（tick.metrics），禁止本地计算/模拟。 */
export function MetricsPanel({ metrics, hasRuntime = false, running = false, simulationTime }: Props) {
  const m = metrics ?? {};
  const valid = hasRuntime || Number((m as Record<string, number>).has_runtime ?? 0) === 1;

  const core = useMemo(
    () => {
      const released = Number(m.orders_released ?? 0);
      const estimate = Boolean(m.throughput_estimate);
      return [
        { label: '订单完成率', value: released > 0 ? pct(m.order_completion_rate) : '—', tip: released > 0 ? `已完成 ${fmt(m.orders_completed)} / 已释放 ${released} 订单` : '订单尚未释放' },
        { label: '实时估算吞吐', value: estimate ? `${fmt(m.item_throughput_per_hour, 1, ' 件/h')}（估算）` : fmt(m.item_throughput_per_hour, 1, ' 件/h'), tip: estimate ? '仿真不足 5 分钟，为实时估算值' : '基于 CARGO_SHIPPED 事件，仿真时钟' },
        { label: 'AGV 利用率', value: pct(m.device_utilization), tip: '忙碌时间 / 可用时间（排除充电）' },
        { label: '机械臂利用率', value: pct(m.arm_utilization_rate), tip: '忙碌时间 / 可用时间' },
        { label: '库存占用率', value: pct(m.rack_occupancy_rate), tip: '有货货架位 / 总货架位' },
        { label: '拥堵次数', value: fmt(m.congestion_count), tip: '累计避让/排队事件' },
      ];
    },
    [m],
  );
  const agv = useMemo(
    () => [
      { label: '在线', value: fmt(m.agv_online_count), tip: `总数 ${fmt(m.agv_total_count)}` },
      { label: '忙碌', value: fmt(m.agv_busy_count), tip: '移动/装卸/入库中' },
      { label: '空闲', value: fmt(m.agv_idle_count) },
      { label: '充电', value: fmt(m.agv_charging_count) },
      { label: '利用率', value: pct(m.agv_utilization), tip: 'busyTime / availableTime（排除充电）' },
      { label: '平均等待', value: fmt(m.average_wait_seconds, 1, 's'), tip: '站台服务排队等待' },
      { label: '空驶率', value: pct(m.agv_idle_rate), tip: 'idleTime / totalTime' },
    ],
    [m],
  );
  const robot = useMemo(
    () => [
      { label: '在线', value: fmt(m.arm_total_count), tip: '来自场景 Device 配置' },
      { label: 'Busy', value: fmt(m.arm_busy_count), tip: '非 IDLE/WAITING 的机械臂' },
      { label: '利用率', value: pct(m.arm_utilization_rate), tip: '来自 RobotArmRuntime（非动画帧）' },
      { label: '上料次数', value: fmt(m.arm_load_count), tip: 'LOAD_AGV 动作完成数' },
      { label: '下料次数', value: fmt(m.arm_unload_count), tip: 'UNLOAD_AGV 动作完成数' },
      { label: '平均周期', value: fmt(m.arm_avg_cycle_time, 1, 's'), tip: 'totalCycleTime / completedActions' },
      { label: '失败', value: fmt(m.arm_failure_count) },
    ],
    [m],
  );
  const warehouse = useMemo(
    () => [
      { label: '库存总量', value: fmt(m.total_inventory), tip: 'RackSlot.quantity 总和' },
      { label: 'Reserved', value: fmt(m.reserved_inventory), tip: '订单已预留未出库' },
      { label: '占用率', value: pct(m.rack_occupancy_rate) },
      { label: '入库', value: fmt(m.inbound_units, 0, ' 件'), tip: 'PUTAWAY_COMPLETED 累计' },
      { label: '出库', value: fmt(m.outbound_units, 0, ' 件'), tip: 'CARGO_SHIPPED 累计' },
      { label: '吞吐量', value: fmt(m.throughput_per_hour, 1, ' 件/h'), tip: 'SHIPPED / 仿真小时' },
    ],
    [m],
  );
  const energy = useMemo(
    () => [
      { label: '累计能耗', value: fmt(m.energy_total_kwh, 3, ' kWh') },
      { label: '平均电量', value: fmt(m.avg_battery, 0, '%') },
      { label: '充电数', value: fmt(m.charging_count) },
      { label: '单位订单能耗', value: fmt(m.energy_per_completed_order, 3, ' kWh/单') },
    ],
    [m],
  );
  const safety = useMemo(
    () => [
      { label: '死锁次数', value: fmt(m.deadlock_count) },
      { label: '冲突避免', value: fmt(m.collision_avoided) },
      { label: '紧急制动', value: fmt(m.congestion_count) },
      { label: 'Workcell 等待', value: fmt(m.workcell_waiting_count) },
    ],
    [m],
  );

  if (!valid && !running) {
    return (
      <div className="metrics-panel-empty">
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无有效运行数据" />
        <span className="metrics-panel-hint">启动仿真后显示真实指标（来源：MetricsSnapshot）</span>
      </div>
    );
  }

  const renderGrid = (items: Array<{ label: string; value: string; tip?: string }>) => (
    <div className="metrics-tab-grid">
      {items.map((item) => (
        <MetricCell key={item.label} label={item.label} value={item.value} tip={item.tip} />
      ))}
    </div>
  );

  return (
    <div className="metrics-panel">
      <div className="metrics-panel-header">
        <Tag color="blue">仿真时间 {fmt(simulationTime, 0, 's')}</Tag>
        <Tag color={running ? 'success' : 'default'}>{running ? '运行中' : '已停止'}</Tag>
        <span className="metrics-panel-source">数据源 MetricsSnapshot · 口径统一见 GET /metrics/dictionary（报告/仿真/进化同源）</span>
      </div>
      <Tabs
        size="small"
        defaultActiveKey="core"
        items={[
          { key: 'core', label: '核心', children: renderGrid(core) },
          { key: 'agv', label: 'AGV', children: renderGrid(agv) },
          { key: 'robot', label: '机械臂', children: renderGrid(robot) },
          { key: 'warehouse', label: '仓储', children: renderGrid(warehouse) },
          { key: 'energy', label: '能源', children: renderGrid(energy) },
          { key: 'safety', label: '安全', children: renderGrid(safety) },
        ]}
      />
    </div>
  );
}

export type { MetricDef };
