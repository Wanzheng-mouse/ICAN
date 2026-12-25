import { useMemo, useState } from 'react';
import { Alert, Button, Popconfirm, Select, Space, Table, Tag } from 'antd';
import { ReloadOutlined, RollbackOutlined, CheckCircleOutlined } from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  getTaskPlan,
  reviewTaskPlan,
  regenerateTaskPlan,
  rollbackTaskPlan,
  type TaskPlanTask,
} from '../../api/modules/simulationApi';

/**
 * TaskPlanPanel — 正式任务计划展示（C3）：
 * 版本切换/回滚 + 校验结果 + 逐任务（依赖/时间窗/资源预分配）+ 可解释派单。
 */
export function TaskPlanPanel({ simulationId }: { simulationId: string }) {
  const queryClient = useQueryClient();
  const [version, setVersion] = useState<number | undefined>(undefined);

  const planQuery = useQuery({
    queryKey: ['task-plan', simulationId, version],
    queryFn: () => getTaskPlan(simulationId, version),
    enabled: Boolean(simulationId),
    refetchInterval: 15_000,
  });

  const reviewMutation = useMutation({
    mutationFn: () => reviewTaskPlan(simulationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['task-plan', simulationId] });
    },
  });
  const regenerateMutation = useMutation({
    mutationFn: () => regenerateTaskPlan(simulationId),
    onSuccess: (data) => {
      setVersion(data.version);
      void queryClient.invalidateQueries({ queryKey: ['task-plan', simulationId] });
    },
  });
  const rollbackMutation = useMutation({
    mutationFn: (target: number) => rollbackTaskPlan(simulationId, target),
    onSuccess: (data) => {
      setVersion(data.version);
      void queryClient.invalidateQueries({ queryKey: ['task-plan', simulationId] });
    },
  });

  const plan = planQuery.data;
  const tasks = plan?.tasks ?? [];
  const validation = plan?.validation ?? { status: 'unknown' as const, issues: [] };

  const kindLabel: Record<string, string> = useMemo(
    () => ({ pickup: '取货', transport: '运输', putaway: '上架', receive: '收货' }),
    [],
  );

  if (planQuery.isLoading) {
    return <Alert type="info" showIcon message="加载任务计划…" style={{ margin: 12 }} />;
  }
  if (!plan || !plan.task_count) {
    return (
      <Alert
        type="info"
        showIcon
        message="暂无任务计划"
        description="仿真创建时自动生成（v1），订单注入后会随运行更新；可点击「重新生成」创建新版本。"
        style={{ margin: 12 }}
      />
    );
  }

  const validationAlert =
    validation.status === 'valid'
      ? { type: 'success' as const, message: `计划校验通过（v${plan.version}）` }
      : validation.status === 'warning'
        ? { type: 'warning' as const, message: `计划校验警告（v${plan.version}）` }
        : { type: 'error' as const, message: `计划校验失败（v${plan.version}）` };

  return (
    <div style={{ padding: '12px 16px' }}>
      <Space wrap style={{ marginBottom: 12 }}>
        <Select
          size="small"
          style={{ width: 220 }}
          value={version ?? plan.version}
          options={(plan.versions ?? []).map((v) => ({
            value: v.version,
            label: `v${v.version} · ${v.change_summary || v.source}`,
          }))}
          onChange={(v) => setVersion(v)}
        />
        <Popconfirm
          title="回滚到该版本？"
          description="回滚后计划状态回到 DRAFT，需重新审阅。"
          onConfirm={() => void rollbackMutation.mutateAsync(version ?? plan.version)}
        >
          <Button size="small" icon={<RollbackOutlined />} loading={rollbackMutation.isPending}>
            回滚
          </Button>
        </Popconfirm>
        <Button size="small" icon={<ReloadOutlined />} loading={regenerateMutation.isPending} onClick={() => void regenerateMutation.mutate()}>
          重新生成
        </Button>
        <Button
          size="small"
          type="primary"
          icon={<CheckCircleOutlined />}
          loading={reviewMutation.isPending}
          disabled={plan.status === 'REVIEWED'}
          onClick={() => void reviewMutation.mutate()}
        >
          {plan.status === 'REVIEWED' ? '已审阅' : '确认审阅'}
        </Button>
      </Space>

      <Alert
        type={validationAlert.type}
        showIcon
        message={validationAlert.message}
        style={{ marginBottom: 12 }}
        description={
          validation.issues?.length ? (
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {validation.issues.map((issue, i) => (
                <li key={i}>{issue.message}</li>
              ))}
            </ul>
          ) : undefined
        }
      />

      <Space style={{ marginBottom: 8 }} size={12}>
        <Tag>{plan.order_count} 订单</Tag>
        <Tag color="blue">{plan.task_count} 任务</Tag>
        <Tag color="geekblue">AGV {plan.resource_summary?.agv_available ?? '-'} 台（需 {plan.resource_summary?.agv_required ?? '-'}）</Tag>
        <Tag color="purple">机械臂 {plan.resource_summary?.arm_available ?? '-'} 台（需 {plan.resource_summary?.arm_required ?? '-'}）</Tag>
        <Tag color="cyan">预计 {((plan.planned_metrics?.estimated_duration_seconds ?? 0) / 60).toFixed(1)} min</Tag>
      </Space>

      <Table<TaskPlanTask>
        size="small"
        rowKey="id"
        dataSource={tasks.slice(0, 60)}
        pagination={tasks.length > 60 ? { pageSize: 20 } : false}
        columns={[
          { title: '任务', dataIndex: 'id', width: 70 },
          {
            title: '类型',
            dataIndex: 'kind',
            width: 70,
            render: (v: string) => <Tag>{kindLabel[v] ?? v}</Tag>,
          },
          { title: 'SKU', dataIndex: 'sku', width: 150, ellipsis: true },
          { title: '数量', dataIndex: 'qty', width: 60 },
          { title: '重量kg', dataIndex: 'weight_kg', width: 75 },
          { title: '优先级', dataIndex: 'priority', width: 70 },
          {
            title: '依赖',
            dataIndex: 'dependencies',
            width: 90,
            render: (deps: string[]) => (deps?.length ? deps.join(', ') : '-'),
          },
          {
            title: '时间窗',
            dataIndex: 'time_window',
            width: 150,
            render: (tw: [number, number]) => (tw ? `${tw[0]}s → ${tw[1]}s` : '-'),
          },
          {
            title: '预分配 AGV',
            dataIndex: 'assigned_agv',
            width: 120,
            render: (agv: string | null) => (agv ? <Tag color="green">{agv}</Tag> : <span style={{ color: '#94a3b8' }}>-</span>),
          },
        ]}
      />
      {plan.explanations?.length ? (
        <div style={{ marginTop: 12, fontSize: 12, color: '#475569' }}>
          <b>分配依据（示例）：</b>
          {plan.explanations.slice(0, 5).map((item, i) => (
            <div key={i} style={{ marginTop: 4 }}>
              {item.task_id} → {item.agv ?? '未分配'}：{item.reason}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
