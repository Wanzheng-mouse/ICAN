import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  ArrowRightOutlined,
  BulbOutlined,
  CheckCircleOutlined,
  ExperimentOutlined,
  PlayCircleOutlined,
  RocketOutlined,
  SwapOutlined,
} from '@ant-design/icons';
import { Alert, App, Button, Card, Col, Empty, Input, Progress, Row, Select, Skeleton, Space, Steps, Table, Tag } from 'antd';
import { EChart, SectionCard } from '@/components';
import {
  useActivateStrategy,
  useAIExplain,
  useApplyCandidate,
  useCancelEvolution,
  useCreateEvolutionExperiment,
  useEvolutionCandidates,
  useEvolutionExperiment,
  useEvolutionPareto,
  useParseIntent,
  usePauseEvolution,
  useProjectEvolutions,
  useProjectStrategies,
  useRecommend,
  useResumeEvolution,
  useRollbackStrategy,
  useStartEvolution,
} from '@/api/modules';
import { useActiveSimulationRun, useSimulationDetail } from '@/api/modules/simulationApi';
import { useAppStore } from '@/stores/useAppStore';
import { useProjectStore } from '@/stores/useProjectStore';
import { getApiErrorMessage } from '@/api/errorMessage';
import { useCan } from '@/utils/roleGuard';
import './index.css';

const fmtNum = (v: unknown, digits = 1): string => {
  if (v === undefined || v === null || Number.isNaN(Number(v))) return '—';
  return Number(v).toFixed(digits);
};
const pct = (v: unknown): string => {
  if (v === undefined || v === null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return `${Math.round(n > 1.5 ? n : n * 100)}%`;
};
const str = (v: unknown): string => (v === undefined || v === null ? '' : String(v));
const num = (v: unknown): number => {
  const n = Number(v);
  return Number.isNaN(n) ? 0 : n;
};

const CANDIDATE_STATUS_COLOR: Record<string, string> = {
  VALID: 'success',
  INVALID: 'warning',
  FAILED: 'error',
  SELECTED: 'gold',
  QUEUED: 'processing',
  SIMULATING: 'processing',
  EVALUATING: 'processing',
  CREATED: 'default',
};

const STATUS_LABEL: Record<string, string> = {
  DRAFT: '草稿待运行',
  READY: '已就绪',
  RUNNING: '进化搜索中',
  PAUSED: '已暂停',
  COMPLETED: '已完成',
  FAILED: '执行失败',
  CANCELLED: '已取消',
};

const VAR_LABELS: Record<string, { label: string; defaultVal: number; unit?: string }> = {
  speed: { label: 'AGV 巡航速度', defaultVal: 1.55, unit: 'm/s' },
  agv_distance_weight: { label: '距离分配权重', defaultVal: 1.0 },
  agv_battery_weight: { label: '电量均衡权重', defaultVal: 2.0 },
  charge_threshold: { label: '自动充电阈值', defaultVal: 18, unit: '%' },
  distance_weight: { label: '路径距离权重', defaultVal: 1.0 },
  congestion_penalty: { label: '拥堵惩罚系数', defaultVal: 0.6 },
  agv_waiting_weight: { label: '等待惩罚权重', defaultVal: 0.5 },
  task_priority_weight: { label: '任务优先级权重', defaultVal: 0.5 },
  workcell_queue_weight: { label: '工位队列权重', defaultVal: 1.0 },
  workcell_distance_weight: { label: '工位距离权重', defaultVal: 1.0 },
  workcell_utilization_weight: { label: '工位利用率权重', defaultVal: 0.8 },
  reservation_window: { label: '路权预约窗口', defaultVal: 2.0, unit: 's' },
  waiting_penalty: { label: '等待惩罚', defaultVal: 0.4 },
  replan_threshold: { label: '重规划阈值', defaultVal: 4.0, unit: 's' },
  intersection_penalty: { label: '路口惩罚', defaultVal: 0.5 },
  charge_start_threshold: { label: '开始充电阈值', defaultVal: 20, unit: '%' },
  charge_stop_threshold: { label: '结束充电阈值', defaultVal: 85, unit: '%' },
  charging_queue_weight: { label: '充电队列权重', defaultVal: 1.0 },
  queue_timeout: { label: '队列超时', defaultVal: 45, unit: 's' },
  switch_threshold: { label: '切换阈值', defaultVal: 20 },
  robot_load_balance_weight: { label: '机械臂均衡权重', defaultVal: 0.6 },
};

const varLabel = (k: string): string => VAR_LABELS[k]?.label ?? k;

export default function Evolution() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const storedSimulationId = useAppStore((state) => state.currentSimulationId);
  const setProjectContext = useAppStore((state) => state.setProjectContext);
  const canEvolve = useCan('trigger_evolution');
  const projectId = useProjectStore((state) => state.activeProjectId);

  const urlSimId = searchParams.get('simulationId') ?? '';
  const { data: activeRun, isLoading: activeRunLoading } = useActiveSimulationRun(projectId);

  const resolvedRunId = useMemo(() => {
    if (urlSimId) return urlSimId;
    if (activeRun?.id) return activeRun.id;
    return storedSimulationId ?? '';
  }, [urlSimId, activeRun?.id, storedSimulationId]);

  const { data: simDetail } = useSimulationDetail(resolvedRunId || undefined);
  const { data: experiments, isLoading: experimentsLoading } = useProjectEvolutions(projectId);

  const existingExp = useMemo(() => {
    const list = experiments ?? [];
    if (!list.length) return undefined;
    return (
      list.find((e) => str((e as { baseline_run_id?: unknown }).baseline_run_id) === resolvedRunId)
      ?? (list[0] as Record<string, unknown> | undefined)
    );
  }, [experiments, resolvedRunId]);

  const [expId, setExpId] = useState('');
  const [step, setStep] = useState(0);
  const [intentText, setIntentText] = useState('');
  const [evoMode, setEvoMode] = useState<'FAST' | 'STANDARD'>('FAST');
  const [recommendations, setRecommendations] = useState<Array<Record<string, unknown>>>([]);
  const [explain, setExplain] = useState<Record<string, unknown> | null>(null);
  const [creating, setCreating] = useState(false);
  const [refreshingDiag, setRefreshingDiag] = useState(false);

  // Sync expId when switching projects / runs
  useEffect(() => {
    if (existingExp) {
      const nextId = str(existingExp.id);
      setExpId((prev) => (prev && (experiments ?? []).some((e) => str(e.id) === prev) ? prev : nextId));
    } else {
      setExpId('');
    }
  }, [existingExp, experiments]);

  const expQuery = useEvolutionExperiment(expId || null);
  const { data: exp, refetch: refetchExp } = expQuery;
  const { data: candidates } = useEvolutionCandidates(expId || null);
  const { data: pareto } = useEvolutionPareto(expId || null);
  const { data: strategies } = useProjectStrategies(projectId);
  const createExp = useCreateEvolutionExperiment(projectId);
  const startExp = useStartEvolution(expId || null);
  const pauseExp = usePauseEvolution(expId || null);
  const resumeExp = useResumeEvolution(expId || null);
  const cancelExp = useCancelEvolution(expId || null);
  const recommendMut = useRecommend(expId || null);
  const applyMut = useApplyCandidate(expId || null);
  const activateMut = useActivateStrategy(projectId);
  const rollbackMut = useRollbackStrategy(projectId);
  const parseIntent = useParseIntent(expId || null);
  const explainMut = useAIExplain(expId || null);

  const running = exp?.status === 'RUNNING';
  const baselineMetrics = useMemo(() => {
    const snap = (exp?.baseline_snapshot?.metrics ?? {}) as Record<string, number>;
    if (Object.keys(snap).length > 0) return snap;
    return ((simDetail?.metrics ?? activeRun?.metrics ?? {}) as Record<string, number>);
  }, [exp?.baseline_snapshot?.metrics, simDetail?.metrics, activeRun?.metrics]);

  // Compute best valid candidate for clear Before vs After comparison
  const bestCandidate = useMemo(() => {
    const valid = (candidates ?? []).filter((c) => c.status === 'VALID');
    if (!valid.length) return null;
    return valid.reduce((best, cur) =>
      num(cur.metrics?.item_throughput_per_hour) > num(best.metrics?.item_throughput_per_hour) ? cur : best,
    );
  }, [candidates]);

  const failedCandidateCount = useMemo(
    () => (candidates ?? []).filter((c) => c.status === 'FAILED').length,
    [candidates],
  );

  const handleCreateExperiment = async (autoStart = false) => {
    if (!resolvedRunId) return message.warning('请先在仿真空间运行一次仿真');
    if (!canEvolve) return message.warning('当前账号无进化权限');
    setCreating(true);
    try {
      const scenarioId =
        str((simDetail as { scenario_id?: unknown } | undefined)?.scenario_id)
        || str((activeRun as { scenario_id?: unknown } | undefined)?.scenario_id);
      const result = await createExp.mutateAsync({
        baseline_run_id: resolvedRunId,
        scenario_id: scenarioId,
        mode: evoMode,
        optimizer: 'NSGA2',
        intent_text: intentText || '均衡优化吞吐与周期',
        objective_preset: 'BALANCED',
      });
      setExpId(result.id);
      setProjectContext({ simulationId: resolvedRunId, evolutionId: result.id });
      if (autoStart) {
        // Trigger search directly via fetch after setting expId
        const token = useAppStore.getState().token;
        await fetch(`/api/v1/evolutions/${result.id}/start`, {
          method: 'POST',
          headers: token ? { Authorization: `Bearer ${token}` } : undefined,
        });
        message.success(`进化实验已创建并启动（${evoMode} 模式）`);
        setStep(3);
      } else {
        message.success(`进化实验已创建（诊断 ${result.diagnosis?.length ?? 0} 项）`);
        setStep(1);
      }
    } catch (error) {
      message.error(getApiErrorMessage(error, '实验创建失败'));
    } finally {
      setCreating(false);
    }
  };

  const handleStart = async () => {
    try {
      await startExp.mutateAsync();
      message.success('进化已启动（NSGA-II + Headless Simulation）');
      setStep(3);
    } catch (error) {
      message.error(getApiErrorMessage(error, '启动失败'));
    }
  };

  const handleParseIntent = async () => {
    if (!expId) return message.warning('请先创建实验');
    try {
      const result = await parseIntent.mutateAsync(intentText);
      const count = ((result.objectives as unknown[] | undefined) ?? []).length;
      message.success(`意图已解析（${str(result.provider) === 'rule' ? '规则' : 'AI'}）：${count} 个目标`);
      void refetchExp();
    } catch (error) {
      message.error(getApiErrorMessage(error, '意图解析失败'));
    }
  };

  const handleRecommend = async () => {
    try {
      const result = await recommendMut.mutateAsync();
      setRecommendations(result.recommendations ?? []);
      setStep(4);
    } catch (error) {
      message.error(getApiErrorMessage(error, '推荐失败'));
    }
  };

  const handleExplain = async (candidateId: string) => {
    try {
      const result = await explainMut.mutateAsync(candidateId);
      setExplain(result);
    } catch (error) {
      message.error(getApiErrorMessage(error, 'AI 解释失败'));
    }
  };

  const handleApply = async (candidateId: string) => {
    try {
      const result = await applyMut.mutateAsync({ candidateId, name: '进化方案' });
      const sv = result.strategy_version as Record<string, unknown>;
      message.success(`已创建策略 V${str(sv.version)}（可前往智能编排一键激活）`);
      setStep(5);
    } catch (error) {
      message.error(getApiErrorMessage(error, '应用失败'));
    }
  };

  const handleRefreshAiDiagnose = async () => {
    if (!expId) return;
    setRefreshingDiag(true);
    try {
      const token = useAppStore.getState().token;
      const res = await fetch(`/api/v1/evolutions/${expId}/ai/diagnose`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      });
      if (!res.ok) throw new Error('诊断请求失败');
      message.success('已更新 AI 基线诊断分析');
      void refetchExp();
    } catch {
      message.error('AI 诊断更新失败，请稍后重试');
    } finally {
      setRefreshingDiag(false);
    }
  };

  const progressPct = exp?.generations ? Math.min(100, Math.round((num(exp.current_generation) / exp.generations) * 100)) : 0;

  const paretoOption = useMemo(
    () => ({
      tooltip: { trigger: 'item' },
      grid: { left: 56, right: 24, top: 24, bottom: 40 },
      xAxis: { name: '订单周期(s)', type: 'value', axisLine: { lineStyle: { color: '#cbb9a5' } } },
      yAxis: { name: '吞吐(件/h)', type: 'value', axisLine: { lineStyle: { color: '#cbb9a5' } } },
      series: [{
        type: 'scatter',
        data: (pareto?.front ?? []).map((p) => ({
          value: [num(p.average_duration), num(p.item_throughput_per_hour)],
          name: str(p.id).slice(0, 8),
          itemStyle: {
            color: p.pareto_rank === 0 ? '#4e8c6e' : '#b5835f',
            opacity: p.pareto_rank === 0 ? 0.95 : 0.55,
          },
          symbolSize: Math.max(10, Math.min(26, num(p.energy) * 3 + 10)),
        })),
        label: { show: false },
      }],
    }),
    [pareto],
  );

  const trendOption = useMemo(() => {
    const byGen = new Map<number, { best: number; avg: number; count: number }>();
    (candidates ?? []).forEach((c) => {
      if (!['VALID', 'INVALID', 'SELECTED'].includes(c.status)) return;
      const g = byGen.get(c.generation) ?? { best: 0, avg: 0, count: 0 };
      const thr = num(c.metrics?.item_throughput_per_hour);
      g.avg = (g.avg * g.count + thr) / (g.count + 1);
      g.best = Math.max(g.best, thr);
      g.count += 1;
      byGen.set(c.generation, g);
    });
    const gens = [...byGen.entries()].sort((a, b) => a[0] - b[0]);
    return {
      tooltip: { trigger: 'axis' },
      legend: { data: ['Best 吞吐', 'Avg 吞吐'], top: 0 },
      grid: { left: 56, right: 24, top: 32, bottom: 32 },
      xAxis: { type: 'category', data: gens.map(([g]) => `G${g}`) },
      yAxis: { type: 'value', name: '件/h' },
      series: [
        { name: 'Best 吞吐', type: 'line', smooth: true, data: gens.map(([, v]) => Math.round(v.best)), itemStyle: { color: '#4e8c6e' } },
        { name: 'Avg 吞吐', type: 'line', smooth: true, data: gens.map(([, v]) => Math.round(v.avg)), itemStyle: { color: '#b5835f' } },
      ],
    };
  }, [candidates]);

  const candidateColumns = [
    { title: '候选', dataIndex: 'id', width: 90, render: (v: string) => <code style={{ fontSize: 11 }}>{v.slice(0, 8)}</code> },
    { title: '代', dataIndex: 'generation', width: 52 },
    { title: '状态', dataIndex: 'status', width: 90, render: (v: string) => <Tag color={CANDIDATE_STATUS_COLOR[v] ?? 'default'}>{v}</Tag> },
    { title: '吞吐(件/h)', width: 100, render: (_: unknown, row: Record<string, unknown>) => fmtNum(num((row.metrics as Record<string, number> | undefined)?.item_throughput_per_hour), 0) },
    { title: '周期(s)', width: 80, render: (_: unknown, row: Record<string, unknown>) => fmtNum(num((row.metrics as Record<string, number> | undefined)?.average_duration), 0) },
    { title: '拥堵', width: 70, render: (_: unknown, row: Record<string, unknown>) => fmtNum(num((row.metrics as Record<string, number> | undefined)?.congestion_count), 0) },
    { title: 'AGV', width: 75, render: (_: unknown, row: Record<string, unknown>) => pct((row.metrics as Record<string, number> | undefined)?.agv_utilization) },
    { title: '机械臂', width: 75, render: (_: unknown, row: Record<string, unknown>) => pct((row.metrics as Record<string, number> | undefined)?.arm_utilization_rate) },
    { title: 'Rank', dataIndex: 'pareto_rank', width: 78, render: (v: number | null | undefined) => (v === 0 ? <Tag color="success">Pareto</Tag> : (v ?? '—')) },
    {
      title: '操作',
      width: 72,
      fixed: 'right' as const,
      align: 'center' as const,
      render: (_: unknown, row: Record<string, unknown>) => (
        row.status === 'VALID'
          ? <Button type="link" size="small" onClick={() => void handleApply(str(row.id))}>应用</Button>
          : <span style={{ color: '#b4a698', fontSize: 12 }}>—</span>
      ),
    },
  ];

  const metricTiles = [
    ['订单完成率', pct(baselineMetrics.order_completion_rate)],
    ['吞吐(件/h)', fmtNum(baselineMetrics.item_throughput_per_hour, 0)],
    ['订单周期(s)', fmtNum(baselineMetrics.average_duration, 1)],
    ['AGV 利用率', pct(baselineMetrics.agv_utilization)],
    ['机械臂利用率', pct(baselineMetrics.arm_utilization_rate)],
    ['拥堵次数', fmtNum(baselineMetrics.congestion_count, 0)],
    ['能耗(kWh)', fmtNum(baselineMetrics.energy, 2)],
    ['库存占用', pct(baselineMetrics.rack_occupancy_rate)],
  ];

  const renderBaseline = () => (
    <Row gutter={[16, 16]}>
      <Col xs={24} lg={8}>
        <SectionCard title="基线仿真运行">
          <div className="evo-baseline-meta">
            <span className="evo-pill evo-pill--warm">Run {str(resolvedRunId).slice(0, 10)}</span>
            <span className="evo-pill">{str((simDetail as { status?: unknown } | undefined)?.status ?? activeRun?.status ?? '—')}</span>
            <span className="evo-pill">策略 V{num((strategies ?? []).find((s) => s.status === 'ACTIVE')?.version) || 1}</span>
            <span className="evo-pill">仿真时钟 {fmtNum(baselineMetrics.simulation_time, 0)}s</span>
          </div>
          {bestCandidate && (
            <div className="evo-delta-box">
              <div className="evo-delta-title"><CheckCircleOutlined /> 当前最优候选对比基线</div>
              <div className="evo-delta-grid">
                <div>
                  <span>吞吐(件/h)</span>
                  <b>{fmtNum(baselineMetrics.item_throughput_per_hour, 0)} → {fmtNum(bestCandidate.metrics?.item_throughput_per_hour, 0)}</b>
                </div>
                <div>
                  <span>周期(s)</span>
                  <b>{fmtNum(baselineMetrics.average_duration, 0)} → {fmtNum(bestCandidate.metrics?.average_duration, 0)}</b>
                </div>
              </div>
            </div>
          )}
        </SectionCard>
      </Col>
      <Col xs={24} lg={16}>
        <SectionCard title="基线指标（统一 MetricsSnapshot）">
          <div className="evo-metric-tiles">
            {metricTiles.map(([label, value]) => (
              <div key={str(label)} className="evo-tile">
                <div className="evo-tile-label">{str(label)}</div>
                <div className="evo-tile-value num-font">{str(value)}</div>
              </div>
            ))}
          </div>
        </SectionCard>
      </Col>
    </Row>
  );

  const renderDiagnosis = () => (
    <Row gutter={[16, 16]}>
      <Col span={24}>
        <SectionCard
          title="AI 基线诊断摘要（Agnes / 规则自动分析）"
          extra={
            <Button size="small" icon={<BulbOutlined />} loading={refreshingDiag} onClick={() => void handleRefreshAiDiagnose()}>
              重新 AI 诊断
            </Button>
          }
        >
          {exp?.ai_summary ? (
            <div className="evo-ai-summary">{exp.ai_summary}</div>
          ) : (
            <div style={{ color: '#7c6d60', fontSize: 13 }}>
              点击右上角「重新 AI 诊断」，调用 <code>agnes-3.0-flash</code> 分析当前基线瓶颈并给出调优方向。
            </div>
          )}
          {(exp?.variables ?? []).length > 0 && (
            <div style={{ marginTop: 12, display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: '#5c4e41' }}>本次聚焦真实生效变量：</span>
              {(exp?.variables ?? []).map((v) => (
                <span key={v} className="evo-pill evo-pill--warm">{varLabel(v)}</span>
              ))}
            </div>
          )}
        </SectionCard>
      </Col>
      <Col span={24}>
        <SectionCard title="瓶颈诊断明细（确定性规则引擎）">
          {(exp?.diagnosis ?? []).length === 0 ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前基线未发现明显瓶颈，将聚焦全部引擎生效参数做均衡寻优" />
          ) : (
            <Table
              size="small"
              pagination={false}
              dataSource={(exp?.diagnosis ?? []).map((d, i) => ({ key: i, ...d }))}
              columns={[
                { title: '类型', dataIndex: 'label', width: 150, render: (v: string, row: Record<string, unknown>) => <b>{v || str(row.type)}</b> },
                { title: '严重度', dataIndex: 'severity', width: 88, render: (v: string) => <Tag color={v === 'high' ? 'error' : v === 'medium' ? 'warning' : 'default'}>{v === 'high' ? '高' : v === 'medium' ? '中' : '低'}</Tag> },
                { title: '指标', dataIndex: 'metric', width: 160, render: (v: string) => <code style={{ fontSize: 11 }}>{v}</code> },
                { title: '当前/基线', width: 120, render: (_: unknown, row: Record<string, unknown>) => `${fmtNum(row.value)} / ${fmtNum(row.baseline)}` },
                { title: '影响说明', dataIndex: 'impact' },
                {
                  title: '建议调整参数',
                  width: 240,
                  render: (_: unknown, row: Record<string, unknown>) =>
                    ((row.recommended_variables as string[]) ?? []).slice(0, 4).map((v: string) => (
                      <span key={v} className="evo-pill">{varLabel(v)}</span>
                    )),
                },
              ]}
            />
          )}
        </SectionCard>
      </Col>
    </Row>
  );

  const renderObjective = () => (
    <Row gutter={[16, 16]}>
      <Col span={24}>
        <SectionCard title="一言进化（自然语言 → 目标 / 约束 / 变量）">
          <Space.Compact style={{ width: '100%' }}>
            <Input
              placeholder="例如：在不增加AGV数量的情况下，把吞吐量提升20%，同时降低拥堵"
              value={intentText}
              onChange={(e) => setIntentText(e.target.value)}
            />
            <Button type="primary" onClick={() => void handleParseIntent()} loading={parseIntent.isPending} disabled={!expId}>
              解析意图
            </Button>
          </Space.Compact>
          {exp ? (
            <div className="evo-objective-meta">
              <div>
                <b>优化目标：</b>
                {(exp.objectives ?? []).map((o, i) => (
                  <span key={i} className="evo-pill evo-pill--warm">
                    {str((o as Record<string, unknown>).key)}（{str((o as Record<string, unknown>).direction)}，w={str((o as Record<string, unknown>).weight)}）
                  </span>
                ))}
              </div>
              <div>
                <b>约束条件：</b>
                {(exp.constraints ?? []).map((c, i) => (
                  <span key={i} className="evo-pill">
                    {str((c as Record<string, unknown>).key)} {str((c as Record<string, unknown>).op)} {str((c as Record<string, unknown>).value)}
                    {(c as { hard?: boolean }).hard ? '（硬）' : ''}
                  </span>
                ))}
              </div>
              <div>
                <b>聚焦优化变量（{exp.variables?.length ?? 0} 个 · 全部对仿真真实生效）：</b>
                {(exp.variables ?? []).slice(0, 12).map((v) => <span key={v} className="evo-pill evo-pill--warm">{varLabel(v)}</span>)}
                {(exp.variables?.length ?? 0) > 12 ? <span className="evo-pill">+{num(exp.variables?.length) - 12}</span> : null}
              </div>
            </div>
          ) : null}
        </SectionCard>
      </Col>
      {exp ? (
        <Col span={24}>
          <SectionCard title="启动多目标进化搜索">
            <Space wrap>
              <Button
                type="primary"
                icon={<RocketOutlined />}
                loading={startExp.isPending || running}
                onClick={() => void handleStart()}
                disabled={running}
              >
                {running ? '进化运行中…' : exp.status === 'COMPLETED' ? '已完成搜索（可查看结果）' : '开始进化（NSGA-II）'}
              </Button>
              {running && <Button onClick={() => void pauseExp.mutateAsync().then(() => message.success('已暂停'))}>暂停</Button>}
              {exp.status === 'PAUSED' && <Button onClick={() => void resumeExp.mutateAsync()}>恢复</Button>}
              {running && <Button danger onClick={() => void cancelExp.mutateAsync().then(() => message.success('已取消'))}>取消</Button>}
              <span className="evo-pill evo-pill--warm">{str(exp.optimizer)} · {str(exp.mode)}（{exp.population_size}×{exp.generations}）</span>
            </Space>
            {running && (
              <div style={{ marginTop: 12 }}>
                <Progress percent={progressPct} status="active" strokeColor="#b5835f" />
                <div style={{ fontSize: 12, color: '#7c6d60', marginTop: 6 }}>
                  第 {num(exp.current_generation)}/{exp.generations} 代 · 候选 {exp.candidate_count ?? 0} · 有效 {exp.valid_count ?? 0}
                </div>
              </div>
            )}
          </SectionCard>
        </Col>
      ) : null}
    </Row>
  );

  const renderSearch = () => (
    <Row gutter={[16, 16]}>
      {running && (
        <Col span={24}>
          <div className="evo-running-bar">
            <Progress percent={progressPct} status="active" strokeColor="#4e8c6e" style={{ flex: 1, margin: 0 }} />
            <span>第 {num(exp?.current_generation)}/{exp?.generations} 代 · 有效 {exp?.valid_count ?? 0} / {exp?.candidate_count ?? 0}</span>
          </div>
        </Col>
      )}
      {failedCandidateCount > 0 && (
        <Col span={24}>
          <Alert
            type="warning"
            showIcon
            message={`当前实验有 ${failedCandidateCount} 个候选仿真失败（可能是旧实验未挂载 runtime 快照）`}
            action={<Button size="small" type="primary" onClick={() => void handleCreateExperiment(true)}>新建实验重跑</Button>}
          />
        </Col>
      )}
      <Col xs={24} lg={14}>
        <SectionCard title={`候选方案（${(candidates ?? []).length} 条 · 真实 Headless 仿真指标）`}>
          <Table
            size="small"
            pagination={{ pageSize: 10 }}
            dataSource={(candidates ?? []).map((c, i) => ({ key: c.id ?? i, ...c }))}
            columns={candidateColumns}
            scroll={{ x: 760, y: 400 }}
            expandable={{
              expandedRowRender: (row) => {
                const params = (row.parameters ?? {}) as Record<string, number>;
                const entries = Object.entries(params);
                return (
                  <div className="evo-param-diff-grid">
                    {entries.map(([k, v]) => {
                      const meta = VAR_LABELS[k];
                      const baseVal = meta?.defaultVal;
                      const diff = baseVal !== undefined ? v - baseVal : null;
                      return (
                        <div key={k} className="evo-param-diff-item">
                          <span className="diff-name">{varLabel(k)}</span>
                          <span className="diff-vals num-font">
                            {baseVal !== undefined ? `${baseVal} → ` : ''}<b>{Number(v).toFixed(2)}</b>{meta?.unit ?? ''}
                          </span>
                          {diff !== null && Math.abs(diff) > 0.001 && (
                            <span className={`diff-delta ${diff > 0 ? 'is-up' : 'is-down'}`}>
                              {diff > 0 ? '+' : ''}{diff.toFixed(2)}
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              },
            }}
            locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={running ? '正在并行仿真评估候选方案…' : '暂无候选方案，点击上一步「开始进化」启动搜索'} /> }}
          />
        </SectionCard>
      </Col>
      <Col xs={24} lg={10}>
        <SectionCard title="进化趋势（各代 Best / Avg 吞吐）">
          {(candidates ?? []).some((c) => c.status !== 'FAILED') ? (
            <EChart option={trendOption} height={300} />
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="等待有效候选生成趋势曲线" style={{ padding: '48px 0' }} />
          )}
        </SectionCard>
        {bestCandidate && (
          <SectionCard title="最优候选 vs 基线参数对比" style={{ marginTop: 14 }}>
            <div className="evo-param-diff-grid is-compact">
              {Object.entries(bestCandidate.parameters ?? {}).map(([k, v]) => {
                const meta = VAR_LABELS[k];
                const baseVal = meta?.defaultVal;
                const valNum = Number(v);
                return (
                  <div key={k} className="evo-param-diff-item">
                    <span className="diff-name">{varLabel(k)}</span>
                    <span className="diff-vals num-font">
                      {baseVal !== undefined ? `${baseVal} → ` : ''}<b>{valNum.toFixed(2)}</b>{meta?.unit ?? ''}
                    </span>
                  </div>
                );
              })}
            </div>
          </SectionCard>
        )}
      </Col>
    </Row>
  );

  const renderVerify = () => (
    <Row gutter={[16, 16]}>
      <Col xs={24} lg={12}>
        <SectionCard title="Pareto Front（X=周期 Y=吞吐 大小=能耗）">
          {(pareto?.front ?? []).length > 0 ? (
            <EChart option={paretoOption} height={320} />
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无有效 Pareto 候选点，请先完成进化搜索" style={{ padding: '56px 0' }} />
          )}
        </SectionCard>
      </Col>
      <Col xs={24} lg={12}>
        <SectionCard
          title="推荐方案（来自 Pareto）"
          extra={<Button size="small" type="primary" onClick={() => void handleRecommend()} loading={recommendMut.isPending}>生成推荐</Button>}
        >
          {(recommendations ?? []).map((r) => (
            <Card key={str(r.kind)} size="small" className="evo-rec-card">
              <Space direction="vertical" style={{ width: '100%' }}>
                <Space wrap>
                  <span className="evo-pill evo-pill--warm">{str(r.kind)}</span>
                  <span style={{ color: '#2f2620', fontSize: 13 }}>{str(r.rationale)}</span>
                </Space>
                <div style={{ fontSize: 12, color: '#6a5a4d' }}>
                  吞吐变化 <b style={{ color: num(r.throughput_delta) >= 0 ? '#4e8c6e' : '#be6156' }}>{str(r.throughput_delta)}%</b>
                  {' · '}拥堵变化 <b>{str(r.congestion_delta)}</b>
                </div>
                <Space>
                  <Button size="small" onClick={() => void handleExplain(str(r.candidate_id))}>AI 解释</Button>
                  <Button size="small" type="primary" onClick={() => void handleApply(str(r.candidate_id))}>应用为新策略</Button>
                </Space>
              </Space>
            </Card>
          ))}
          {(recommendations ?? []).length === 0 && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="点击右上角「生成推荐」分析 Pareto Front" />}
        </SectionCard>
        {explain ? (
          <SectionCard title="AI 方案解释" style={{ marginTop: 14 }}>
            <Alert
              type="info"
              showIcon
              icon={<BulbOutlined />}
              message="为什么推荐"
              description={
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {((explain.why_improves as string[] | undefined) ?? []).map((w, i) => <div key={i}>· {w}</div>)}
                  <div>参数变化：<b>{str(explain.main_parameter_changes)}</b></div>
                  <div>权衡：{str(explain.trade_off)}</div>
                  <div>风险：{str(explain.risk)}</div>
                </div>
              }
            />
          </SectionCard>
        ) : null}
      </Col>
    </Row>
  );

  const renderApply = () => (
    <Row gutter={[16, 16]}>
      <Col xs={24} lg={12}>
        <SectionCard
          title="策略版本树"
          extra={<Button size="small" icon={<SwapOutlined />} onClick={() => navigate('/orchestration')}>去智能编排应用</Button>}
        >
          <Table
            size="small"
            pagination={false}
            dataSource={(strategies ?? []).map((s, i) => ({ key: str(s.id) || i, ...s }))}
            locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无策略版本，在「验证」页应用候选后会生成 V1/V2" /> }}
            columns={[
              { title: '版本', dataIndex: 'version', width: 68, render: (v: number) => <span className="evo-pill evo-pill--warm">V{str(v)}</span> },
              { title: '名称', dataIndex: 'name' },
              { title: '状态', dataIndex: 'status', width: 92, render: (v: string) => <Tag color={v === 'ACTIVE' ? 'success' : v === 'DRAFT' ? 'default' : 'warning'}>{v}</Tag> },
              { title: '吞吐(件/h)', width: 100, render: (_: unknown, row: Record<string, unknown>) => fmtNum(num((row.metrics as Record<string, number> | undefined)?.item_throughput_per_hour), 0) },
              {
                title: '操作',
                width: 124,
                render: (_: unknown, row: Record<string, unknown>) => (
                  <Space size={4}>
                    <Button size="small" onClick={() => void activateMut.mutateAsync(str(row.id)).then(() => message.success('已激活'))} disabled={str(row.status) === 'ACTIVE'}>激活</Button>
                    <Button size="small" onClick={() => void rollbackMut.mutateAsync(str(row.id)).then(() => message.success('已回滚'))}>回滚</Button>
                  </Space>
                ),
              },
            ]}
          />
        </SectionCard>
      </Col>
      <Col xs={24} lg={12}>
        <SectionCard title="进化历史">
          {(experiments ?? []).length === 0 ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无进化记录" />
          ) : (
            <Table
              size="small"
              pagination={false}
              dataSource={(experiments ?? []).map((e, i) => ({ key: str(e.id) || i, ...e }))}
              onRow={(row) => ({ onClick: () => setExpId(str(row.id)), style: { cursor: 'pointer' } })}
              columns={[
                { title: '实验', dataIndex: 'id', width: 90, render: (v: string) => <code style={{ fontSize: 11 }}>{v.slice(0, 8)}</code> },
                { title: '状态', dataIndex: 'status', width: 96, render: (v: string) => <Tag color={v === 'COMPLETED' ? 'success' : v === 'RUNNING' ? 'processing' : v === 'FAILED' ? 'error' : 'default'}>{STATUS_LABEL[v] ?? v}</Tag> },
                { title: '优化器', dataIndex: 'optimizer', width: 78 },
                { title: '候选', dataIndex: 'candidate_count', width: 62 },
                {
                  title: '吞吐提升',
                  width: 92,
                  render: (_: unknown, row: Record<string, unknown>) => (
                    row.throughput_delta === null || row.throughput_delta === undefined
                      ? '—'
                      : <b style={{ color: num(row.throughput_delta) >= 0 ? '#4e8c6e' : '#be6156' }}>{str(row.throughput_delta)}%</b>
                  ),
                },
              ]}
            />
          )}
        </SectionCard>
      </Col>
    </Row>
  );

  const stepsItems = [
    { title: '基线' }, { title: '诊断' }, { title: '目标' },
    { title: '搜索' }, { title: '验证' }, { title: '应用' },
  ];

  if (!projectId || (!resolvedRunId && !activeRunLoading)) {
    return (
      <div className="page-container evolution-page">
        <div className="evo-empty-panel">
          <Empty description="尚未绑定仿真运行">
            <p className="evo-empty-hint">
              请先在仿真空间运行一次仓库仿真作为基线，再回来执行多目标方案进化。
            </p>
            <Space>
              <Button icon={<PlayCircleOutlined />} type="primary" onClick={() => navigate('/simulation')}>
                前往仿真空间
              </Button>
              <Button onClick={() => navigate('/projects')}>项目中心</Button>
            </Space>
          </Empty>
        </div>
      </div>
    );
  }

  const isLoadingExistingExp = Boolean(expId && expQuery.isLoading) || Boolean(!expId && experimentsLoading);

  return (
    <div className="page-container evolution-page">
      <div className="evolution-workspace">
        {/* 顶部流程条与当前实验控制 */}
        <div className="evo-topbar">
          <Steps
            size="small"
            current={step}
            onChange={(next) => {
              if (exp) setStep(next);
            }}
            items={stepsItems}
            className="evo-steps"
          />
          <Space wrap>
            <span className="evo-pill evo-pill--warm">Run {str(resolvedRunId).slice(0, 8)}</span>
            <span className={`evo-pill ${exp?.status === 'COMPLETED' ? 'evo-pill--done' : exp?.status === 'FAILED' ? 'evo-pill--error' : ''}`}>
              {exp ? (STATUS_LABEL[exp.status] ?? exp.status) : '未创建实验'}
            </span>
            {exp && (
              <Button size="small" icon={<ExperimentOutlined />} loading={creating} onClick={() => void handleCreateExperiment(false)}>
                新建实验
              </Button>
            )}
          </Space>
        </div>

        {/* 真正区分「加载中」与「尚未创建实验」——告别无限骨架屏 */}
        {isLoadingExistingExp ? (
          <SectionCard title="正在加载进化实验…">
            <Skeleton active paragraph={{ rows: 6 }} />
          </SectionCard>
        ) : !exp ? (
          <div className="evo-launch-card">
            <div className="evo-launch-main">
              <span className="evo-launch-eyebrow">MULTI-OBJECTIVE EVOLUTION · NSGA-II</span>
              <h1 className="evo-launch-title">准备启动方案进化</h1>
              <p className="evo-launch-desc">
                已检测到当前项目的基线仿真运行（<code>{str(resolvedRunId).slice(0, 12)}</code>）。输入优化目标并选择搜索规模后，系统将在后台并行执行多轮 Headless 仿真，自动寻优 AGV 调度、充电阈值与工位队列权重。
              </p>

              <div className="evo-launch-form">
                <Input
                  size="large"
                  placeholder="可选：输入优化意图，如「不增加 AGV，提升吞吐并降低拥堵」"
                  value={intentText}
                  onChange={(e) => setIntentText(e.target.value)}
                />
                <div className="evo-launch-controls">
                  <Select
                    value={evoMode}
                    onChange={(v) => setEvoMode(v)}
                    options={[
                      { value: 'FAST', label: '快速模式（8 个体 × 3 代）' },
                      { value: 'STANDARD', label: '标准模式（20 个体 × 8 代）' },
                    ]}
                    style={{ width: 220 }}
                  />
                  <Button
                    type="primary"
                    size="large"
                    icon={<RocketOutlined />}
                    loading={creating}
                    onClick={() => void handleCreateExperiment(true)}
                  >
                    创建并立即开始进化
                  </Button>
                  <Button size="large" loading={creating} onClick={() => void handleCreateExperiment(false)}>
                    仅创建并查看诊断
                  </Button>
                </div>
              </div>
            </div>

            <div className="evo-launch-metrics">
              <div className="evo-launch-metrics-title">当前基线快照</div>
              <div className="evo-launch-metric-grid">
                {metricTiles.slice(0, 6).map(([label, value]) => (
                  <div key={str(label)} className="evo-tile">
                    <div className="evo-tile-label">{str(label)}</div>
                    <div className="evo-tile-value num-font">{str(value)}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <>
            {step === 0 && renderBaseline()}
            {step === 1 && renderDiagnosis()}
            {step === 2 && renderObjective()}
            {step === 3 && renderSearch()}
            {step === 4 && renderVerify()}
            {step === 5 && renderApply()}
            <div className="evo-step-footer">
              <Button disabled={step === 0} onClick={() => setStep((s) => s - 1)}>上一步</Button>
              {step < 5 && (
                <Button
                  type="primary"
                  icon={<ArrowRightOutlined />}
                  onClick={() => {
                    if (step === 2 && !running && exp.status !== 'COMPLETED') {
                      void handleStart();
                    } else {
                      setStep((s) => s + 1);
                    }
                  }}
                >
                  {step === 0
                    ? '下一步：瓶颈诊断'
                    : step === 1
                      ? '下一步：设定目标'
                      : step === 2 && !running && exp.status !== 'COMPLETED'
                        ? '开始进化（NSGA-II）'
                        : step === 3
                          ? '下一步：验证与推荐'
                          : '下一步：应用策略'}
                </Button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
