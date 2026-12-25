import { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Alert,
  App,
  Button,
  Card,
  Descriptions,
  Input,
  InputNumber,
  Space,
  Steps,
  Table,
  Tag,
  Upload,
} from 'antd';
import {
  CheckCircleOutlined,
  ExperimentOutlined,
  InboxOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import {
  analyzeRequirement,
  approveBlueprint,
  approveRequirement,
  applyBlueprintScene,
  compileBlueprint,
  confirmRequirement,
  generateBlueprint,
  getRequirementConflicts,
  validateBlueprint,
  type RequirementSource,
  type RequirementVersion,
} from '@/api/modules/requirementApi';
import { useAppStore } from '@/stores/useAppStore';
import { useProjectStore } from '@/stores/useProjectStore';
import { getApiErrorMessage } from '@/api/errorMessage';

const MISSING_LABELS: Record<string, string> = {
  warehouse_area_m2: '仓库面积 (㎡)',
  daily_orders: '日订单量',
  agv_count: 'AGV 数量',
  robotic_arm_count: '机械臂数量',
  pick_station_count: '拣选工位',
  charger_count: '充电桩',
};

const STATUS_META: Record<string, { label: string; color: string }> = {
  DRAFT: { label: '草稿', color: 'orange' },
  ACTIVE: { label: '已确认', color: 'blue' },
  APPROVED: { label: '已审批', color: 'green' },
};

const SOURCE_META: Record<string, { label: string; color: string }> = {
  USER_CONFIRMED: { label: '用户确认', color: 'green' },
  EXPLICIT: { label: '需求提取', color: 'blue' },
  RULE_EXTRACTED: { label: '规则提取', color: 'blue' },
  AI_EXTRACTED: { label: 'AI 提取', color: 'cyan' },
  LLM_EXTRACTED: { label: 'AI 提取', color: 'cyan' },
};

const METHOD_META: Record<string, string> = {
  deterministic_fallback: '规则引擎解析',
  agnes_structured_output: 'Agnes AI 结构化分析',
  llm: 'Agnes AI 分析',
};

/**
 * Requirement 工作台（一言造厂需求分析 → 字段确认 → 方案编译）：
 * STEP 1 资料/需求 → STEP 2 AI 分析 → STEP 3 字段确认 → STEP 4 方案生成
 */
export default function RequirementWorkspace() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const activeProject = useProjectStore((s) => s.activeProject);
  const projectId = searchParams.get('projectId') || activeProjectId || '';
  const [text, setText] = useState(
    '设计一个2400平冷链生鲜高速无人仓，日均4000单，需要8台AGV，速度1.5倍，入库占比50%。',
  );
  const [sources, setSources] = useState<RequirementSource[]>([]);
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [requirement, setRequirement] = useState<RequirementVersion | null>(null);
  const [conflicts, setConflicts] = useState<Array<Record<string, unknown>>>([]);
  const [confirmedFields, setConfirmedFields] = useState<Record<string, number>>({});
  const [, setBlueprintId] = useState<string | null>(null);
  const [sceneHash, setSceneHash] = useState<string | null>(null);

  const profile = (requirement?.profile ?? {}) as Record<string, unknown>;
  const missing = (profile._missing_required as Array<Record<string, unknown>>) ?? [];

  const fieldRows = useMemo(() => {
    const rows: Array<{ field: string; label: string; value: number | null; source?: string }> = [];
    for (const [field, label] of Object.entries(MISSING_LABELS)) {
      const raw: unknown = confirmedFields[field] ?? profile[field] ?? null;
      const numeric = raw === null || raw === undefined || raw === '' ? null : Number(raw);
      rows.push({
        field,
        label,
        value: numeric !== null && Number.isFinite(numeric) ? numeric : null,
        source:
          confirmedFields[field] !== undefined
            ? 'USER_CONFIRMED'
            : (profile[`${field}_source`] as string | undefined) ?? (numeric !== null ? 'RULE_EXTRACTED' : undefined),
      });
    }
    return rows;
  }, [profile, confirmedFields]);

  const runAnalysis = async () => {
    if (!projectId) {
      message.warning('请先在右上角选择或新建项目');
      return;
    }
    setBusy(true);
    try {
      const result = await analyzeRequirement(projectId, text, sources);
      setRequirement(result);
      setConfirmedFields({});
      setSceneHash(null);
      const conflictList = await getRequirementConflicts(projectId, result.id);
      setConflicts(conflictList as unknown as Array<Record<string, unknown>>);
      setStep(1);
      message.success(`分析完成（${METHOD_META[result.analysis_method] ?? '规则解析'}）`);
    } catch (error) {
      message.error(getApiErrorMessage(error, '分析失败'));
    } finally {
      setBusy(false);
    }
  };

  const runConfirm = async () => {
    if (!requirement) return;
    setBusy(true);
    try {
      const updated = await confirmRequirement(projectId, requirement.id, confirmedFields);
      setRequirement(updated);
      setStep(2);
      message.success('字段已确认，需求版本生效');
    } catch (error) {
      message.error(getApiErrorMessage(error, '确认失败'));
    } finally {
      setBusy(false);
    }
  };

  const runApproveAndBlueprint = async () => {
    if (!requirement) return;
    setBusy(true);
    try {
      const approved = await approveRequirement(projectId, requirement.id);
      setRequirement(approved);
      const bp = await generateBlueprint(projectId, requirement.id);
      setBlueprintId(bp.id);
      const validated = await validateBlueprint(bp.id);
      if (validated.status === 'INVALID') {
        message.error('方案校验未通过：' + (validated.validation?.issues ?? []).map((i: { message: string }) => i.message).join('；'));
        return;
      }
      await approveBlueprint(bp.id);
      const compiled = await compileBlueprint(bp.id);
      setSceneHash(compiled.scene_hash);
      const applied = await applyBlueprintScene(bp.id, `蓝图 v${bp.version} 场景`);
      setStep(3);
      message.success('方案已生成并通过校验，场景已创建');
      useAppStore.getState().setProjectContext({ projectId, scenarioId: applied.scenario_id });
    } catch (error) {
      message.error(getApiErrorMessage(error, '方案生成失败'));
    } finally {
      setBusy(false);
    }
  };

  const statusMeta = requirement ? (STATUS_META[requirement.status] ?? { label: requirement.status, color: 'default' }) : null;

  return (
    <div style={{ padding: '20px 24px 32px', maxWidth: 1400, margin: '0 auto' }}>
      <Card
        style={{
          borderRadius: 18,
          border: '1px solid #e7ddd0',
          background: 'linear-gradient(155deg, #fffdf9 0%, #faf3ea 100%)',
          boxShadow: '0 14px 36px rgba(62, 46, 32, 0.06)',
        }}
        styles={{ body: { padding: '20px 24px 24px' } }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
            marginBottom: 16,
          }}
        >
          <Space size={10} align="center">
            <span
              style={{
                width: 38,
                height: 38,
                borderRadius: 12,
                background: 'linear-gradient(135deg, #b5835f, #8f6242)',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#fff',
                fontSize: 18,
              }}
            >
              <ExperimentOutlined />
            </span>
            <div>
              <Space size={8}>
                <span style={{ fontSize: 18, fontWeight: 700, color: '#2f2620' }}>需求分析工作台</span>
                {statusMeta && <Tag color={statusMeta.color}>{statusMeta.label}</Tag>}
                {activeProject && <Tag color="default">项目：{activeProject.name}</Tag>}
              </Space>
              <div style={{ fontSize: 12, color: '#7c6a5a', marginTop: 2 }}>
                自然语言需求解析、关键参数核对、冲突校验与仓库蓝图编译一站式完成
              </div>
            </div>
          </Space>
        </div>

        <div
          style={{
            padding: '14px 20px',
            borderRadius: 12,
            background: '#fffaf3',
            border: '1px solid #ece1d4',
            marginBottom: 18,
          }}
        >
          <Steps
            size="small"
            current={step}
            items={[
              { title: '资料 / 需求输入' },
              { title: 'AI 智能分析' },
              { title: '参数确认' },
              { title: '生成仓库方案' },
            ]}
          />
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(260px, 310px) minmax(0, 1fr) minmax(260px, 320px)', gap: 16 }}>
          {/* 左：资料列表 */}
          <Card
            size="small"
            title="输入需求"
            style={{ borderRadius: 14, borderColor: '#e9dfd2', background: '#fffdf9' }}
          >
            <Input.TextArea
              rows={5}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="一句话描述仓库面积、行业、日单量、AGV 与机械臂目标…"
            />
            <Upload.Dragger
              multiple
              beforeUpload={(file) => {
                const reader = new FileReader();
                reader.onload = () => {
                  setSources((prev) => [
                    ...prev,
                    { kind: 'other', name: file.name, content: String(reader.result ?? '').slice(0, 3000) },
                  ]);
                };
                reader.readAsText(file);
                return false;
              }}
              style={{ marginTop: 12, borderRadius: 10, background: '#fbf6ef' }}
            >
              <p className="ant-upload-drag-icon"><InboxOutlined style={{ color: '#b5835f' }} /></p>
              <p className="ant-upload-text" style={{ fontSize: 13 }}>点击或拖拽上传资料</p>
              <p className="ant-upload-hint" style={{ fontSize: 11 }}>支持 txt / csv / json</p>
            </Upload.Dragger>
            {sources.length > 0 && (
              <div style={{ marginTop: 8, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {sources.map((s) => (
                  <Tag key={s.name} closable onClose={() => setSources((prev) => prev.filter((x) => x.name !== s.name))}>
                    {s.name}
                  </Tag>
                ))}
              </div>
            )}
            <Button
              type="primary"
              block
              size="large"
              icon={<ThunderboltOutlined />}
              loading={busy}
              onClick={() => void runAnalysis()}
              style={{ marginTop: 14, borderRadius: 10 }}
            >
              AI 分析需求
            </Button>
          </Card>

          {/* 中：需求字段（支持直接编辑补齐） */}
          <Card
            size="small"
            title="核心参数核对（可直接修改）"
            style={{ borderRadius: 14, borderColor: '#e9dfd2', background: '#fffdf9' }}
          >
            <Table
              size="small"
              rowKey="field"
              dataSource={fieldRows}
              pagination={false}
              columns={[
                { title: '参数', dataIndex: 'label', width: 124 },
                {
                  title: '数值',
                  dataIndex: 'value',
                  render: (value: number | null, row) => (
                    <InputNumber
                      size="small"
                      min={1}
                      value={value ?? undefined}
                      placeholder="请填写"
                      style={{ width: 120 }}
                      onChange={(next) => {
                        if (typeof next === 'number' && Number.isFinite(next)) {
                          setConfirmedFields((prev) => ({ ...prev, [row.field]: next }));
                        }
                      }}
                    />
                  ),
                },
                {
                  title: '来源',
                  dataIndex: 'source',
                  width: 110,
                  render: (source?: string) => {
                    if (!source) return <Tag color="orange">待补充</Tag>;
                    const meta = SOURCE_META[source] ?? { label: source, color: 'blue' };
                    return <Tag color={meta.color}>{meta.label}</Tag>;
                  },
                },
              ]}
            />
            {fieldRows.some((r) => !r.source) && (
              <Alert
                type="info"
                showIcon
                message="黄色「待补充」字段可直接输入数值，确认后将以「用户确认」优先级生效。"
                style={{ marginTop: 10, borderRadius: 10 }}
              />
            )}
          </Card>

          {/* 右：AI 摘要 */}
          <Card
            size="small"
            title="分析摘要"
            style={{ borderRadius: 14, borderColor: '#e9dfd2', background: '#fffdf9' }}
          >
            {requirement ? (
              <>
                <Descriptions size="small" column={1} labelStyle={{ color: '#7c6a5a', width: 88 }}>
                  <Descriptions.Item label="解析方式">
                    {METHOD_META[requirement.analysis_method] ?? requirement.analysis_method}
                  </Descriptions.Item>
                  <Descriptions.Item label="置信度">{requirement.confidence}%</Descriptions.Item>
                  <Descriptions.Item label="行业类型">{String(profile.industry ?? '—')}</Descriptions.Item>
                  <Descriptions.Item label="仓库面积">{profile.warehouse_area_m2 != null ? `${String(profile.warehouse_area_m2)} ㎡` : '—'}</Descriptions.Item>
                  <Descriptions.Item label="日均订单">{profile.daily_orders != null ? `${String(profile.daily_orders)} 单` : '—'}</Descriptions.Item>
                  <Descriptions.Item label="AGV 数量">{profile.agv_count != null ? `${String(profile.agv_count)} 台` : '—'}</Descriptions.Item>
                  <Descriptions.Item label="速度倍率">{profile.agv_speed_factor != null ? `${String(profile.agv_speed_factor)}x` : '—'}</Descriptions.Item>
                  <Descriptions.Item label="入库占比">{typeof profile.inbound_ratio === 'number' ? `${Math.round(profile.inbound_ratio * 100)}%` : '—'}</Descriptions.Item>
                  <Descriptions.Item label="机械臂">{profile.robotic_arm_count != null ? `${String(profile.robotic_arm_count)} 台` : '—'}</Descriptions.Item>
                </Descriptions>
                {(requirement.risks ?? []).slice(0, 4).map((risk, i) => (
                  <Alert key={i} type="warning" showIcon message={risk} style={{ marginTop: 8, borderRadius: 10, fontSize: 12 }} />
                ))}
              </>
            ) : (
              <Alert
                type="info"
                showIcon
                message="输入需求文本或上传文件后，点击左侧「AI 分析需求」开始解析。"
                style={{ borderRadius: 10 }}
              />
            )}
          </Card>
        </div>

        {/* 底部：缺失/冲突/操作 */}
        <div style={{ marginTop: 18 }}>
          {missing.length > 0 && (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 10, borderRadius: 10 }}
              message={`尚有 ${missing.length} 项关键参数待补充：${missing.map((m) => MISSING_LABELS[String(m.field)] ?? m.field).join('、')}`}
              description="系统不会静默填造默认值；请在上表填写后点击确认。"
            />
          )}
          {conflicts.length > 0 && (
            <Alert
              type="error"
              showIcon
              style={{ marginBottom: 10, borderRadius: 10 }}
              message={`检测到 ${conflicts.length} 项参数冲突`}
              description={conflicts.map((c) => `${String(c.description ?? '')}`).join('；')}
            />
          )}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, flexWrap: 'wrap' }}>
            <Button
              type="primary"
              disabled={!requirement || step >= 2}
              onClick={() => void runConfirm()}
            >
              确认参数（版本 v{requirement?.version ?? 1}）
            </Button>
            <Button
              type="primary"
              icon={<CheckCircleOutlined />}
              loading={busy}
              disabled={!requirement || step < 2 || requirement.status === 'APPROVED'}
              onClick={() => void runApproveAndBlueprint()}
            >
              {sceneHash ? '重新生成方案' : '审批并生成仓库方案'}
            </Button>
            {sceneHash && (
              <Button type="primary" onClick={() => navigate(`/simulation?projectId=${encodeURIComponent(projectId)}`)}>
                进入仿真空间
              </Button>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}
