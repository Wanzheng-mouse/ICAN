import { useMemo } from 'react';
import { Drawer, Tabs, Table, Tag } from 'antd';
import type { SimulationTickRead } from '@/api/dtos/backend';

interface Props {
  open: boolean;
  onClose: () => void;
  tick: SimulationTickRead | null;
}

/** Runtime Inspector（仅开发模式）：直读后端 Runtime 结构，用于验证域模型一致性。 */
export function RuntimeInspector({ open, onClose, tick }: Props) {
  const m = (tick?.metrics ?? {}) as Record<string, number>;

  const agvRows = useMemo(
    () =>
      (tick?.robots ?? []).map((r, i) => ({
        key: r.id ?? i,
        id: r.id,
        state: r.state,
        task: r.task_id ?? '—',
        x: r.x?.toFixed(1),
        y: r.y?.toFixed(1),
        battery: `${Math.round(r.battery ?? 0)}%`,
        wait: r.wait_ticks ?? 0,
        stuck: (r as { stuck_seconds?: number }).stuck_seconds ?? 0,
        wcWait: (r as { workcell_wait_seconds?: number }).workcell_wait_seconds ?? 0,
      })),
    [tick],
  );

  const robotRows = useMemo(
    () =>
      (tick?.arm_states ?? []).map((a, i) => ({
        key: a.id ?? i,
        id: a.id,
        state: a.state,
        phase: a.phase ?? '—',
        action: (a as { current_action_type?: string }).current_action_type ?? '—',
        cargo: (a as { current_cargo?: string }).current_cargo ?? '—',
        load: (a as { load_count?: number }).load_count ?? 0,
        unload: (a as { unload_count?: number }).unload_count ?? 0,
        util: (a as { utilization?: number }).utilization ?? 0,
      })),
    [tick],
  );

  const cargoRows = useMemo(
    () =>
      (tick?.cargos ?? []).slice(-40).map((c, i) => ({
        key: c.id ?? i,
        id: c.id,
        status: c.status,
        holder: `${(c as { holder_type?: string }).holder_type ?? '—'}@${(c as { holder_id?: string }).holder_id ?? '—'}`,
        sku: c.sku ?? '—',
        qty: (c as { quantity?: number }).quantity ?? 1,
      })),
    [tick],
  );

  const slotRows = useMemo(
    () =>
      Object.values(tick?.rack_slots ?? {}).map((s, i) => ({
        key: s.slot_id ?? i,
        slot: s.slot_id,
        rack: s.rack_id,
        qty: s.quantity ?? 0,
        reserved: s.reserved_quantity ?? 0,
        cargos: (s.cargo_ids ?? []).length,
      })),
    [tick],
  );

  const workcellRows = useMemo(
    () =>
      (tick as { workcell_states?: Array<Record<string, unknown>> })?.workcell_states?.map((w, i) => ({
        key: String(w.id ?? i),
        id: String(w.id ?? ''),
        status: String(w.status ?? ''),
        queue: String(w.queue_length ?? 0),
        dock: String(w.dock_state ?? ''),
        reservedBy: w.dock_reserved_by ? String(w.dock_reserved_by) : '—',
        occupiedBy: w.current_agv_id ? String(w.current_agv_id) : '—',
        robot: String(w.robot_arm_id ?? '—'),
        conveyor: String(w.conveyor_id ?? '—'),
      })) ?? [],
    [tick],
  );

  const orderRows = useMemo(
    () =>
      (tick?.orders ?? []).map((o, i) => ({
        key: o.id ?? i,
        id: o.id,
        status: o.status,
        items: (o.items ?? []).length,
      })),
    [tick],
  );

  const metricsRows = useMemo(
    () =>
      [
        ['simulationTime', m.simulation_time],
        ['orders_completed', m.orders_completed],
        ['shipped_units', m.shipped_units],
        ['item_throughput_per_hour', m.item_throughput_per_hour],
        ['rolling_item_throughput_per_hour', m.rolling_item_throughput_per_hour],
        ['arm_utilization_rate', m.arm_utilization_rate],
        ['arm_load_count', m.arm_load_count],
        ['arm_unload_count', m.arm_unload_count],
        ['total_inventory', m.total_inventory],
        ['reserved_inventory', m.reserved_inventory],
        ['rack_occupancy_rate', m.rack_occupancy_rate],
        ['agv_utilization', m.agv_utilization],
      ].map(([k, v], i) => ({ key: i, k, v: v ?? '—' })),
    [m],
  );

  return (
    <Drawer title="Runtime Inspector（开发模式）" open={open} onClose={onClose} width={640} destroyOnClose>
      <Tabs
        defaultActiveKey="agv"
        items={[
          {
            key: 'orders', label: `订单 ${orderRows.length}`,
            children: <Table size="small" pagination={false} dataSource={orderRows} columns={[
              { title: 'ID', dataIndex: 'id' },
              { title: '状态', dataIndex: 'status', width: 110, render: (v: string) => <Tag color={v === 'COMPLETED' ? 'success' : v === 'CREATED' ? 'default' : 'processing'}>{v}</Tag> },
              { title: 'Items', dataIndex: 'items', width: 60 },
            ]} scroll={{ y: 360 }} />,
          },
          {
            key: 'workcells', label: `Workcells ${workcellRows.length}`,
            children: <Table size="small" pagination={false} dataSource={workcellRows} columns={[
              { title: 'WC', dataIndex: 'id', width: 60 },
              { title: '状态', dataIndex: 'status', width: 90, render: (v: string) => <Tag color={v === 'UNLOADING' || v === 'LOADING' ? 'processing' : v === 'IDLE' ? 'default' : 'warning'}>{v}</Tag> },
              { title: 'Queue', dataIndex: 'queue', width: 60 },
              { title: 'Dock', dataIndex: 'dock', width: 80, render: (v: string) => <Tag color={v === 'OCCUPIED' ? 'error' : v === 'RESERVED' ? 'processing' : 'default'}>{v}</Tag> },
              { title: 'ReservedBy', dataIndex: 'reservedBy', width: 90 },
              { title: 'OccupiedBy', dataIndex: 'occupiedBy', width: 90 },
              { title: 'Robot', dataIndex: 'robot', width: 80 },
              { title: 'Conveyor', dataIndex: 'conveyor' },
            ]} scroll={{ y: 360 }} />,
          },
          {
            key: 'agv', label: `AGV ${agvRows.length}`,
            children: <Table size="small" pagination={false} dataSource={agvRows} columns={[
              { title: 'ID', dataIndex: 'id', width: 80 },
              { title: '状态', dataIndex: 'state', width: 110, render: (v: string) => <Tag>{v}</Tag> },
              { title: '任务', dataIndex: 'task' },
              { title: '位置', dataIndex: 'x', width: 90, render: (_, row) => `${row.x},${row.y}` },
              { title: '电量', dataIndex: 'battery', width: 70 },
              { title: '未移动(s)', dataIndex: 'stuck', width: 90, render: (v: number) => <span style={{ color: v > 25 ? '#ef4444' : 'inherit' }}>{v.toFixed(0)}</span> },
              { title: 'WC等待(s)', dataIndex: 'wcWait', width: 90 },
              { title: '阻塞(s)', dataIndex: 'wait', width: 80 },
            ]} scroll={{ y: 360 }} />,
          },
          {
            key: 'robot', label: `机械臂 ${robotRows.length}`,
            children: <Table size="small" pagination={false} dataSource={robotRows} columns={[
              { title: 'ID', dataIndex: 'id', width: 80 },
              { title: 'State', dataIndex: 'state', width: 100, render: (v: string) => <Tag color={v === 'IDLE' ? 'default' : 'blue'}>{v}</Tag> },
              { title: 'Phase', dataIndex: 'phase', width: 90 },
              { title: 'Action', dataIndex: 'action', width: 90 },
              { title: 'Cargo', dataIndex: 'cargo' },
              { title: '上/下', dataIndex: 'load', width: 70, render: (_, row) => `${row.load}/${row.unload}` },
              { title: 'Util', dataIndex: 'util', width: 70, render: (v: number) => `${Math.round(v * 100)}%` },
            ]} scroll={{ y: 360 }} />,
          },
          {
            key: 'cargo', label: `Cargo ${cargoRows.length}`,
            children: <Table size="small" pagination={false} dataSource={cargoRows} columns={[
              { title: 'ID', dataIndex: 'id' },
              { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => <Tag color={v === 'shipped' ? 'success' : v === 'on_shelf' ? 'gold' : 'default'}>{v}</Tag> },
              { title: 'Holder', dataIndex: 'holder' },
              { title: 'SKU', dataIndex: 'sku', width: 90 },
              { title: 'Qty', dataIndex: 'qty', width: 50 },
            ]} scroll={{ y: 360 }} />,
          },
          {
            key: 'inventory', label: `货架 ${slotRows.length}`,
            children: <Table size="small" pagination={false} dataSource={slotRows} columns={[
              { title: 'Slot', dataIndex: 'slot', width: 100 },
              { title: 'Rack', dataIndex: 'rack', width: 90 },
              { title: '数量', dataIndex: 'qty', width: 60 },
              { title: 'Reserved', dataIndex: 'reserved', width: 80 },
              { title: 'Cargo 数', dataIndex: 'cargos', width: 80 },
            ]} scroll={{ y: 360 }} />,
          },
          {
            key: 'metrics', label: 'Metrics',
            children: <Table size="small" pagination={false} dataSource={metricsRows} columns={[
              { title: '字段', dataIndex: 'k' },
              { title: '值', dataIndex: 'v' },
            ]} scroll={{ y: 360 }} />,
          },
        ]}
      />
    </Drawer>
  );
}
