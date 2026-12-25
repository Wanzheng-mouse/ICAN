import { useEffect, useMemo, useState } from 'react';
import {
  AimOutlined,
  ApartmentOutlined,
  ArrowLeftOutlined,
  CheckCircleFilled,
  CloseOutlined,
  ExclamationCircleFilled,
  FileTextOutlined,
  HistoryOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  RobotOutlined,
  SaveOutlined,
  SlidersOutlined,
  SwapOutlined,
  SyncOutlined,
  ThunderboltOutlined,
  UnorderedListOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import { App, Button, Empty, InputNumber, Modal, Progress, Select, Tabs, Tag, Tooltip } from 'antd';
import { Background, Controls, Handle, Position, ReactFlow } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { SectionCard, TaskStatusTag } from '@/components';
import { useNavigate } from 'react-router-dom';
import { useAppStore } from '@/stores/useAppStore';
import { useProjectStore } from '@/stores/useProjectStore';
import {
  useActiveSimulationRun,
  useExecuteOrchestration,
  useOrchestrationAgents,
  useOrchestrationBranches,
  useOrchestrationEvents,
  useOrchestrationFlowEdges,
  useOrchestrationFlowNodes,
  useOrchestrationGoal,
  useOrchestrationQueue,
  useOrchestrationRobots,
  useOrchestrationStrategy,
  useProjectSimulations,
  useProjectStrategies,
  useUpdateOrchestrationStrategy,
  type OrchestrationStrategyParams,
} from '@/api/modules';
import { chargeSimulationRobot, reassignSimulationTask } from '@/api/modules/simulationApi';
import type { Agent, Task } from '@ican/contracts';
import './index.css';

const statusMap = {
  completed: { color: '#4e8c6e', bg: '#f2f8f5', border: '#c1dbcd', text: '已完成' },
  running: { color: '#a2704e', bg: '#faf3ea', border: '#e3cbb1', text: '进行中' },
  pending: { color: '#8a7c70', bg: '#f8f4ef', border: '#e3d9cd', text: '待执行' },
  abnormal: { color: '#be6156', bg: '#fbf1f0', border: '#e8c2bd', text: '异常' },
  monitoring: { color: '#c48f3d', bg: '#fbf6ec', border: '#ead3ad', text: '监控中' },
} as const;

const roleColors: Record<Agent['role'], string> = {
  dispatch: '#b5835f',
  navigation: '#6b8896',
  operation: '#8e7688',
  energy: '#4e8c6e',
  safety: '#be6156',
  evaluation: '#c49644',
  report: '#a87076',
};

const runStatusMeta: Record<string, { label: string; className: string }> = {
  running: { label: '运行中', className: 'orch-pill orch-pill--running' },
  paused: { label: '已暂停', className: 'orch-pill orch-pill--pending' },
  finished: { label: '已完成', className: 'orch-pill orch-pill--done' },
  completed: { label: '已完成', className: 'orch-pill orch-pill--done' },
  created: { label: '待启动', className: 'orch-pill orch-pill--pending' },
  draft: { label: '草稿', className: 'orch-pill orch-pill--pending' },
};

const robotStateLabel: Record<string, string> = {
  moving: '移动中',
  busy: '作业中',
  loading: '装载中',
  unloading: '卸载中',
  charging: '充电中',
  idle: '空闲',
  error: '异常',
  fault: '故障',
};

const defaultAllocationOptions = [
  '负载与距离加权',
  '最短路径优先',
  '低电量均衡优先',
  '工位队列均衡',
];

const defaultPriorityOptions = [
  '订单优先级 + 截止时间',
  '先到先服务 (FIFO)',
  '出库履约优先',
  '异常重试抢占',
];

const taskTypeLabel: Record<Task['type'], string> = {
  pick: '拣选出库',
  pack: '收货上架',
  move: '转运调度',
  charge: '充电任务',
};

function CustomNode({ data }: { data: Record<string, unknown> }) {
  const d = data as {
    label: string;
    index: number;
    status: keyof typeof statusMap;
    description: string;
    selected?: boolean;
    sourcePos?: Position;
    targetPos?: Position;
  };
  const s = statusMap[d.status] ?? statusMap.pending;
  return (
    <div
      className={`flow-custom-node ${d.selected ? 'flow-custom-node--selected' : ''}`}
      style={{
        background: s.bg,
        border: `${d.selected ? 2 : 1.5}px solid ${d.selected ? '#8d5e40' : s.border}`,
        color: d.status === 'pending' ? '#7a6c60' : '#2f2620',
      }}
    >
      <Handle
        type="target"
        position={d.targetPos ?? Position.Left}
        style={{ background: '#b5835f', width: 7, height: 7, border: '1.5px solid #fff' }}
      />
      <Handle
        type="source"
        position={d.sourcePos ?? Position.Right}
        style={{ background: '#b5835f', width: 7, height: 7, border: '1.5px solid #fff' }}
      />
      <div className="flow-node-header">
        <span className="flow-node-index" style={{ background: s.color, color: '#fff' }}>
          {d.index}
        </span>
        <span className="flow-node-label">{d.label}</span>
        {d.status === 'running' && <SyncOutlined spin style={{ color: '#a2704e', fontSize: 12 }} />}
        {d.status === 'abnormal' && <ExclamationCircleFilled style={{ color: '#be6156', fontSize: 13 }} />}
      </div>
      <div className="flow-node-desc">{d.description}</div>
      <div className="flow-node-status" style={{ color: s.color }}>
        {d.status === 'completed' && '● '}
        {d.status === 'running' && '◉ '}
        {d.status === 'monitoring' && '◈ '}
        {d.status === 'abnormal' && '▲ '}
        {d.status === 'pending' && '○ '}
        {s.text}
      </div>
    </div>
  );
}

const nodeTypes = { custom: CustomNode };

const serpentineHandles: Record<string, { source: Position; target: Position }> = {
  understand: { target: Position.Left, source: Position.Right },
  plan: { target: Position.Left, source: Position.Right },
  schedule: { target: Position.Left, source: Position.Right },
  navigate: { target: Position.Left, source: Position.Bottom },
  execute: { target: Position.Top, source: Position.Left },
  evaluate: { target: Position.Right, source: Position.Left },
  report: { target: Position.Right, source: Position.Left },
};

export default function Orchestration() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const activeProjectId = useProjectStore((state) => state.activeProjectId);
  const storeSimId = useAppStore((state) => state.currentSimulationId);
  const setProjectContext = useAppStore((state) => state.setProjectContext);

  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [queueFilter, setQueueFilter] = useState('all');
  const [selectedAgentRole, setSelectedAgentRole] = useState<Agent['role'] | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [bottomTab, setBottomTab] = useState<string>('queue');
  const [strategyDraft, setStrategyDraft] = useState<OrchestrationStrategyParams | null>(null);
  const [strategyDirty, setStrategyDirty] = useState(false);
  const [selectedStrategyVersionId, setSelectedStrategyVersionId] = useState<string | undefined>(undefined);

  // Task reassign modal state
  const [reassignTask, setReassignTask] = useState<Task | null>(null);
  const [reassignRobotId, setReassignRobotId] = useState<string | undefined>(undefined);
  const [reassignPriority, setReassignPriority] = useState<number>(2);
  const [reassignSubmitting, setReassignSubmitting] = useState(false);
  const [chargingRobotId, setChargingRobotId] = useState<string | null>(null);

  // Resolve active simulation run automatically
  const { data: projectSimulations } = useProjectSimulations(activeProjectId);
  const { data: activeRun } = useActiveSimulationRun(activeProjectId);
  const { data: strategyVersions } = useProjectStrategies(activeProjectId);

  const simulationId = useMemo(() => {
    if (selectedRunId) return selectedRunId;
    if (storeSimId && (!projectSimulations || projectSimulations.some((s) => s.id === storeSimId))) {
      return storeSimId;
    }
    return activeRun?.id ?? projectSimulations?.[0]?.id ?? null;
  }, [selectedRunId, storeSimId, activeRun?.id, projectSimulations]);

  const currentRun = useMemo(() => {
    if (!simulationId) return null;
    if (activeRun?.id === simulationId) return activeRun;
    return projectSimulations?.find((s) => s.id === simulationId) ?? null;
  }, [simulationId, activeRun, projectSimulations]);

  const isRunning = currentRun?.status === 'running';
  const pollMs = isRunning ? 4000 : false;

  // ===== 领域 API 接入 =====
  const { data: flowNodes } = useOrchestrationFlowNodes(simulationId, pollMs);
  const { data: flowEdges } = useOrchestrationFlowEdges();
  const { data: goal } = useOrchestrationGoal(activeProjectId);
  const { data: branchesData } = useOrchestrationBranches(simulationId, pollMs);
  const { data: agentsData } = useOrchestrationAgents(simulationId, pollMs);
  const queueQuery = useOrchestrationQueue(simulationId, pollMs);
  const { data: queueData } = queueQuery;
  const strategyQuery = useOrchestrationStrategy(simulationId);
  const { data: strategy } = strategyQuery;
  const robotsQuery = useOrchestrationRobots(simulationId, pollMs);
  const eventsQuery = useOrchestrationEvents(simulationId, activeProjectId, pollMs);

  const updateStrategyMutation = useUpdateOrchestrationStrategy();
  const executeOrchestration = useExecuteOrchestration();

  // Sync draft when server strategy updates (unless user has unsaved edits)
  useEffect(() => {
    if (strategy && !strategyDirty) {
      setStrategyDraft(strategy);
    }
  }, [strategy, strategyDirty]);

  // Reset local draft when switching runs
  useEffect(() => {
    setStrategyDirty(false);
    setSelectedNodeId(null);
  }, [simulationId]);

  const activeDraft: OrchestrationStrategyParams = strategyDraft ?? {
    taskAllocation: '负载与距离加权',
    priorityRule: '订单优先级 + 截止时间',
    congestionFactor: 0.65,
    retryCount: 3,
    chargeThreshold: 20,
    timeoutSec: 30,
  };

  const patchDraft = <K extends keyof OrchestrationStrategyParams>(key: K, value: OrchestrationStrategyParams[K]) => {
    setStrategyDirty(true);
    setStrategyDraft((prev) => ({ ...(prev ?? activeDraft), [key]: value }));
  };

  const handleRunChange = (runId: string) => {
    setSelectedRunId(runId);
    setProjectContext({ projectId: activeProjectId ?? undefined, simulationId: runId });
  };

  const handleSaveStrategy = () => {
    if (!simulationId) {
      message.warning('请先选择或创建仿真运行实例');
      return;
    }
    updateStrategyMutation.mutate(
      {
        simulation_id: simulationId,
        taskAllocation: activeDraft.taskAllocation,
        priorityRule: activeDraft.priorityRule,
        congestionFactor: activeDraft.congestionFactor,
        retryCount: activeDraft.retryCount,
        chargeThreshold: activeDraft.chargeThreshold,
        timeoutSec: activeDraft.timeoutSec,
      },
      {
        onSuccess: () => {
          setStrategyDirty(false);
          message.success('策略参数已保存并注入当前仿真调度器');
        },
        onError: () => message.error('策略参数保存失败'),
      },
    );
  };

  const handleExecute = (action: 'dispatch' | 'replan' | 'apply_strategy' = 'dispatch', extra?: Record<string, unknown>) => {
    if (!simulationId && action !== 'dispatch') {
      message.warning('请先绑定一个仿真运行');
      return;
    }
    executeOrchestration.mutate(
      {
        action,
        parameters: activeDraft,
        project_id: activeProjectId,
        simulation_id: simulationId,
        ...extra,
      },
      {
        onSuccess: (res) => {
          if (res.status === 'error' || res.error) {
            message.error(res.error || '编排执行失败');
            return;
          }
          setStrategyDirty(false);
          const firstReason = res.decisions?.[0]?.reason;
          message.success(firstReason ? `执行成功：${firstReason}` : '编排指令已下发并写入审计日志');
          void queueQuery.refetch();
          void robotsQuery.refetch();
          void eventsQuery.refetch();
          void strategyQuery.refetch();
        },
        onError: () => message.error('启动编排失败，请检查服务状态'),
      },
    );
  };

  const handleOpenReassign = (task: Task) => {
    setReassignTask(task);
    setReassignRobotId(task.assignedRobotId && task.assignedRobotId !== '—' ? task.assignedRobotId : undefined);
    setReassignPriority(task.priority === 'high' ? 1 : task.priority === 'low' ? 4 : 2);
  };

  const handleConfirmReassign = async () => {
    if (!simulationId || !reassignTask) return;
    setReassignSubmitting(true);
    try {
      await reassignSimulationTask(simulationId, reassignTask.id, reassignRobotId, reassignPriority);
      message.success(`任务 ${reassignTask.id} 已改派`);
      setReassignTask(null);
      void queueQuery.refetch();
      void eventsQuery.refetch();
    } catch {
      message.error('改派任务失败，请确认该任务仍可调度');
    } finally {
      setReassignSubmitting(false);
    }
  };

  const handleForceCharge = async (robotId: string) => {
    if (!simulationId) return;
    setChargingRobotId(robotId);
    try {
      await chargeSimulationRobot(simulationId, robotId);
      message.success(`已向 ${robotId} 下发强制充电指令`);
      void robotsQuery.refetch();
      void eventsQuery.refetch();
    } catch {
      message.error(`向 ${robotId} 下发充电指令失败`);
    } finally {
      setChargingRobotId(null);
    }
  };

  const initialNodes = useMemo(
    () =>
      (flowNodes ?? []).map((n) => {
        const handles = serpentineHandles[n.id] ?? { source: Position.Right, target: Position.Left };
        return {
          id: n.id,
          type: 'custom',
          position: { x: n.x, y: n.y },
          data: {
            label: n.label,
            index: n.index,
            status: n.status,
            description: n.description,
            agentRole: n.agentRole,
            selected: selectedNodeId === n.id,
            sourcePos: handles.source,
            targetPos: handles.target,
          },
        };
      }),
    [flowNodes, selectedNodeId],
  );

  const initialEdges = useMemo(
    () =>
      (flowEdges ?? []).map((e) => ({
        id: `${e.from}-${e.to}`,
        source: e.from,
        target: e.to,
        animated: Boolean(e.isAbnormal || isRunning),
        style: {
          stroke: e.isAbnormal ? '#be6156' : isRunning ? '#b5835f' : '#c6b4a1',
          strokeWidth: e.isAbnormal ? 2 : 1.75,
          strokeDasharray: e.dashed ? '5,4' : undefined,
        },
        type: 'smoothstep',
      })),
    [flowEdges, isRunning],
  );

  const branches = branchesData ?? [];
  const agents = agentsData ?? [];
  const queue = queueData ?? [];
  const robots = robotsQuery.data ?? [];
  const events = eventsQuery.data ?? [];

  const selectedNode = useMemo(
    () => (flowNodes ?? []).find((n) => n.id === selectedNodeId) ?? null,
    [flowNodes, selectedNodeId],
  );

  const selectedNodeAgent = useMemo(
    () => (selectedNode?.agentRole ? agents.find((a) => a.role === selectedNode.agentRole) ?? null : null),
    [agents, selectedNode],
  );

  const filteredQueue = useMemo(() => {
    let list = queueFilter === 'all' ? queue : queue.filter((task) => task.status === queueFilter);
    if (selectedAgentRole === 'energy') {
      list = list.filter((t) => t.type === 'charge');
    } else if (selectedAgentRole === 'safety') {
      list = list.filter((t) => t.status === 'abnormal');
    } else if (selectedAgentRole === 'operation') {
      list = list.filter((t) => t.type === 'pick' || t.type === 'pack');
    }
    return list;
  }, [queue, queueFilter, selectedAgentRole]);

  const queueStats = useMemo(
    () => ({
      total: queue.length,
      running: queue.filter((t) => t.status === 'running').length,
      pending: queue.filter((t) => t.status === 'pending').length,
      completed: queue.filter((t) => t.status === 'completed').length,
      abnormal: queue.filter((t) => t.status === 'abnormal').length,
    }),
    [queue],
  );

  const statusBadge = runStatusMeta[currentRun?.status ?? ''] ?? { label: '未绑定仿真', className: 'orch-pill orch-pill--pending' };
  const allocationOptions = (strategy?.allocationOptions ?? defaultAllocationOptions).map((v) => ({ value: v, label: v }));
  const priorityOptions = (strategy?.priorityRuleOptions ?? defaultPriorityOptions).map((v) => ({ value: v, label: v }));
  const runOptions = (projectSimulations ?? []).map((s) => ({
    value: s.id,
    label: `${s.id.slice(0, 8)} · ${runStatusMeta[s.status]?.label ?? s.status}`,
  }));

  const strategyVersionOptions = (strategyVersions ?? []).map((sv) => {
    const id = String(sv.id ?? '');
    const version = String(sv.version ?? '?');
    const name = String(sv.name ?? '进化策略');
    const status = String(sv.status ?? '');
    return { value: id, label: `V${version} · ${name}${status === 'ACTIVE' ? '（当前生效）' : ''}` };
  });

  return (
    <div className="orchestration-page">
      {/* 顶部标题与编排控制条 */}
      <div className="orch-header">
        <div className="orch-header-left">
          <div className="orch-title-row">
            <Button
              type="text"
              className="back-link"
              icon={<ArrowLeftOutlined />}
              aria-label="返回上一页"
              onClick={() => navigate(-1)}
            />
            <h1 className="orch-title">任务编排 / 智能体协同</h1>
            <span className={statusBadge.className}>{executeOrchestration.isPending ? '下发中…' : statusBadge.label}</span>
          </div>
          <p className="orch-subtitle">
            绑定仿真运行、调节多智能体调度策略、重排异常任务并实时追踪编排决策日志
          </p>
        </div>

        <div className="orch-header-right">
          {runOptions.length > 0 && (
            <Select
              size="middle"
              value={simulationId ?? undefined}
              onChange={handleRunChange}
              options={runOptions}
              placeholder="选择仿真运行"
              style={{ minWidth: 196 }}
            />
          )}
          <Button
            icon={<SyncOutlined />}
            loading={executeOrchestration.isPending}
            disabled={!simulationId}
            onClick={() => handleExecute('replan')}
          >
            重排异常任务
          </Button>
          <Button
            icon={<PlayCircleOutlined />}
            onClick={() => navigate('/simulation')}
          >
            进入仿真空间
          </Button>
          <Button
            type="primary"
            loading={executeOrchestration.isPending}
            icon={<ThunderboltOutlined />}
            onClick={() => handleExecute('dispatch')}
          >
            启动执行
          </Button>
        </div>
      </div>

      {/* 顶部运行概览 KPI 条 */}
      <div className="orch-kpi-strip">
        <div className="orch-kpi-item">
          <span className="orch-kpi-label">在线智能体</span>
          <span className="orch-kpi-value num-font">
            {agents.filter((a) => a.status === 'running').length} / {agents.length || 7}
          </span>
        </div>
        <div className="orch-kpi-item">
          <span className="orch-kpi-label">任务总览</span>
          <span className="orch-kpi-value num-font">
            {queueStats.total} <small>（运行 {queueStats.running} / 待发 {queueStats.pending}）</small>
          </span>
        </div>
        <div className="orch-kpi-item">
          <span className="orch-kpi-label">已完成 / 异常</span>
          <span className="orch-kpi-value num-font">
            <span style={{ color: '#4e8c6e' }}>{queueStats.completed}</span>
            {' / '}
            <span style={{ color: queueStats.abnormal ? '#be6156' : '#8a7c70' }}>{queueStats.abnormal}</span>
          </span>
        </div>
        <div className="orch-kpi-item">
          <span className="orch-kpi-label">在线 AGV 设备</span>
          <span className="orch-kpi-value num-font">
            {robots.length} 台
            {robots.length > 0 && (
              <small>（均电 {Math.round(robots.reduce((s, r) => s + r.battery, 0) / robots.length)}%）</small>
            )}
          </span>
        </div>
      </div>

      {/* 中部三栏核心工作区 */}
      <div className="orch-grid">
        {/* 左侧：任务目标 */}
        <div className="orch-left">
          <SectionCard
            title={
              <span className="orch-card-title">
                <AimOutlined className="orch-card-icon" /> 任务目标
              </span>
            }
          >
            <div className="goal-section">
              <div className="goal-label">用户需求（自然语言）</div>
              <div className="goal-text">{goal?.userRequirement ?? '—'}</div>
            </div>

            <div className="goal-section">
              <div className="goal-label">解析结果</div>
              <div className="parsed-list">
                <div className="parsed-row">
                  <CheckCircleFilled style={{ color: '#4e8c6e', marginTop: 3 }} />
                  <span className="parsed-label">核心目标</span>
                  <span className="parsed-val">{goal?.parsedResult.coreGoal ?? '—'}</span>
                </div>
                <div className="parsed-row">
                  <span className="parsed-dot" style={{ background: '#b5835f' }} />
                  <span className="parsed-label">约束条件</span>
                  <div className="parsed-val">
                    {(goal?.parsedResult.constraints ?? []).map((c: string) => (
                      <div key={c} className="parsed-constraint">· {c}</div>
                    ))}
                  </div>
                </div>
                <div className="parsed-row">
                  <span className="parsed-dot" style={{ background: '#be6156' }} />
                  <span className="parsed-label">优先级</span>
                  <Tag className={goal?.parsedResult.priority === 'high' ? 'orch-tag orch-tag--high' : 'orch-tag'}>
                    {goal?.parsedResult.priority === 'high' ? '高优先级' : '标准'}
                  </Tag>
                </div>
                <div className="parsed-row">
                  <span className="parsed-dot" style={{ background: '#6b8896' }} />
                  <span className="parsed-label">预计完成</span>
                  <span className="parsed-val">{goal?.parsedResult.expectedFinish ?? '—'}</span>
                </div>
              </div>
            </div>

            <div className="goal-section" style={{ marginBottom: 0 }}>
              <div className="goal-label">关联文件 ({goal?.uploadedFiles?.length ?? 0})</div>
              <div className="file-list">
                {(goal?.uploadedFiles ?? []).length === 0 ? (
                  <div className="orch-muted-hint">暂未上传参考文件，可在项目详情中补充。</div>
                ) : (
                  (goal?.uploadedFiles ?? []).map((f) => (
                    <div key={f.name} className="file-row">
                      <FileTextOutlined style={{ color: '#4e8c6e' }} />
                      <div className="file-info">
                        <div className="file-name">{f.name}</div>
                        <div className="file-size">{f.size}</div>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </SectionCard>
        </div>

        {/* 中央：协同工作流 */}
        <div className="orch-center">
          <SectionCard
            title={
              <span className="orch-card-title">
                <ApartmentOutlined className="orch-card-icon" /> 协同工作流
              </span>
            }
            extra={<span className="orch-extra-hint">点击节点查看负责智能体与状态</span>}
            className="flow-card-wrapper"
          >
            <div className="flow-wrapper">
              {initialNodes.length === 0 ? (
                <div className="orch-empty-wrap">
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂未生成协同工作流，请先选择项目或启动仿真" />
                </div>
              ) : (
                <ReactFlow
                  nodes={initialNodes}
                  edges={initialEdges}
                  nodeTypes={nodeTypes}
                  fitView
                  fitViewOptions={{ padding: 0.16 }}
                  nodesDraggable={false}
                  nodesConnectable={false}
                  onNodeClick={(_, node) => setSelectedNodeId(node.id)}
                  onPaneClick={() => setSelectedNodeId(null)}
                  proOptions={{ hideAttribution: true }}
                  minZoom={0.5}
                  maxZoom={1.5}
                >
                  <Background color="#e5d9ca" gap={20} />
                  <Controls showInteractive={false} />
                </ReactFlow>
              )}
            </div>

            {selectedNode && (
              <div className="flow-node-inspector">
                <div className="inspector-head">
                  <span className="inspector-title">
                    阶段 {selectedNode.index} · {selectedNode.label}
                  </span>
                  <span className="orch-tag">{statusMap[selectedNode.status]?.text ?? selectedNode.status}</span>
                  <Button
                    type="text"
                    size="small"
                    icon={<CloseOutlined />}
                    onClick={() => setSelectedNodeId(null)}
                    style={{ marginLeft: 'auto' }}
                  />
                </div>
                <div className="inspector-body">
                  <span>{selectedNode.description}</span>
                  {selectedNodeAgent && (
                    <span className="inspector-agent">
                      主责智能体：<b>{selectedNodeAgent.name}</b>（负载 {selectedNodeAgent.load}% · 延迟 {selectedNodeAgent.latency}ms）
                    </span>
                  )}
                </div>
              </div>
            )}

            {branches.length > 0 && (
              <div className="flow-branch-strip">
                <div className="branch-strip-label">
                  <WarningOutlined style={{ color: '#c48f3d' }} /> 异常恢复分支
                </div>
                <div className="branch-strip-items">
                  {branches.map((b) => (
                    <div key={b.title} className={`branch-chip ${(b.triggerCount ?? 0) > 0 ? 'branch-chip--active' : ''}`}>
                      <span>{b.title}</span>
                      {typeof b.triggerCount === 'number' && (
                        <b className="num-font">{b.triggerCount}</b>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </SectionCard>
        </div>

        {/* 右侧：智能体列表 */}
        <div className="orch-right">
          <SectionCard
            title={
              <span className="orch-card-title">
                <RobotOutlined className="orch-card-icon" /> 智能体列表
              </span>
            }
            extra={
              selectedAgentRole ? (
                <Button type="link" size="small" style={{ padding: 0 }} onClick={() => setSelectedAgentRole(null)}>
                  清除筛选
                </Button>
              ) : (
                <span className="orch-extra-hint">点击联动筛选</span>
              )
            }
            bodyHeight={510}
          >
            <div className="orch-agent-list">
              {agents.length === 0 ? (
                <div className="orch-empty-wrap">
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无在线智能体" />
                </div>
              ) : (
                agents.map((a) => {
                  const selected = selectedAgentRole === a.role;
                  return (
                    <button
                      type="button"
                      key={a.id}
                      className={`orch-agent-card ${selected ? 'orch-agent-card--selected' : ''}`}
                      onClick={() => setSelectedAgentRole(selected ? null : a.role)}
                    >
                      <div className="orch-agent-header">
                        <div className="orch-agent-name">
                          <span className="agent-role-dot" style={{ background: roleColors[a.role] }} />
                          <span className="agent-name-text">{a.name}</span>
                          {a.isPrimary && <span className="primary-mini-tag">主控</span>}
                        </div>
                        <span
                          className={`orch-agent-status ${
                            a.status === 'running' ? 'is-running' : a.status === 'fault' ? 'is-fault' : 'is-paused'
                          }`}
                        >
                          {a.status === 'running' ? '运行中' : a.status === 'fault' ? '异常' : '待命'}
                        </span>
                      </div>
                      <div className="orch-agent-stats">
                        <span>负载 <b className="num-font">{a.load}%</b></span>
                        <span>延迟 <b className="num-font">{a.latency}ms</b></span>
                        <span>成功率 <b className="num-font">{a.successRate}%</b></span>
                      </div>
                      {a.details?.slice(1, 3).length > 0 && (
                        <div className="orch-agent-details">
                          {a.details.slice(1, 3).map((d) => (
                            <span key={d.label}>{d.label}：{d.value}</span>
                          ))}
                        </div>
                      )}
                      {a.sparkline.length > 1 && (
                        <svg viewBox="0 0 200 26" width="100%" height="26" className="agent-spark-mini">
                          <polyline
                            fill="none"
                            stroke={roleColors[a.role]}
                            strokeWidth="1.6"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            points={a.sparkline
                              .map((v, i) => `${(i / (a.sparkline.length - 1)) * 200},${24 - (v / 100) * 20}`)
                              .join(' ')}
                          />
                        </svg>
                      )}
                    </button>
                  );
                })
              )}
            </div>
          </SectionCard>
        </div>
      </div>

      {/* 底部：任务队列 / 设备速览 / 决策日志 + 可编辑策略参数 */}
      <div className="orch-bottom-grid">
        <SectionCard
          title={
            <span className="orch-card-title">
              <UnorderedListOutlined className="orch-card-icon" /> 协同执行明细
            </span>
          }
          extra={
            bottomTab === 'queue' ? (
              <div className="queue-tabs" aria-label="任务状态筛选">
                {[
                  ['all', `全部 ${queueStats.total}`],
                  ['running', `进行中 ${queueStats.running}`],
                  ['pending', `待执行 ${queueStats.pending}`],
                  ['completed', `已完成 ${queueStats.completed}`],
                  ['abnormal', `异常 ${queueStats.abnormal}`],
                ].map(([value, label]) => (
                  <Button
                    key={value}
                    size="small"
                    type={queueFilter === value ? 'primary' : 'text'}
                    onClick={() => setQueueFilter(value)}
                  >
                    {label}
                  </Button>
                ))}
                <Button
                  size="small"
                  type="text"
                  icon={<ReloadOutlined />}
                  loading={queueQuery.isRefetching}
                  aria-label="刷新任务队列"
                  onClick={() => void queueQuery.refetch()}
                />
              </div>
            ) : (
              <Button
                size="small"
                type="text"
                icon={<ReloadOutlined />}
                onClick={() => {
                  void robotsQuery.refetch();
                  void eventsQuery.refetch();
                }}
              >
                刷新
              </Button>
            )
          }
        >
          <Tabs
            activeKey={bottomTab}
            onChange={setBottomTab}
            size="small"
            className="orch-detail-tabs"
            items={[
              {
                key: 'queue',
                label: `任务队列 (${filteredQueue.length})`,
                children: (
                  <div className="queue-table-scroll">
                    <div className="queue-table">
                      <div className="queue-header">
                        <div>任务 ID</div>
                        <div>类型</div>
                        <div>执行设备</div>
                        <div>路径站点</div>
                        <div>优先级</div>
                        <div>状态</div>
                        <div>进度</div>
                        <div style={{ textAlign: 'right' }}>操作</div>
                      </div>
                      {filteredQueue.length === 0 ? (
                        <div className="orch-empty-wrap orch-empty-compact">
                          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前筛选条件下暂无任务记录" />
                        </div>
                      ) : (
                        filteredQueue.slice(0, 40).map((t) => {
                          const routeText =
                            t.fromStationId && t.toStationId
                              ? `${t.fromStationId} → ${t.toStationId}`
                              : t.toStationId ?? t.fromStationId ?? '—';
                          return (
                            <div key={t.id} className="queue-row">
                              <div className="num-font queue-id-cell" title={t.id}>{t.id}</div>
                              <div>{taskTypeLabel[t.type] ?? '转运调度'}</div>
                              <div className="num-font">{t.assignedRobotId || '—'}</div>
                              <div className="queue-route-cell" title={routeText}>{routeText}</div>
                              <div>
                                <span className={`orch-tag ${t.priority === 'high' ? 'orch-tag--high' : ''}`}>
                                  {t.priority === 'high' ? '高' : t.priority === 'low' ? '低' : '中'}
                                </span>
                              </div>
                              <div><TaskStatusTag status={t.status} /></div>
                              <div>
                                <div className="queue-progress">
                                  <div className="queue-progress-bg">
                                    <div
                                      className="queue-progress-fill"
                                      style={{
                                        width: `${t.progress}%`,
                                        background: t.status === 'abnormal' ? '#be6156' : '#b5835f',
                                      }}
                                    />
                                  </div>
                                  <span className="num-font queue-progress-val">{t.progress}%</span>
                                </div>
                              </div>
                              <div style={{ textAlign: 'right' }}>
                                <Tooltip title={t.status === 'completed' ? '已完成任务无需改派' : '改派设备或调整优先级'}>
                                  <Button
                                    type="link"
                                    size="small"
                                    icon={<SwapOutlined />}
                                    disabled={!simulationId || t.status === 'completed'}
                                    onClick={() => handleOpenReassign(t)}
                                  >
                                    改派
                                  </Button>
                                </Tooltip>
                              </div>
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>
                ),
              },
              {
                key: 'robots',
                label: `设备调度 (${robots.length})`,
                children: robots.length === 0 ? (
                  <div className="orch-empty-wrap orch-empty-compact">
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="绑定仿真运行后可查看并调度 AGV" />
                  </div>
                ) : (
                  <div className="orch-robot-grid">
                    {robots.map((r) => (
                      <div key={r.id} className="orch-robot-card">
                        <div className="orch-robot-head">
                          <span className="orch-robot-name">{r.name}</span>
                          <span className={`orch-agent-status ${r.state === 'charging' ? 'is-running' : r.battery < 25 ? 'is-fault' : 'is-paused'}`}>
                            {robotStateLabel[r.state.toLowerCase()] ?? r.state}
                          </span>
                        </div>
                        <div className="orch-robot-battery">
                          <span>电量</span>
                          <Progress
                            percent={Math.round(r.battery)}
                            size="small"
                            strokeColor={r.battery < 25 ? '#be6156' : r.battery < 50 ? '#c48f3d' : '#4e8c6e'}
                            style={{ flex: 1, margin: 0 }}
                          />
                        </div>
                        <div className="orch-robot-foot">
                          <span className="orch-robot-task">{r.currentTaskId ? `任务 ${r.currentTaskId}` : '当前空闲'}</span>
                          <Button
                            size="small"
                            loading={chargingRobotId === r.id}
                            disabled={r.state.toLowerCase() === 'charging'}
                            onClick={() => void handleForceCharge(r.id)}
                          >
                            强制充电
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                ),
              },
              {
                key: 'events',
                label: `编排日志 (${events.length})`,
                children: events.length === 0 ? (
                  <div className="orch-empty-wrap orch-empty-compact">
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无编排决策与运行事件" />
                  </div>
                ) : (
                  <div className="orch-event-list">
                    {events.map((ev, idx) => (
                      <div key={`${ev.source}-${ev.timeLabel}-${idx}`} className="orch-event-row">
                        <HistoryOutlined style={{ color: '#b5835f', marginTop: 3 }} />
                        <span className="orch-event-cat">{ev.category}</span>
                        <span className="orch-event-msg">{ev.message}</span>
                        <span className="orch-event-time num-font">{ev.timeLabel}</span>
                      </div>
                    ))}
                  </div>
                ),
              },
            ]}
          />
        </SectionCard>

        {/* 可编辑策略参数与进化版本联动 */}
        <SectionCard
          title={
            <span className="orch-card-title">
              <SlidersOutlined className="orch-card-icon" /> 策略参数
            </span>
          }
          extra={strategyDirty ? <span className="orch-dirty-pill">有未保存修改</span> : null}
        >
          <div className="strategy-grid">
            <div className="strategy-row">
              <span className="strategy-label">任务分配策略</span>
              <Select
                size="small"
                value={activeDraft.taskAllocation}
                disabled={!simulationId}
                options={allocationOptions}
                onChange={(val) => patchDraft('taskAllocation', val)}
                style={{ width: 176 }}
              />
            </div>
            <div className="strategy-row">
              <span className="strategy-label">优先级规则</span>
              <Select
                size="small"
                value={activeDraft.priorityRule}
                disabled={!simulationId}
                options={priorityOptions}
                onChange={(val) => patchDraft('priorityRule', val)}
                style={{ width: 204 }}
              />
            </div>
            <div className="strategy-row">
              <span className="strategy-label">拥堵惩罚系数</span>
              <InputNumber
                size="small"
                value={activeDraft.congestionFactor}
                disabled={!simulationId}
                min={0}
                max={2}
                step={0.05}
                onChange={(val) => patchDraft('congestionFactor', Number(val ?? 0.65))}
                style={{ width: 176 }}
              />
            </div>
            <div className="strategy-row">
              <span className="strategy-label">重试次数（次）</span>
              <InputNumber
                size="small"
                value={activeDraft.retryCount}
                disabled={!simulationId}
                min={0}
                max={10}
                onChange={(val) => patchDraft('retryCount', Number(val ?? 3))}
                style={{ width: 176 }}
              />
            </div>
            <div className="strategy-row">
              <span className="strategy-label">充电阈值（%）</span>
              <InputNumber
                size="small"
                value={activeDraft.chargeThreshold}
                disabled={!simulationId}
                min={5}
                max={80}
                onChange={(val) => patchDraft('chargeThreshold', Number(val ?? 20))}
                style={{ width: 176 }}
              />
            </div>
            <div className="strategy-row">
              <span className="strategy-label">异常超时（秒）</span>
              <InputNumber
                size="small"
                value={activeDraft.timeoutSec}
                disabled={!simulationId}
                min={5}
                max={300}
                onChange={(val) => patchDraft('timeoutSec', Number(val ?? 30))}
                style={{ width: 176 }}
              />
            </div>

            <div className="strategy-actions-row">
              <Button
                size="small"
                disabled={!strategyDirty}
                onClick={() => {
                  setStrategyDirty(false);
                  if (strategy) setStrategyDraft(strategy);
                }}
              >
                重置
              </Button>
              <Button
                size="small"
                type="primary"
                icon={<SaveOutlined />}
                loading={updateStrategyMutation.isPending}
                disabled={!simulationId}
                onClick={handleSaveStrategy}
              >
                保存并注入调度器
              </Button>
            </div>

            {strategyVersionOptions.length > 0 && (
              <div className="strategy-version-box">
                <div className="strategy-version-label">应用方案进化策略版本</div>
                <div className="strategy-version-row">
                  <Select
                    size="small"
                    placeholder="选择策略版本"
                    value={selectedStrategyVersionId}
                    onChange={setSelectedStrategyVersionId}
                    options={strategyVersionOptions}
                    style={{ flex: 1 }}
                  />
                  <Button
                    size="small"
                    disabled={!simulationId || !selectedStrategyVersionId}
                    loading={executeOrchestration.isPending}
                    onClick={() => handleExecute('apply_strategy', { strategy_id: selectedStrategyVersionId })}
                  >
                    激活应用
                  </Button>
                </div>
              </div>
            )}

            <div className="strategy-note">
              {simulationId
                ? '修改后点击「保存并注入调度器」会实时写入运行中仿真的调度器并记录审计日志；也可以一键激活方案进化产出的策略版本。'
                : '当前尚未绑定仿真运行，请先在项目中心或仿真空间启动一次仿真后再调节策略参数。'}
            </div>
          </div>
        </SectionCard>
      </div>

      {/* 任务改派弹窗 */}
      <Modal
        open={Boolean(reassignTask)}
        title={`改派任务 ${reassignTask?.id ?? ''}`}
        onCancel={() => setReassignTask(null)}
        onOk={() => void handleConfirmReassign()}
        confirmLoading={reassignSubmitting}
        okText="确认改派"
        cancelText="取消"
      >
        <div className="reassign-modal-body">
          <div className="reassign-field">
            <label>目标执行设备（留空则返回待派发队列）</label>
            <Select
              allowClear
              placeholder="选择目标 AGV"
              value={reassignRobotId}
              onChange={setReassignRobotId}
              options={robots.map((r) => ({
                value: r.id,
                label: `${r.name}（${robotStateLabel[r.state.toLowerCase()] ?? r.state} · 电量 ${Math.round(r.battery)}%）`,
              }))}
              style={{ width: '100%' }}
            />
          </div>
          <div className="reassign-field">
            <label>任务优先级（1 最高 · 5 最低）</label>
            <InputNumber min={1} max={5} value={reassignPriority} onChange={(v) => setReassignPriority(Number(v ?? 2))} style={{ width: '100%' }} />
          </div>
        </div>
      </Modal>
    </div>
  );
}
