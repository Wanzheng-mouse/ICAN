import { Button, Space } from 'antd';
import {
  CaretRightOutlined,
  PauseOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
  AlertOutlined,
  RobotOutlined,
  UnorderedListOutlined,
  FileDoneOutlined,
  DashboardOutlined,
} from '@ant-design/icons';

export interface ToolbarState {
  projectName?: string;
  /** 与后端 run.status 对齐（completed/stopped/error 不再折叠为 idle） */
  status: 'idle' | 'running' | 'paused' | 'completed' | 'stopped' | 'error' | 'injected';
  simTime?: number;
  agvCount?: number;
  taskCount?: number;
  /** 订单 / 机械臂 / 吞吐量（系统级重构新增） */
  orderCount?: number;
  armCount?: number;
  armWorking?: number;
  /** AGV 忙碌数 / 总数（明确 Label，避免单数字语义模糊） */
  agvBusy?: number;
  agvTotal?: number;
  agvOnline?: number;
  throughput?: number;
}

interface Props {
  state: ToolbarState;
  loading?: boolean;
  canControl?: boolean;
  canEvolve?: boolean;
  onStart?: () => void;
  onPause?: () => void;
  onReset?: () => void;
  onInjectAnomaly?: () => void;
  onEvolve?: () => void;
  onPlan?: () => void;
  onApplyTemplate?: () => void;
}

export function SimulationToolbar({
  state,
  loading = false,
  canControl = true,
  canEvolve = true,
  onStart,
  onPause,
  onReset,
  onInjectAnomaly,
  onEvolve,
  onPlan,
  onApplyTemplate,
}: Props) {
  const { projectName = '未选择项目', status, simTime = 0, agvCount = 0, taskCount = 0, orderCount, armCount, armWorking, throughput, agvBusy, agvTotal, agvOnline } = state;
  const mm = String(Math.floor(simTime / 60)).padStart(2, '0');
  const ss = String(simTime % 60).padStart(2, '0');

  const statusMeta =
    status === 'running'
      ? { cls: 'sim-status-running', text: '仿真运行中' }
      : status === 'paused'
        ? { cls: 'sim-status-paused', text: '仿真已暂停' }
        : status === 'completed'
          ? { cls: 'sim-status-completed', text: '仿真已完成' }
          : status === 'stopped'
            ? { cls: 'sim-status-idle', text: '仿真已停止' }
            : status === 'error'
              ? { cls: 'sim-status-error', text: '仿真异常' }
              : { cls: 'sim-status-idle', text: '仿真待机' };

  return (
    <div className="sim-toolbar">
      <div className="sim-toolbar-left">
        <div className="sim-project-block">
          <span className="sim-project-label">CURRENT SCENARIO</span>
          <span className="sim-project-name" title={projectName}>{projectName}</span>
        </div>
        <span className={`sim-status-badge ${statusMeta.cls}`}>
          <span className="sim-status-dot" />{statusMeta.text}
        </span>
        <span className="sim-stat-badge">
          <span className="sim-stat-time">T+{mm}:{ss}</span>
        </span>
        <span className="sim-stat-badge" title={`忙碌 ${agvBusy} / 在线 ${agvOnline} / 总数 ${agvTotal ?? agvCount}`}>
          <RobotOutlined style={{ color: '#94a8c2', fontSize: 12 }} />
          <span className="sim-stat-label">AGV</span>
          <span className="sim-stat-value">{agvBusy !== undefined && agvTotal !== undefined && agvTotal > 0 ? `${agvBusy} / ${agvTotal} Busy` : agvCount}</span>
        </span>
        <span className="sim-stat-badge">
          <UnorderedListOutlined style={{ color: '#94a8c2', fontSize: 12 }} />
          <span className="sim-stat-label">任务</span>
          <span className="sim-stat-value">{taskCount}</span>
        </span>
        {orderCount !== undefined && (
          <span className="sim-stat-badge">
            <FileDoneOutlined style={{ color: '#94a8c2', fontSize: 12 }} />
            <span className="sim-stat-label">订单</span>
            <span className="sim-stat-value">{orderCount}</span>
          </span>
        )}
        {armCount !== undefined && (
          <span className="sim-stat-badge" title={`忙碌 ${armWorking} / 总数 ${armCount}`}>
            <ThunderboltOutlined style={{ color: '#94a8c2', fontSize: 12 }} />
            <span className="sim-stat-label">机械臂</span>
            <span className="sim-stat-value">{armCount > 0 ? `${armWorking} / ${armCount}` : '0 / 0'}</span>
          </span>
        )}
        {throughput !== undefined && (
          <span className="sim-stat-badge">
            <DashboardOutlined style={{ color: '#94a8c2', fontSize: 12 }} />
            <span className="sim-stat-label">吞吐量</span>
            <span className="sim-stat-value">{throughput}件/h</span>
          </span>
        )}
      </div>

      <div className="sim-toolbar-right">
        <Space wrap size={6}>
          {status !== 'running' ? (
            <Button
              className="sim-btn-primary"
              icon={<CaretRightOutlined />}
              loading={loading}
              disabled={!canControl}
              onClick={onStart}
            >
              {status === 'completed' || status === 'stopped' || status === 'error'
                ? '重启（新批次）'
                : status === 'paused'
                  ? '继续仿真'
                  : '启动仿真'}
            </Button>
          ) : (
            <Button
              className="sim-btn-secondary"
              icon={<PauseOutlined />}
              loading={loading}
              disabled={!canControl}
              onClick={onPause}
            >
              暂停
            </Button>
          )}
          <Button className="sim-btn-secondary" icon={<ReloadOutlined />} loading={loading} disabled={!canControl} onClick={onReset}>
            重新运行
          </Button>
          <Button className="sim-btn-danger" icon={<AlertOutlined />} disabled={!canControl || status !== 'running'} onClick={onInjectAnomaly}>
            异常注入
          </Button>
          <Button className="sim-btn-secondary" icon={<ThunderboltOutlined />} disabled={!canEvolve} onClick={onEvolve}>
            方案进化
          </Button>
          <Button className="sim-btn-secondary" icon={<UnorderedListOutlined />} onClick={onPlan}>
            任务计划
          </Button>
          {onApplyTemplate && (
            <Button className="sim-btn-secondary" loading={loading} disabled={!canControl} onClick={onApplyTemplate}>
              黄金样板
            </Button>
          )}
        </Space>
      </div>
    </div>
  );
}
