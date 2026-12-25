import { useMemo } from 'react';
import { Alert, Drawer, Table, Tag } from 'antd';
import { useSimulationHealth, type SimulationHealthChainItem } from '@/api/modules/simulationApi';

interface Props {
  open: boolean;
  onClose: () => void;
  simulationId: string | null;
}

const STATUS_COLOR: Record<string, string> = { PASS: 'success', WARN: 'warning', FAIL: 'error' };

/** Simulation Health Check（开发模式）：System Chain / Entity / Metrics / Three 诊断 */
export function DiagnosticsDrawer({ open, onClose, simulationId }: Props) {
  const { data, isLoading } = useSimulationHealth(simulationId);

  const chainRows = useMemo(
    () =>
      (data?.chain ?? []).map((item, i) => ({
        key: i,
        chain: item.chain,
        status: item.status,
        detail: item.detail,
      })),
    [data],
  );

  return (
    <Drawer title="Simulation Health Check（开发模式）" open={open} onClose={onClose} width={680} destroyOnClose>
      {!simulationId ? (
        <Alert type="info" message="未选择仿真" />
      ) : isLoading && !data ? (
        <Alert type="info" message="加载中…" />
      ) : (
        <>
          <div style={{ marginBottom: 12, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <Tag color="blue">Run {data?.run_id?.slice(0, 8)}</Tag>
            <Tag>{data?.run_status}</Tag>
            <Tag>仿真时钟 {data?.simulation_time?.toFixed(0)}s</Tag>
            <Tag color="blue">订单 {String(data?.summary?.orders)}</Tag>
            <Tag>任务 {String(data?.summary?.tasks)}</Tag>
            <Tag>SHIPPED {String(data?.summary?.shipped_units)}</Tag>
            <Tag>吞吐 {String(data?.summary?.item_throughput_per_hour)} 件/h</Tag>
            <Tag>机械臂利用率 {String(data?.summary?.arm_utilization_rate)}</Tag>
            <Tag>LOAD/UNLOAD {String(data?.summary?.arm_load_count)}/{String(data?.summary?.arm_unload_count)}</Tag>
          </div>

          <h4 style={{ margin: '12px 0 8px' }}>System Chain（唯一事实链逐段自检）</h4>
          <Table
            size="small"
            pagination={false}
            dataSource={chainRows}
            columns={[
              {
                title: '链路', dataIndex: 'chain', width: 240,
                render: (v: string) => <code style={{ fontSize: 12 }}>{v}</code>,
              },
              {
                title: '状态', dataIndex: 'status', width: 80,
                render: (v: SimulationHealthChainItem['status']) => (
                  <Tag color={STATUS_COLOR[v] ?? 'default'}>{v}</Tag>
                ),
              },
              { title: '详情', dataIndex: 'detail' },
            ]}
            scroll={{ y: 320 }}
          />

          <h4 style={{ margin: '16px 0 8px' }}>Entity Consistency</h4>
          <Alert
            type={data?.entity_consistency?.status === 'FAIL' ? 'error' : 'success'}
            showIcon
            message={data?.entity_consistency?.status === 'FAIL' ? '存在实体一致性问题' : '实体一致'}
            description={(data?.entity_consistency?.issues ?? []).join('；') || '无 CARGO_ORPHANED / 无空 holder / Workcell 绑定一致'}
          />

          <h4 style={{ margin: '16px 0 8px' }}>Metrics Consistency</h4>
          <Alert
            type={data?.metrics_consistency?.status === 'FAIL' ? 'error' : 'success'}
            showIcon
            message={data?.metrics_consistency?.status === 'FAIL' ? '存在指标矛盾' : '指标一致'}
            description={(data?.metrics_consistency?.issues ?? []).join('；') || 'Orders/Throughput/Robot 指标互相印证'}
          />

          <h4 style={{ margin: '16px 0 8px' }}>Three Renderer（前端侧）</h4>
          <Alert
            type="info"
            showIcon
            message="关节动画由后端 phase 驱动（非随机）"
            description="机械臂关节是否真实变化请观察 3D 场景：AGV dock 后机械臂应从 AGV 抓取货物转移至 conveyor。"
          />
        </>
      )}
    </Drawer>
  );
}
