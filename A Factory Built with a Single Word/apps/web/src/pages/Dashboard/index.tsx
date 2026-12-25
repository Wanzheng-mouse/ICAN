import { useMemo } from 'react';
import { Button, Card, Col, Row, Skeleton, Statistic, Tag } from 'antd';
import {
  ArrowUpOutlined, CarOutlined, CheckCircleOutlined, ExperimentOutlined,
  FileDoneOutlined, RobotOutlined, SafetyCertificateOutlined, ThunderboltOutlined,
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useProjectStore } from '@/stores/useProjectStore';
import { useProjectMetricsSummary } from '@/api/modules/businessApi';

export default function DashboardPage() {
  const navigate = useNavigate();
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const activeProject = useProjectStore((s) => s.activeProject);
  const summary = useProjectMetricsSummary(activeProjectId);

  const m = summary.data;
  const loading = summary.isLoading;

  const kpis = useMemo(() => {
    if (!m) return [];
    return [
      {
        title: '订单完成率', value: `${(m.order_completion_rate * 100).toFixed(0)}%`,
        suffix: `已完成 ${m.orders_completed}/${m.orders_total}`,
        icon: <FileDoneOutlined />, color: '#2563eb',
      },
      {
        title: '任务完成率', value: `${(m.completion_rate * 100).toFixed(1)}%`,
        suffix: `吞吐 ${m.throughput_per_hour} 件/h`,
        icon: <CheckCircleOutlined />, color: '#22c55e',
      },
      {
        title: 'AGV 利用率', value: `${(m.device_utilization * 100).toFixed(0)}%`,
        suffix: `空驶 ${(m.agv_idle_rate * 100).toFixed(0)}%`,
        icon: <CarOutlined />, color: '#06b6d4',
      },
      {
        title: '机械臂利用率', value: `${(m.arm_utilization_rate * 100).toFixed(0)}%`,
        suffix: `平均电量 ${m.average_battery.toFixed(0)}%`,
        icon: <RobotOutlined />, color: '#a855f7',
      },
      {
        title: '安全指标', value: `${m.collision_avoided}`,
        suffix: `死锁 ${m.deadlock_count} · 拥堵 ${m.congestion_count}`,
        icon: <SafetyCertificateOutlined />, color: '#f59e0b',
      },
      {
        title: '能源消耗', value: `${m.energy.toFixed(1)} kWh`,
        suffix: `开放告警 ${m.alerts_open}`,
        icon: <ThunderboltOutlined />, color: '#ef4444',
      },
    ];
  }, [m]);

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
          <h1 className="page-header-title">数据看板</h1>
          <p className="page-header-description">项目「{activeProject?.name}」的实时运营、设备、安全与能源指标（来自最新仿真运行）。</p>
        </div>
        <div className="page-header-actions">
          {m?.latest_run_id && (
            <Tag color={m.latest_run_status === 'completed' ? 'success' : 'processing'}>
              最新运行 {m.latest_run_status}
            </Tag>
          )}
          <Button icon={<ExperimentOutlined />} onClick={() => navigate(`/report?projectId=${encodeURIComponent(activeProjectId)}`)}>
            查看运行报告
          </Button>
        </div>
      </div>

      {loading ? <Skeleton active paragraph={{ rows: 6 }} /> : (
        <>
          <div className="kpi-grid" style={{ marginTop: 8 }}>
            {kpis.map((kpi) => (
              <Card key={kpi.title} className="app-card kpi-card-item" style={{ marginBottom: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div>
                    <div style={{ fontSize: 12, color: '#64748b', fontWeight: 500 }}>{kpi.title}</div>
                    <div style={{ fontSize: 26, fontWeight: 700, color: '#172033', marginTop: 4 }}>{kpi.value}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 4 }}>{kpi.suffix}</div>
                  </div>
                  <div style={{ fontSize: 36, color: kpi.color, opacity: 0.75 }}>{kpi.icon}</div>
                </div>
              </Card>
            ))}
          </div>

          <Row gutter={16} style={{ marginTop: 16 }}>
            <Col span={8}>
              <Card className="app-card" title="运营概览" extra={<ArrowUpOutlined style={{ color: '#22c55e' }} />}>
                <div className="dash-metrics" style={{ display: 'grid', gap: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}><span style={{ color: '#64748b' }}>订单总量</span><b>{m?.orders_total}</b></div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}><span style={{ color: '#64748b' }}>订单完成</span><b>{m?.orders_completed}</b></div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}><span style={{ color: '#64748b' }}>吞吐量</span><b>{m?.throughput_per_hour} 件/h</b></div>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}><span style={{ color: '#64748b' }}>开放告警</span><b style={{ color: (m?.alerts_open ?? 0) > 0 ? '#ef4444' : '#22c55e' }}>{m?.alerts_open}</b></div>
                </div>
              </Card>
            </Col>
            <Col span={8}>
              <Card className="app-card" title="设备效率">
                <Statistic title="AGV 利用率" value={(m?.device_utilization ?? 0) * 100} suffix="%" precision={1} />
                <Statistic title="AGV 空驶率" value={(m?.agv_idle_rate ?? 0) * 100} suffix="%" precision={1} style={{ marginTop: 16 }} />
                <Statistic title="机械臂利用率" value={(m?.arm_utilization_rate ?? 0) * 100} suffix="%" precision={1} style={{ marginTop: 16 }} />
              </Card>
            </Col>
            <Col span={8}>
              <Card className="app-card" title="安全与能源">
                <Statistic title="碰撞避免次数" value={m?.collision_avoided ?? 0} />
                <Statistic title="死锁次数" value={m?.deadlock_count ?? 0} style={{ marginTop: 16 }} />
                <Statistic title="能耗" value={m?.energy ?? 0} suffix="kWh" precision={2} style={{ marginTop: 16 }} />
              </Card>
            </Col>
          </Row>
        </>
      )}
    </div>
  );
}
