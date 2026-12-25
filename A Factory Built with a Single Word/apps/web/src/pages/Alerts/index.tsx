import { useMemo, useState } from 'react';
import {
  App, Button, Card, Popconfirm, Select, Space, Table, Tag,
} from 'antd';
import {
  CheckCircleOutlined, EnvironmentOutlined, StopOutlined,
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useProjectStore } from '@/stores/useProjectStore';
import { useAlertAction, useProjectAlerts, type AlertDTO } from '@/api/modules/businessApi';

const LEVEL_COLORS: Record<string, string> = {
  info: 'default', warning: 'orange', error: 'red', critical: 'magenta',
};
const STATUS_COLORS: Record<string, string> = {
  OPEN: 'red', ACKNOWLEDGED: 'gold', RESOLVED: 'green', IGNORED: 'default',
};

export default function AlertsPage() {
  const { message: msg } = App.useApp();
  const navigate = useNavigate();
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const activeProject = useProjectStore((s) => s.activeProject);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [statusFilter, setStatusFilter] = useState<string | undefined>('OPEN');
  const [levelFilter, setLevelFilter] = useState<string | undefined>();

  const alertsQuery = useProjectAlerts(activeProjectId, { page, pageSize, status: statusFilter, level: levelFilter });
  const alertAction = useAlertAction(activeProjectId);

  const alerts = alertsQuery.data?.items ?? [];
  const total = alertsQuery.data?.total ?? 0;
  const openCount = useMemo(
    () => (alertsQuery.data?.items ?? []).filter((a) => a.status === 'OPEN').length,
    [alertsQuery.data],
  );

  const act = (alert: AlertDTO, action: 'ack' | 'resolve' | 'ignore') => {
    void alertAction.mutateAsync({ alertId: alert.id, action })
      .then(() => msg.success(`告警已${action === 'ack' ? '确认' : action === 'resolve' ? '解决' : '忽略'}`))
      .catch((e) => msg.error(e.message));
  };

  const locateTwin = (alert: AlertDTO) => {
    const entity = alert.source_id;
    navigate(
      `/simulation?projectId=${encodeURIComponent(activeProjectId ?? '')}` +
      (entity ? `&focusEntity=${encodeURIComponent(entity)}` : '') +
      `&alert=${encodeURIComponent(alert.id)}`,
    );
  };

  if (!activeProjectId) {
    return (
      <div className="page-container">
        <Card><div style={{ padding: 48, textAlign: 'center', color: '#94a3b8' }}>请先选择项目</div></Card>
      </div>
    );
  }

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="page-header-left">
          <h1 className="page-header-title">告警中心</h1>
          <p className="page-header-description">项目「{activeProject?.name}」由仿真事件驱动的真实告警，支持确认、解决与数字孪生定位。</p>
        </div>
        <div className="page-header-actions">
          <Tag color="red" style={{ fontSize: 13 }}>开放 {openCount}</Tag>
          <Tag color="gold">已确认 {alerts.filter((a) => a.status === 'ACKNOWLEDGED').length}</Tag>
        </div>
      </div>

      <div className="filter-bar" style={{ marginBottom: 16 }}>
        <Select
          placeholder="状态"
          style={{ width: 140 }}
          allowClear
          value={statusFilter}
          onChange={(v) => { setStatusFilter(v); setPage(1); }}
          options={['OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'IGNORED'].map((s) => ({ value: s, label: s }))}
        />
        <Select
          placeholder="级别"
          style={{ width: 120 }}
          allowClear
          value={levelFilter}
          onChange={(v) => { setLevelFilter(v); setPage(1); }}
          options={Object.keys(LEVEL_COLORS).map((l) => ({ value: l, label: l }))}
        />
      </div>

      <Card
        className="app-card"
        title="告警列表"
        extra={<Tag>共 {total} 条</Tag>}
      >
        <Table
          rowKey="id"
          size="middle"
          loading={alertsQuery.isLoading}
          dataSource={alerts}
          pagination={{
            current: page, pageSize, total,
            onChange: (p, ps) => { setPage(p); setPageSize(ps); },
            showSizeChanger: true, showTotal: (t) => `共 ${t} 条`,
          }}
          columns={[
            {
              title: '时间', dataIndex: 'created_at', key: 'created_at',
              render: (v?: string | null) => v ? new Date(v).toLocaleString() : '—',
            },
            {
              title: '级别', dataIndex: 'level', key: 'level',
              render: (v: string) => <Tag color={LEVEL_COLORS[v] ?? 'default'}>{v}</Tag>,
            },
            { title: '类型', dataIndex: 'alert_type', key: 'alert_type', render: (v: string) => <b>{v}</b> },
            { title: '来源', dataIndex: 'source_id', key: 'source_id', render: (v?: string | null) => v || '系统' },
            { title: '消息', dataIndex: 'message', key: 'message', ellipsis: true },
            {
              title: '状态', dataIndex: 'status', key: 'status',
              render: (v: string) => <Tag color={STATUS_COLORS[v] ?? 'default'}>{v}</Tag>,
            },
            {
              title: '操作', key: 'action', fixed: 'right' as const,
              render: (_: unknown, row: AlertDTO) => (
                <Space size={4}>
                  {row.status === 'OPEN' && (
                    <Button size="small" icon={<CheckCircleOutlined />} onClick={() => act(row, 'ack')}>确认</Button>
                  )}
                  {row.status !== 'RESOLVED' && row.status !== 'IGNORED' && (
                    <Button size="small" type="primary" icon={<CheckCircleOutlined />} onClick={() => act(row, 'resolve')}>解决</Button>
                  )}
                  {row.status !== 'IGNORED' && (
                    <Popconfirm title="忽略该告警？" onConfirm={() => act(row, 'ignore')}>
                      <Button size="small" icon={<StopOutlined />}>忽略</Button>
                    </Popconfirm>
                  )}
                  <Button size="small" icon={<EnvironmentOutlined />} onClick={() => locateTwin(row)}>定位孪生</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>
    </div>
  );
}
