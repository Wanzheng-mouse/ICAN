import { useRef, useState } from 'react';
import {
  AppstoreOutlined,
  CheckCircleFilled,
  CheckCircleOutlined,
  CloudUploadOutlined,
  CodeOutlined,
  CommentOutlined,
  DatabaseOutlined,
  EditOutlined,
  FileExcelOutlined,
  FileTextOutlined,
  FolderOutlined,
  LinkOutlined,
  NodeIndexOutlined,
  PictureOutlined,
  PlayCircleOutlined,
  RiseOutlined,
  RocketOutlined,
  SafetyCertificateOutlined,
  ExperimentOutlined,
  TeamOutlined,
  ThunderboltOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import {
  App,
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Empty,
  Input,
  Modal,
  Progress,
  Row,
  Space,
  Tag,
  Tooltip,
  Upload,
  type UploadProps,
} from 'antd';
import { useNavigate } from 'react-router-dom';
import {
  useTemplates,
  createProject,
  createScenario,
  getTemplateById,
  applyTemplate,
  uploadProjectFile,
  startRequirementAnalysis,
  waitForRequirementAnalysis,
  applyGenerationCandidate,
  generatePlanCandidates,
  createSimulation,
  useDashboardKpis,
} from '@/api/modules';
import type { GenerationCandidateRead, RequirementAnalysisRead } from '@/api/dtos/backend';
import { useAppStore } from '@/stores/useAppStore';
import { useCan } from '@/utils/roleGuard';
import { HeroIllustration, KpiCard } from '@/components';
import {
  generationPipeline,
  homeHero,
  homeTemplatePresets,
  productFeatures,
  requirementPlaceholder,
  uploadSlots,
} from '@/config/productContent';
import { INDUSTRY_EXAMPLES } from '@/utils/generateComponents';
import './index.css';

const iconMap: Record<string, React.ReactNode> = {
  PictureOutlined: <PictureOutlined />,
  FileExcelOutlined: <FileExcelOutlined />,
  CodeOutlined: <CodeOutlined />,
  FileTextOutlined: <FileTextOutlined />,
  CommentOutlined: <CommentOutlined />,
  TeamOutlined: <TeamOutlined />,
  DatabaseOutlined: <DatabaseOutlined />,
  RiseOutlined: <RiseOutlined />,
  LinkOutlined: <LinkOutlined />,
};

const templateCoverColors: Record<string, [string, string]> = {
  ecom: ['#dbeafe', '#bfdbfe'],
  coldchain: ['#cffafe', '#a5f3fc'],
  '3c': ['#ede9fe', '#ddd6fe'],
  medical: ['#dcfce7', '#bbf7d0'],
};

/** Backend contracts express confidence and suitability as 0–100 percentages.
 * Accept 0–1 values too so cached records from older builds remain readable. */
function displayPercent(value: number) {
  return Math.round(value <= 1 ? value * 100 : value);
}

const profileLabels: Record<string, string> = {
  industry: '行业',
  warehouse_area_m2: '仓库面积 (㎡)',
  daily_orders: '日均订单量',
  peak_orders_per_hour: '峰值订单量',
  sku_count: 'SKU 数量',
  tote_agv_count: '料箱 AGV',
  pallet_agv_count: '托盘 AGV',
  agv_count: 'AGV / AMR 数量',
  agv_speed_factor: 'AGV 速度倍率',
  inbound_ratio: '入库占比',
  robotic_arm_count: '机械臂',
  pick_station_count: '拣选工位',
  charger_count: '充电桩',
  zones: '规划区域',
  flows: '作业流程',
  objectives: '优化目标',
  device_types: '识别设备',
  sources: '分析资料',
  targets: '目标指标',
  physical: '物理约束',
  business: '业务约束',
  source_count: '附件数量',
};

function formatProfileValue(value: unknown) {
  if (value === null || value === undefined || value === '') return '未提供';
  if (Array.isArray(value)) return value.length ? value.join(' / ') : '未识别';
  if (typeof value === 'object') {
    const labelMap: Record<string, string> = {
      order_completion_rate: '完成率',
      average_wait_seconds: '平均等待',
      device_utilization_rate: '设备利用率',
      length_m: '长(m)',
      width_m: '宽(m)',
      height_m: '高(m)',
      rack_count: '货架数',
      rack_levels: '层数',
      aisle_width_m: '通道(m)',
      max_load_kg: '载荷(kg)',
      agv_turn_radius_m: '转弯半径(m)',
      shifts_per_day: '班次',
      wave_batching: '波次作业',
      order_priority: '订单优先',
      exception_policy: '异常策略',
      budget_million: '预算(万)',
      sla_minutes: 'SLA(分钟)',
      temperature_zones: '温区数',
      fire_doors: '消防门',
    };
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, nested]) => nested !== null && nested !== undefined && nested !== false && nested !== '')
      .map(([key, nested]) => `${labelMap[key] ?? key}: ${nested === true ? '是' : nested}${key.includes('rate') ? '%' : key.includes('seconds') ? '秒' : ''}`);
    return entries.length ? entries.join(' / ') : '未提供';
  }
  return String(value);
}

function _TemplateCover({ cover, name }: { cover: string; name?: string }) {
  const [c1, c2] = templateCoverColors[cover] ?? ['#e2e8f0', '#cbd5e1'];
  return (
    <div
      className="template-cover"
      style={{ background: `linear-gradient(135deg, ${c1} 0%, ${c2} 100%)` }}
    >
      <div className="warehouse-mini">
        <div className="wh-shelf" style={{ left: 10, bottom: 18, width: 30, height: 30 }} />
        <div className="wh-shelf" style={{ left: 45, bottom: 18, width: 30, height: 30 }} />
        <div className="wh-shelf" style={{ right: 10, bottom: 18, width: 30, height: 30 }} />
        <div className="wh-agv" style={{ left: 30, bottom: 10 }} />
        <div className="wh-agv" style={{ right: 30, bottom: 10 }} />
        <div className="wh-path" />
        {name && <div className="wh-name">{name}</div>}
      </div>
    </div>
  );
}

export default function Home() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const setProjectContext = useAppStore((s) => s.setProjectContext);
  const canCreate = useCan('edit_scene');
  const [requirement, setRequirement] = useState('');
  const [uploadedSlots, setUploadedSlots] = useState<Record<string, File>>({});
  /** 已持久化文件引用（project_id → file_id），用于分析时后端读取内容 */
  const [persistedFiles, setPersistedFiles] = useState<Record<string, { file_id: string; project_id: string; name: string }>>({});
  const [generating, setGenerating] = useState(false);
  const [genStep, setGenStep] = useState(0);
  const [showUploads, setShowUploads] = useState(true);
  const [showExampleModal, setShowExampleModal] = useState(false);
  const [analysis, setAnalysis] = useState<RequirementAnalysisRead | null>(null);
  const [analysisOpen, setAnalysisOpen] = useState(false);
  const [confirmedAssumptions, setConfirmedAssumptions] = useState<string[]>([]);
  const [questionAnswers, setQuestionAnswers] = useState<Record<string, string>>({});
  const [editingResult, setEditingResult] = useState(false);
  const [editFields, setEditFields] = useState<Record<string, string>>({});
  const [editAssumptions, setEditAssumptions] = useState<string[]>([]);
  const [candidates, setCandidates] = useState<GenerationCandidateRead[]>([]);
  const [candidateOpen, setCandidateOpen] = useState(false);
  const [generationProjectId, setGenerationProjectId] = useState<string | null>(null);
  const [selectedProjectId] = useState<string | null>(null);
  const [activeOperation, setActiveOperation] = useState<string | null>(null);
  const operationRef = useRef<string | null>(null);
  const pendingProjectsRef = useRef<Record<string, { requestKey: string; projectId?: string }>>(
    (() => {
      try {
        return JSON.parse(sessionStorage.getItem('ican-pending-project-operations-v1') ?? '{}');
      } catch {
        return {};
      }
    })(),
  );

  const savePendingOperations = () => {
    sessionStorage.setItem(
      'ican-pending-project-operations-v1',
      JSON.stringify(pendingProjectsRef.current),
    );
  };

  const pendingOperation = (operationKey: string) => {
    const existing = pendingProjectsRef.current[operationKey];
    if (existing) return existing;
    const created: { requestKey: string; projectId?: string } = { requestKey: crypto.randomUUID() };
    pendingProjectsRef.current[operationKey] = created;
    savePendingOperations();
    return created;
  };

  const completePendingOperation = (operationKey: string) => {
    delete pendingProjectsRef.current[operationKey];
    savePendingOperations();
  };

  const { data: apiTemplates, isError: templatesError } = useTemplates('scene');
  const { data: kpis } = useDashboardKpis();
  const features = productFeatures;
  const steps = generationPipeline;
  const uploads = uploadSlots;

  const beginOperation = (key: string) => {
    if (operationRef.current) return false;
    operationRef.current = key;
    setActiveOperation(key);
    return true;
  };

  const finishOperation = (key: string) => {
    if (operationRef.current !== key) return;
    operationRef.current = null;
    setActiveOperation(null);
  };

  const handleUpload = (slot: string): UploadProps['customRequest'] => (options) => {
    if (!canCreate) {
      options.onError?.(new Error('当前账号仅有查看权限'));
      return;
    }
    if (!(options.file instanceof File)) {
      options.onError?.(new Error('无法读取文件'));
      return;
    }
    setUploadedSlots((state) => ({ ...state, [slot]: options.file as File }));
    options.onSuccess?.({});
    message.success(`${options.file.name} 已加入项目资料，将在创建项目时保存`);
  };

  const persistUploads = async (projectId: string) => {
    const entries = Object.entries(uploadedSlots);
    if (!entries.length) return;
    const results = await Promise.allSettled(
      entries.map(([slot, file]) => uploadProjectFile(projectId, file, slot)),
    );
    const succeeded = entries.filter((_, index) => results[index].status === 'fulfilled').map(([slot, file], index) => {
      const result = results[index] as PromiseFulfilledResult<Awaited<ReturnType<typeof uploadProjectFile>>>;
      return { slot, file, fileId: result.value.id };
    });
    if (succeeded.length) {
      // 记录持久化文件引用（file_id），供 AI 分析时后端读取文本内容
      setPersistedFiles((prev) => {
        const next = { ...prev };
        succeeded.forEach(({ slot, file, fileId }) => {
          next[slot] = { file_id: fileId, project_id: projectId, name: file.name };
        });
        return next;
      });
      setUploadedSlots((state) => {
        const next = { ...state };
        succeeded.forEach(({ slot }) => delete next[slot]);
        return next;
      });
    }
    const failed = results.length - succeeded.length;
    if (failed) message.warning(`${failed} 个资料文件保存失败，可在项目中心重新上传`);
  };

  /* Legacy direct-generation flow retained temporarily for migration reference.
  const handleLegacyGenerate = async () => {
    if (!canCreate) {
      message.warning('当前账号仅有查看权限，不能创建项目');
      return;
    }
    const normalizedRequirement = requirement.trim();
    if (!normalizedRequirement) {
      message.warning('请先输入需求');
      return;
    }
    const operationKey = `generate:${normalizedRequirement}`;
    if (!beginOperation(operationKey)) return;

    setGenerating(true);
    setGenStep(0);
    const pending = pendingOperation(operationKey);
    let projectId = pending.projectId;
    try {
      if (!projectId) {
        const project = await createProject(
          {
            name: normalizedRequirement.slice(0, 40),
            requirement: normalizedRequirement,
          },
          pending.requestKey,
        );
        projectId = project.id;
        pending.projectId = projectId;
        savePendingOperations();
      }
      await persistUploads(projectId);
      // Generate real components from the requirement text — fixes the
      // "empty components" bug that broke the data closed loop.
      const { components, canvas, warnings } = generateComponentsFromRequirement(normalizedRequirement);
      if (warnings.length > 0) {
        message.warning(`部分设备无法放置：${warnings.join('；')}`, 5);
      }
      const scn = await createScenario(
        {
          project_id: projectId,
          name: `${normalizedRequirement.slice(0, 20)}场景`,
          data: {
            components,
            canvas,
            schema_version: '1.0',
          },
        },
        pending.requestKey,
      );
      completePendingOperation(operationKey);
      setProjectContext({ projectId, scenarioId: scn.id });
      const interval = setInterval(() => {
        setGenStep((prev) => {
          if (prev >= 6) {
            clearInterval(interval);
            setGenerating(false);
            finishOperation(operationKey);
            message.success(`方案已创建（项目: ${projectId} / 场景: ${scn.id}）`);
            setTimeout(() => navigate(`/editor?projectId=${projectId}&scenarioId=${scn.id}`), 800);
            return 6;
          }
          return prev + 1;
        });
      }, 500);
    } catch (err: unknown) {
      setGenerating(false);
      finishOperation(operationKey);
      const detail = err instanceof Error ? err.message : '创建失败，请稍后重试';
      message.error(projectId ? `${detail}；项目已保留，再次点击可继续创建场景` : detail);
    }
  };
  */

  const fileToDataUrl = (file: File): Promise<string | undefined> =>
    new Promise((resolve) => {
      if (!file.type.startsWith('image/')) {
        resolve(undefined);
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        const result = typeof reader.result === 'string' ? reader.result : '';
        if (!result) {
          resolve(undefined);
          return;
        }
        // Compress oversized floorplan images so the analysis request stays fast
        const img = new Image();
        img.onload = () => {
          const maxEdge = 1280;
          const scale = Math.min(1, maxEdge / Math.max(img.width, img.height, 1));
          const canvas = document.createElement('canvas');
          canvas.width = Math.max(1, Math.round(img.width * scale));
          canvas.height = Math.max(1, Math.round(img.height * scale));
          const ctx = canvas.getContext('2d');
          if (!ctx) {
            resolve(result);
            return;
          }
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          resolve(canvas.toDataURL('image/jpeg', 0.82));
        };
        img.onerror = () => resolve(result);
        img.src = result;
      };
      reader.onerror = () => resolve(undefined);
      reader.readAsDataURL(file);
    });

  const buildAnalysisSources = async (projectId?: string | null) => {
    const kinds = ['floorplan', 'orders', 'robot', 'rules', 'other'] as const;
    // 已持久化文件 → 带 file_id/project_id（后端读取正文或平面图图片参与分析）
    const persisted = Object.entries(persistedFiles).map(([slot, ref]) => ({
      kind: (kinds.includes(slot as typeof kinds[number]) ? slot : 'other') as typeof kinds[number],
      name: ref.name,
      file_id: ref.file_id,
      project_id: ref.project_id,
    }));
    // 尚未持久化的本地文件 → 平面图压缩为 data:image/*，文本类直接读取前 3000 字
    const textExts = ['.txt', '.csv', '.json', '.yaml', '.yml', '.md'];
    const local = await Promise.all(
      Object.entries(uploadedSlots).map(async ([slot, file]) => {
        let content: string | undefined;
        const lower = file.name.toLowerCase();
        if (slot === 'floorplan' && file.type.startsWith('image/')) {
          content = await fileToDataUrl(file);
        } else if (textExts.some((ext) => lower.endsWith(ext))) {
          try {
            content = (await file.text()).slice(0, 3000);
          } catch {
            content = undefined;
          }
        }
        return {
          kind: (kinds.includes(slot as typeof kinds[number]) ? slot : 'other') as typeof kinds[number],
          name: file.name,
          file_id: undefined,
          project_id: projectId ?? undefined,
          content,
        };
      }),
    );
    return [...persisted, ...local];
  };

  const handleGenerate = async () => {
    if (!canCreate) {
      message.warning('当前账号仅有查看权限，不能创建项目');
      return;
    }
    const normalizedRequirement = requirement.trim();
    if (!normalizedRequirement) {
      message.warning('请先输入需求');
      return;
    }
    const operationKey = `analyze:${normalizedRequirement}`;
    if (!beginOperation(operationKey)) return;

    setGenerating(true);
    setGenStep(0);
    try {
      const sources = await buildAnalysisSources(selectedProjectId);
      const started = await startRequirementAnalysis({
        requirement: normalizedRequirement,
        project_id: selectedProjectId ?? undefined,
        sources,
      });
      // Agens analysis runs as a durable backend job. Polling keeps the page
      // responsive and survives a slow model without a browser/proxy timeout.
      const result = await waitForRequirementAnalysis(started.job_id, () => {
        setGenStep(1);
      });
      if (selectedProjectId) setGenerationProjectId(selectedProjectId);
      setAnalysis(result);
      setConfirmedAssumptions([...result.assumptions]);
      setQuestionAnswers({});
      setAnalysisOpen(true);
    } catch (err: unknown) {
      const responseDetail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      const detail = typeof responseDetail === 'string'
        ? responseDetail
        : err instanceof Error ? err.message : '需求分析失败，请稍后重试';
      message.error(detail.includes('LLM_ANALYSIS_NOT_CONFIGURED') ? '尚未配置 Agnes API Key：请在后端 services/api/.env 中填写 ICAN_AGNES_API_KEY 后重启服务。' : detail);
    } finally {
      setGenerating(false);
      finishOperation(operationKey);
    }
  };

  const handleEditResult = () => {
    if (!analysis) return;
    const fields: Record<string, string> = {};
    for (const [k, v] of Object.entries(analysis.profile)) {
      fields[k] = Array.isArray(v) ? v.join('、') : v == null ? '' : String(v);
    }
    setEditFields(fields);
    setEditAssumptions([...analysis.assumptions]);
    setEditingResult(true);
  };

  const handleSaveEdit = () => {
    if (!analysis) return;
    const profile: Record<string, unknown> = { ...analysis.profile };
    const nowFilled: string[] = [];
    for (const [k, v] of Object.entries(editFields)) {
      if (['warehouse_area_m2', 'daily_orders', 'peak_orders_per_hour', 'sku_count', 'tote_agv_count', 'pallet_agv_count', 'agv_count', 'robotic_arm_count', 'pick_station_count', 'charger_count'].includes(k)) {
        profile[k] = v ? Number(v) : null;
      } else if (['zones', 'flows', 'objectives'].includes(k)) {
        profile[k] = v ? v.split('、').map((s) => s.trim()).filter(Boolean) : [];
      } else {
        profile[k] = v || null;
      }
      const oldVal = analysis.profile[k];
      const newVal = profile[k];
      const isEmpty = (x: unknown) => x === null || x === undefined || x === '' || (Array.isArray(x) && x.length === 0);
      if (isEmpty(oldVal) && !isEmpty(newVal)) {
        nowFilled.push(k);
      }
    }
    // 已填写字段对应的待确认项自动消除
    const fieldQuestionKeywords: Record<string, string[]> = {
      daily_orders: ['日均订单量', '峰值系数'],
      peak_orders_per_hour: ['日均订单量', '峰值系数'],
      flows: ['作业', '拣选', '出库', '入库'],
      tote_agv_count: ['AGV', 'AMR', '料箱'],
      pallet_agv_count: ['AGV', 'AMR', '托盘'],
      agv_count: ['AGV', 'AMR'],
    };
    const fieldAssumptionKeywords: Record<string, string[]> = {
      daily_orders: ['日均订单量'],
      flows: ['入库', '拣选', '出库'],
      tote_agv_count: ['AGV', '料箱'],
      pallet_agv_count: ['AGV', '托盘'],
      agv_count: ['AGV'],
    };
    const keywords = new Set<string>();
    nowFilled.forEach((f) => (fieldQuestionKeywords[f] ?? []).forEach((kw) => keywords.add(kw)));
    const keptQuestions = analysis.questions.filter((q) => ![...keywords].some((kw) => q.includes(kw)));
    const removedQuestions = analysis.questions.filter((q) => [...keywords].some((kw) => q.includes(kw)));
    // 自动填写已消除问题的答案
    const autoAnswers: Record<string, string> = {};
    removedQuestions.forEach((q) => { autoAnswers[q] = '已通过字段填写完成'; });
    setQuestionAnswers((prev) => ({ ...prev, ...autoAnswers }));
    // 对应假设也标记已确认
    const aKeywords = new Set<string>();
    nowFilled.forEach((f) => (fieldAssumptionKeywords[f] ?? []).forEach((kw) => aKeywords.add(kw)));
    const keptAssumptions = analysis.assumptions.filter((a) => ![...aKeywords].some((kw) => a.includes(kw)));
    setConfirmedAssumptions((prev) => prev.filter((a) => keptAssumptions.includes(a)));
    setAnalysis({ ...analysis, profile, assumptions: keptAssumptions, questions: keptQuestions });
    setEditingResult(false);
    message.success('分析结果已更新，已填字段对应的待确认项已自动消除');
  };

  const handleGenerateCandidates = async () => {
    if (!analysis) return;
    if (analysis.questions.some((q) => !questionAnswers[q]?.trim())) {
      message.warning('请回答所有待确认项后再生成方案');
      return;
    }
    const operationKey = `candidates:${analysis.job_id}`;
    if (!beginOperation(operationKey)) return;
    const pending = pendingOperation(operationKey);
    let projectId = generationProjectId ?? pending.projectId;
    setGenerating(true);
    setGenStep(2);
    try {
      // 项目创建（先持久化文件，再二次分析，确保附件参与）
      if (!projectId) {
        const project = await createProject(
          { name: requirement.trim().slice(0, 40), requirement: requirement.trim() },
        );
        projectId = project.id;
        pending.projectId = project.id;
        setGenerationProjectId(project.id);
        savePendingOperations();
      }
      await persistUploads(projectId);
      // 若首次分析已成功使用 Agnes 多模态语义分析，直接复用 job_id 避免双倍消耗额度与 429 覆盖
      let targetJobId = analysis.job_id;
      if (analysis.analysis_method !== 'agnes_structured_output') {
        const enrichedReq = requirement + '\n\n' +
          Object.entries(analysis.profile)
            .filter(([_, v]) => v != null && !(Array.isArray(v) && v.length === 0))
            .map(([k, v]) => Array.isArray(v) ? `${k}: ${v.join('、')}` : `${k}: ${v}`)
            .join('\n');
        const sources = await buildAnalysisSources(projectId);
        const started = await startRequirementAnalysis({
          requirement: enrichedReq,
          project_id: projectId,
          sources,
        });
        const freshAnalysis = await waitForRequirementAnalysis(started.job_id, () => setGenStep(3));
        setAnalysis(freshAnalysis);
        setConfirmedAssumptions(freshAnalysis.assumptions.filter(
          (a) => confirmedAssumptions.includes(a),
        ));
        targetJobId = freshAnalysis.job_id;
      }
      setGenStep(3);
      const result = await generatePlanCandidates({
        job_id: targetJobId,
        profile: analysis.profile,
        assumptions: confirmedAssumptions,
        questions: questionAnswers,
      });
      setCandidates(result.candidates);
      setAnalysisOpen(false);
      setCandidateOpen(true);
    } catch (err: unknown) {
      message.error(err instanceof Error ? err.message : '候选方案生成失败，请稍后重试');
    } finally {
      setGenerating(false);
      finishOperation(operationKey);
    }
  };

  const handleSelectCandidate = async (candidate: GenerationCandidateRead) => {
    if (!generationProjectId) {
      message.error('项目尚未创建，请重新生成候选方案');
      return;
    }
    const operationKey = `select-candidate:${candidate.id}`;
    if (!beginOperation(operationKey)) return;
    setGenerating(true);
    setGenStep(4);
    try {
      const scn = analysis
        ? await applyGenerationCandidate(
            analysis.job_id,
            candidate.id,
            generationProjectId,
            `${candidate.title}场景`,
          )
        : await createScenario(
            { project_id: generationProjectId, name: `${candidate.title}场景`, data: candidate.data },
          );
      completePendingOperation(`candidates:${analysis?.job_id}`);
      setProjectContext({ projectId: generationProjectId, scenarioId: scn.id });
      setCandidateOpen(false);
      message.success('方案已保存，可继续在编辑器中调整');
      navigate(`/editor?projectId=${generationProjectId}&scenarioId=${scn.id}`);
    } catch (err: unknown) {
      message.error(err instanceof Error ? err.message : '保存方案失败，请重试');
    } finally {
      setGenerating(false);
      finishOperation(operationKey);
    }
  };

  const handleUseExample = () => {
    setShowExampleModal(true);
  };

  const handleSelectExample = (example: typeof INDUSTRY_EXAMPLES[number]) => {
    setRequirement(example.requirement);
    setShowExampleModal(false);
    message.info(`已填入「${example.name}」示例需求，点击开始生成即可创建场景`);
  };

  const handleTemplateAction = async (
    templateId: string,
    tplTitle: string,
    action: 'preview' | 'use' | 'quick',
  ) => {
    if (action !== 'preview' && !canCreate) {
      message.warning('当前账号仅有查看权限，不能套用模板');
      return;
    }
    const operationKey = `${action}:${templateId}`;
    if (!beginOperation(operationKey)) return;
    const pending = action === 'preview' ? undefined : pendingOperation(operationKey);
    let projectId = pending?.projectId;
    try {
      if (action === 'preview') {
        const detail = await getTemplateById(templateId);
        if (!detail) throw new Error('模板不存在或已下架');
        message.info(`「${tplTitle}」包含 ${detail.data.components.length} 个场景组件`);
        return;
      }

      const projectName = action === 'quick' ? `快速体验-${tplTitle}` : tplTitle;
      if (!projectId) {
        const project = await createProject({
          name: projectName,
          requirement: `${action === 'quick' ? '快速体验' : '使用模板'} ${tplTitle}`,
        });
        projectId = project.id;
        if (pending) {
          pending.projectId = projectId;
          savePendingOperations();
        }
      }
      await persistUploads(projectId);
      const scn = await applyTemplate(templateId, {
        project_id: projectId,
        name: `${tplTitle}场景`,
      });
      completePendingOperation(operationKey);
      setProjectContext({ projectId, scenarioId: scn.id });

      if (action === 'use') {
        message.success(`已从「${tplTitle}」创建场景，跳转编辑器`);
        setTimeout(() => navigate(`/editor?projectId=${projectId}&scenarioId=${scn.id}`), 600);
      } else {
        message.success('快速体验场景已创建');
        const robotCount = Math.max(1, scn.data.components.filter((component) => component.type === 'agv').length || 8);
        const simulation = await createSimulation({
          project_id: projectId,
          scenario_id: scn.id,
          robot_count: robotCount,
          order_count: Math.max(20, robotCount * 5),
          random_seed: Date.now() % 100000,
        });
        setProjectContext({ projectId, scenarioId: scn.id, simulationId: simulation.id });
        setTimeout(() => navigate(`/simulation?projectId=${projectId}&scenarioId=${scn.id}&simulationId=${simulation.id}`), 800);
      }
    } catch (err: unknown) {
      const detail = err instanceof Error ? err.message : '操作失败，请稍后重试';
      message.error(projectId ? `${detail}；项目已保留，请重试当前操作` : detail);
    } finally {
      finishOperation(operationKey);
    }
  };

  return (
    <div className="page-container home-page">
      {/* Hero Banner */}
      <div className="hero-banner">
        <div className="grid-overlay" aria-hidden="true" />
        <div className="hero-text">
          <div className="hero-eyebrow">
            <span className="hero-eyebrow-dot" aria-hidden="true" />
            参数化黄金样板 · 一言直达 3D 数字孪生
          </div>
          <h1 className="hero-title">
            用自然语言，
            <br />
            <span className="hero-title-accent">生成并进化</span>无人仓方案
          </h1>
          <p className="hero-subtitle">{homeHero.subtitle}</p>
          <div className="hero-actions">
            <Button
              type="primary"
              size="large"
              icon={<RocketOutlined />}
              className="hero-btn-primary"
              onClick={() => document.querySelector<HTMLTextAreaElement>('.requirement-input')?.focus()}
            >
              一句话开始造厂
            </Button>
            <Button
              size="large"
              className="hero-btn-secondary"
              onClick={() => navigate('/resource')}
            >
              浏览黄金样板库
            </Button>
          </div>
          <div className="hero-stats-bar">
            <div className="hero-stat-item">
              <span className="hero-stat-value">{homeTemplatePresets.length}</span>
              <span className="hero-stat-label">行业场景模板</span>
            </div>
            <div className="hero-stat-divider" aria-hidden="true" />
            <div className="hero-stat-item">
              <span className="hero-stat-value">{steps.length}</span>
              <span className="hero-stat-label">智能生成步骤</span>
            </div>
            <div className="hero-stat-divider" aria-hidden="true" />
            <div className="hero-stat-item">
              <span className="hero-stat-value">{features.length}</span>
              <span className="hero-stat-label">核心能力模块</span>
            </div>
          </div>
        </div>

        <div className="hero-showcase">
          <div className="hero-showcase-canvas">
            <HeroIllustration variant="isometric" height={272} />
          </div>
        </div>
      </div>

      {/* 真实后端 KPI 概览 */}
      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        {[
          { key: 'projects', title: '项目总数', value: kpis?.projects ?? 0, color: '#b5835f', icon: <FolderOutlined /> },
          { key: 'scenarios', title: '场景总数', value: kpis?.scenarios ?? 0, color: '#9e7f63', icon: <AppstoreOutlined /> },
          { key: 'simulations', title: '仿真运行', value: kpis?.simulations ?? 0, color: '#4e8c6e', icon: <ThunderboltOutlined /> },
          {
            key: 'completion',
            title: '平均完成率',
            value: kpis ? `${Math.round((kpis.average_completion_rate ?? 0) * 100)}%` : '--',
            color: '#c9964c',
            icon: <CheckCircleOutlined />,
          },
        ].map((item) => (
          <Col xs={12} md={6} key={item.key}>
            <KpiCard
              size="small"
              showDelta={false}
              icon={item.icon}
              data={{ title: item.title, value: item.value, iconColor: item.color }}
            />
          </Col>
        ))}
      </Row>

      {/* 主要内容区 */}
      <div className="home-grid">
        <div className="home-main">
          {!canCreate && (
            <Alert
              type="info"
              showIcon
              message="当前为只读模式"
              description="你可以浏览模板和已有项目，但不能创建项目、上传资料或套用模板。"
              style={{ marginBottom: 16 }}
            />
          )}
          {/* 需求输入 — 对齐 Front-images：纯输入卡 + 双按钮 */}
          <div className="section-card">
            <div className="section-title">
              <span className="icon">{iconMap.CommentOutlined}</span>
              请输入需求
            </div>
            <div className="requirement-input-wrap">
              <Input.TextArea
                value={requirement}
                onChange={(e) => setRequirement(e.target.value)}
                placeholder={requirementPlaceholder}
                maxLength={500}
                showCount={{ formatter: ({ count }) => `${count}/500` }}
                autoSize={{ minRows: 4, maxRows: 8 }}
                className="requirement-input"
                disabled={!canCreate || generating || Boolean(activeOperation)}
              />
              <div className="requirement-actions">
                <Button
                  type="primary"
                  size="large"
                  icon={<RocketOutlined />}
                  onClick={handleGenerate}
                  loading={generating}
                  disabled={!canCreate || (Boolean(activeOperation) && !generating)}
                >
                  {generating ? '生成中...' : '开始生成'}
                </Button>
                <Button
                  size="large"
                  icon={<ExperimentOutlined />}
                  onClick={() => navigate('/requirement')}
                  disabled={Boolean(activeOperation)}
                >
                  一句话生成无人仓
                </Button>
                <Button
                  size="large"
                  icon={<FileTextOutlined />}
                  onClick={handleUseExample}
                  disabled={!canCreate || Boolean(activeOperation)}
                >
                  查看示例
                </Button>
              </div>
              {generating && (
                <div className="req-progress">
                  <div className="req-progress-label">
                    {[
                      '正在分析需求、资料和约束条件',
                      '正在等待分析完成',
                      '正在基于补充信息重新分析',
                      '正在生成候选方案',
                      '正在保存并构建场景',
                    ][genStep] ?? '处理中...'}
                  </div>
                  <Progress
                    percent={[25, 50, 62, 78, 92][genStep] ?? 25}
                    showInfo={false}
                    strokeColor={{ from: '#b5835f', to: '#d3b290' }}
                  />
                </div>
              )}
            </div>
          </div>

          {/* 4 个文件上传（默认展开，与 Front-images 对齐） */}
          <div className="section-card">
            <div
              className="section-title section-title-between"
              style={{ marginBottom: 16, cursor: 'pointer' }}
              onClick={() => setShowUploads(!showUploads)}
            >
              <span className="section-title-left">
                <span className="icon">{iconMap.FileTextOutlined}</span>
                补充资料{' '}
                <span style={{ fontSize: 12, color: '#918275', fontWeight: 400 }}>
                  （{showUploads ? '点击收起' : '点击展开，非必填'}）
                </span>
              </span>
              <span style={{ fontSize: 12, color: '#918275', fontWeight: 400 }}>
                {Object.keys(uploadedSlots).length} / {uploads.length} 已上传
                <span style={{ marginLeft: 8 }}>{showUploads ? '▲' : '▼'}</span>
              </span>
            </div>
            {showUploads && (
              <div className="upload-grid">
                {uploads.map((item) => (
                  <div
                    key={item.slot}
                    className={`upload-card ${uploadedSlots[item.slot] ? 'uploaded' : ''}`}
                  >
                    <div
                      className="upload-card-icon"
                      style={{ background: `${item.iconColor}18`, color: item.iconColor }}
                    >
                      {iconMap[item.iconName]}
                    </div>
                    <div className="upload-card-body">
                      <div className="upload-card-title">{item.title}</div>
                      <div className="upload-card-desc">{item.description}</div>
                      <Upload
                        accept={item.accept}
                        customRequest={handleUpload(item.slot)}
                        showUploadList={false}
                        maxCount={1}
                        disabled={!canCreate}
                      >
                        <Button
                          type="default"
                          icon={<CloudUploadOutlined />}
                          className="upload-btn"
                        >
                          {uploadedSlots[item.slot] ? '待保存 · 重新选择' : '选择文件'}
                        </Button>
                      </Upload>
                    </div>
                    {uploadedSlots[item.slot] && (
                      <CheckCircleFilled
                        style={{
                          position: 'absolute',
                          top: 12,
                          right: 12,
                          color: '#22c55e',
                          fontSize: 18,
                        }}
                      />
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 热门场景模板 */}
          <div className="section-card">
            <div className="section-title section-title-between" style={{ marginBottom: 16 }}>
              <span className="section-title-left">
                <span className="icon">🔥</span>
                热门场景模板
              </span>
              <a className="more-link" onClick={() => navigate('/resource')}>
                查看更多模板 →
              </a>
            </div>
            <div className="template-grid">
              {templatesError ? (
                <Alert
                  type="error"
                  showIcon
                  message="场景模板加载失败"
                  description="已根据预设展示推荐模板，仍可继续使用「开始生成」。"
                  style={{ gridColumn: '1 / -1' }}
                />
              ) : null}
              {/* 热门模板 — 对齐 Front-images/image01：固定展示 4 类（电商中型仓/冷链多温区仓/3C高错订/医药仓） */}
              {homeTemplatePresets.map((preset) => {
                const matched = apiTemplates?.find((tpl) => ((tpl as { cover?: string }).cover ?? '') === preset.key);
                const templateId = matched ? matched.id : `preset-${preset.key}`;
                return (
                  <div key={preset.key} className="template-card-item">
                    <HeroIllustration variant={preset.key} height={110} />
                    <div className="template-card-body">
                      <div className="template-card-title">{preset.title}</div>
                      <div className="template-card-desc">{preset.description}</div>
                      <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 10 }}>
                        <Button
                          size="small"
                          type="primary"
                          icon={<PlayCircleOutlined />}
                          loading={activeOperation === `quick:${templateId}`}
                          disabled={!canCreate || Boolean(activeOperation) || generating}
                          onClick={() => {
                            if (matched) {
                              void handleTemplateAction(matched.id, preset.title, 'quick');
                            } else {
                              const example = INDUSTRY_EXAMPLES.find((e) => e.cover === preset.key);
                              if (example) handleSelectExample(example);
                              else message.info(`「${preset.title}」演示模板即将就绪`);
                            }
                          }}
                        >
                          快捷体验
                        </Button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* 右侧 7 步流程（对齐 Front-images：编号圆+连接线） */}
        <div className="home-aside">
          <div className="section-card flow-card">
            <div className="section-title">生成流程预览</div>
            <div className="flow-list">
              {steps.map((s) => (
                <div
                  key={s.index}
                  className={`flow-step${generating && genStep >= s.index ? ' is-active' : ''}`}
                >
                  <div className="flow-index">{s.index}</div>
                  <div className="flow-body">
                    <div className="flow-title">{s.title}</div>
                    <div className="flow-desc">{s.description}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* 5 大特性 */}
      <div className="section-card features-section">
        <div className="features-grid">
          {features.map((f) => (
            <Tooltip key={f.title} title={f.description} placement="top">
              <div className="feature-item">
                <div
                  className="feature-icon"
                  style={{ background: `${f.iconColor}18`, color: f.iconColor }}
                >
                  {iconMap[f.iconName]}
                </div>
                <div className="feature-text">
                  <div className="feature-title">{f.title}</div>
                  <div className="feature-desc">{f.description}</div>
                </div>
              </div>
            </Tooltip>
          ))}
        </div>
      </div>

      <Modal
        title={
          <div className="analysis-modal-title">
            <span className="analysis-modal-title-dot" />
            <span>需求分析结果</span>
            {analysis && (() => {
              const method = String(analysis.analysis_method ?? '');
              if (method === 'agnes_structured_output' || method === 'llm') {
                return <span className="analysis-source-badge is-ai"><CheckCircleFilled /> Agnes 结构化分析</span>;
              }
              if (method === 'interrupted') {
                return <span className="analysis-source-badge is-error"><WarningOutlined /> 任务已中断</span>;
              }
              return <span className="analysis-source-badge is-rule"><WarningOutlined /> 规则兜底分析</span>;
            })()}
          </div>
        }
        open={analysisOpen}
        onCancel={() => setAnalysisOpen(false)}
        width={940}
        className="analysis-modal"
        centered
        footer={
          <div className="analysis-modal-footer">
            {analysis && !editingResult ? (
              <div className="analysis-footer-meta">
                已确认 <b>{confirmedAssumptions.length}/{analysis.assumptions.length}</b> 项假设
                {analysis.questions.length > 0 && (
                  <>
                    <span className="analysis-footer-sep">·</span>
                    已答复 <b>{analysis.questions.filter((q) => (questionAnswers[q] ?? '').trim()).length}/{analysis.questions.length}</b> 项待确认
                  </>
                )}
              </div>
            ) : (
              <div className="analysis-footer-meta">
                {editingResult ? '修改后将重新计算并保存业务画像与假设' : ''}
              </div>
            )}
            <div className="analysis-footer-actions">
              {editingResult ? (
                <>
                  <Button onClick={() => setEditingResult(false)}>取消编辑</Button>
                  <Button type="primary" onClick={handleSaveEdit}>保存修改</Button>
                </>
              ) : (
                <>
                  <Button icon={<EditOutlined />} onClick={handleEditResult}>编辑分析结果</Button>
                  <Button type="primary" icon={<RocketOutlined />} loading={generating} onClick={() => void handleGenerateCandidates()}>
                    确认并生成 3 个候选方案
                  </Button>
                </>
              )}
            </div>
          </div>
        }
      >
        {analysis && (() => {
          const p = analysis.profile;
          const checks = [
            p.industry != null && p.industry !== '',
            p.warehouse_area_m2 != null,
            p.daily_orders != null,
            p.peak_orders_per_hour != null,
            p.sku_count != null,
            p.agv_count != null || p.tote_agv_count != null || p.pallet_agv_count != null,
            p.agv_speed_factor != null,
            p.inbound_ratio != null,
            p.robotic_arm_count != null,
          ];
          const extracted = checks.filter(Boolean).length;
          const completePct = Math.round((extracted / checks.length) * 100);
          const method = String(analysis.analysis_method ?? '');
          const isAI = method === 'agnes_structured_output' || method === 'llm';

          const metricKeys = new Set([
            'agv_count',
            'tote_agv_count',
            'pallet_agv_count',
            'robotic_arm_count',
            'pick_station_count',
            'charger_count',
            'warehouse_area_m2',
            'daily_orders',
            'peak_orders_per_hour',
            'sku_count',
            'inbound_ratio',
            'agv_speed_factor',
          ]);

          const profileEntries = Object.entries(analysis.profile).filter(([key, value]) => {
            if (key === 'source_count' && (!value || value === 0)) return false;
            if (['targets', 'physical', 'business'].includes(key)) {
              return formatProfileValue(value) !== '未提供';
            }
            return true;
          });

          const metricEntries = profileEntries.filter(([key]) => metricKeys.has(key));
          const detailEntries = profileEntries.filter(([key]) => !metricKeys.has(key));

          const formatEntryVal = (key: string, value: unknown) => {
            if (key === 'inbound_ratio' && typeof value === 'number') return `${Math.round(value * 100)}%`;
            if (key === 'agv_speed_factor' && typeof value === 'number') return `${value}x`;
            return formatProfileValue(value);
          };

          const designMeta: Record<string, { label: string; icon: React.ReactNode; tone: string }> = {
            traffic_policy: { label: '通行与路网策略', icon: <NodeIndexOutlined />, tone: 'sand' },
            collision_policy: { label: '防碰撞与预约机制', icon: <SafetyCertificateOutlined />, tone: 'sage' },
            charging_policy: { label: '能源与回充策略', icon: <ThunderboltOutlined />, tone: 'emerald' },
            workflow_summary: { label: '端到端作业链路', icon: <PlayCircleOutlined />, tone: 'amber' },
          };

          const designEntries = analysis.operational_design && typeof analysis.operational_design === 'object'
            ? Object.entries(analysis.operational_design).filter(([, v]) => v != null && String(v).trim() !== '')
            : [];

          const allAssumptionsChecked =
            analysis.assumptions.length > 0 && confirmedAssumptions.length === analysis.assumptions.length;

          return (
            <div className="analysis-body">
              {/* 顶部摘要 + 完整度概览 */}
              <div className="analysis-hero-card">
                <div className="analysis-hero-main">
                  <p className="analysis-summary-text">{analysis.summary || '未识别到结构化信息'}</p>
                  {analysis.source_summary?.length ? (
                    <div className="analysis-sources">
                      输入来源：{analysis.source_summary.join(' · ')}
                    </div>
                  ) : null}
                  {!isAI && method !== 'interrupted' && (
                    <div className="analysis-fallback-note">
                      <WarningOutlined /> AI 模型未配置或调用失败，当前展示为规则兜底解析结果
                    </div>
                  )}
                  {method === 'interrupted' && (
                    <div className="analysis-fallback-note is-error">
                      <WarningOutlined /> 分析任务被中断（服务重启），请重新发起分析
                    </div>
                  )}
                </div>
                <div className="analysis-completeness">
                  <div className="completeness-ring-label">字段完整度</div>
                  <div className="completeness-score num-font">
                    <span>{extracted}</span><small>/{checks.length}</small>
                  </div>
                  <Progress
                    percent={completePct}
                    showInfo={false}
                    size="small"
                    strokeColor={extracted >= 5 ? '#4e8c6e' : '#c9964c'}
                    trailColor="#eadfce"
                  />
                  <span className={`completeness-pill ${extracted >= 5 ? 'is-high' : 'is-low'}`}>
                    {extracted >= 5 ? '完整度较高' : '建议补充'}
                  </span>
                </div>
              </div>

              {/* 风险提示 */}
              {analysis.risks?.length ? (
                <div className="analysis-risk-box">
                  <div className="analysis-risk-head">
                    <WarningOutlined /> 风险提示（{analysis.risks.length}）
                  </div>
                  <ul className="analysis-risk-list">
                    {analysis.risks.map((risk, idx) => (
                      <li key={`${idx}-${risk.slice(0, 12)}`}>{risk}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {/* 业务流程设计建议（结构化卡片，告别原始 JSON） */}
              {designEntries.length > 0 && (
                <section className="analysis-section">
                  <div className="analysis-section-head">
                    <span className="analysis-section-title">业务流程设计建议</span>
                    <span className="analysis-section-sub">由模型结合场型与规模自动规划</span>
                  </div>
                  <div className="analysis-design-grid">
                    {designEntries.map(([key, val]) => {
                      const meta = designMeta[key] ?? { label: key, icon: <FileTextOutlined />, tone: 'sand' };
                      const rawText = typeof val === 'string' ? val : JSON.stringify(val, null, 2);
                      const isWorkflow = key === 'workflow_summary';
                      return (
                        <div key={key} className={`design-card ${isWorkflow ? 'design-card--wide' : ''}`}>
                          <div className="design-card-head">
                            <span className={`design-icon tone-${meta.tone}`}>{meta.icon}</span>
                            <span className="design-label">{meta.label}</span>
                          </div>
                          <div className="design-text">{rawText}</div>
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* 识别出的业务画像 */}
              <section className="analysis-section">
                <div className="analysis-section-head">
                  <span className="analysis-section-title">{editingResult ? '编辑业务画像' : '识别出的业务画像'}</span>
                  {!editingResult && (
                    <span className="analysis-section-sub">共识别 {profileEntries.length} 个维度</span>
                  )}
                </div>

                {editingResult ? (
                  <div className="analysis-edit-grid">
                    {Object.keys(analysis.profile).map((key) => (
                      <div key={key} className="analysis-edit-item">
                        <label>{profileLabels[key] ?? key}</label>
                        <Input
                          size="small"
                          value={editFields[key] ?? ''}
                          onChange={(e) => setEditFields((prev) => ({ ...prev, [key]: e.target.value }))}
                        />
                      </div>
                    ))}
                  </div>
                ) : (
                  <>
                    <div className="analysis-kpi-grid">
                      {metricEntries.map(([key, value]) => {
                        const displayVal = formatEntryVal(key, value);
                        const empty = displayVal === '未提供' || displayVal === '—';
                        return (
                          <div key={key} className={`analysis-kpi-tile ${empty ? 'is-empty' : ''}`}>
                            <span className="tile-label">{profileLabels[key] ?? key}</span>
                            <span className="tile-val num-font">{displayVal}</span>
                          </div>
                        );
                      })}
                    </div>
                    {detailEntries.length > 0 && (
                      <div className="analysis-detail-list">
                        {detailEntries.map(([key, value]) => (
                          <div key={key} className="analysis-detail-row">
                            <span className="detail-label">{profileLabels[key] ?? key}</span>
                            <span className="detail-val">{formatEntryVal(key, value)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </section>

              {/* 确认假设与待确认项 */}
              <section className="analysis-section">
                <div className="analysis-section-head">
                  <span className="analysis-section-title">
                    {editingResult ? '编辑假设条件' : '确认假设与待确认项'}
                  </span>
                  {!editingResult && (
                    <span className="analysis-section-sub">请勾选可接受的假设并补充关键未知项</span>
                  )}
                </div>

                {editingResult ? (() => {
                  const fieldAQKeywords: Record<string, string[]> = {
                    daily_orders: ['日均订单量', '峰值系数'],
                    peak_orders_per_hour: ['日均订单量', '峰值系数'],
                    flows: ['入库', '拣选', '出库', '作业'],
                    tote_agv_count: ['AGV', '料箱', 'AMR'],
                    pallet_agv_count: ['AGV', '托盘', 'AMR'],
                    agv_count: ['AGV', 'AMR'],
                  };
                  const nowEditingFilled = Object.entries(editFields)
                    .filter(([_, v]) => v != null && v !== '')
                    .map(([k]) => k);
                  const liveKeywords = new Set<string>();
                  nowEditingFilled.forEach((f) => (fieldAQKeywords[f] ?? []).forEach((kw) => liveKeywords.add(kw)));
                  const keptEditAssumptions = editAssumptions.filter(
                    (a) => ![...liveKeywords].some((kw) => a.includes(kw)),
                  );
                  const keptEditQuestions = analysis.questions.filter(
                    (q) => ![...liveKeywords].some((kw) => q.includes(kw)),
                  );
                  const resolvedAssumptionCount = editAssumptions.length - keptEditAssumptions.length;
                  const resolvedQuestionCount = analysis.questions.length - keptEditQuestions.length;
                  return (
                    <div>
                      {resolvedAssumptionCount > 0 && (
                        <Alert
                          type="success"
                          showIcon
                          style={{ marginBottom: 10, fontSize: 12 }}
                          message={`${resolvedAssumptionCount} 项假设已通过字段填写自动消除`}
                        />
                      )}
                      {keptEditAssumptions.length === 0 && resolvedAssumptionCount === 0 && (
                        <div className="analysis-empty-muted">无待确认假设</div>
                      )}
                      {keptEditAssumptions.map((item, i) => (
                        <div key={i} className="analysis-edit-assumption-row">
                          <Input
                            size="small"
                            value={editAssumptions[i] ?? item}
                            onChange={(e) => {
                              const next = [...editAssumptions];
                              next[i] = e.target.value;
                              setEditAssumptions(next);
                            }}
                            style={{ flex: 1 }}
                          />
                          <Button size="small" danger onClick={() => setEditAssumptions((prev) => prev.filter((_, j) => j !== i))}>
                            删除
                          </Button>
                        </div>
                      ))}
                      <Button size="small" type="dashed" onClick={() => setEditAssumptions((prev) => [...prev, ''])} block>
                        + 添加假设
                      </Button>
                      {keptEditQuestions.length > 0 && (
                        <div className="analysis-edit-q-preview">
                          <div className="analysis-sub-head">
                            待确认项（填写字段后将自动消除）
                            {resolvedQuestionCount > 0 && <Tag color="green" style={{ marginLeft: 6 }}>已消除 {resolvedQuestionCount} 项</Tag>}
                          </div>
                          {keptEditQuestions.map((item, idx) => (
                            <div key={item} className="analysis-edit-q-item">
                              <span className="q-badge">Q{idx + 1}</span> {item}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })() : (
                  <div className={`analysis-confirm-grid ${analysis.questions.length === 0 ? 'is-single' : ''}`}>
                    <div className="analysis-confirm-col">
                      <div className="confirm-col-head">
                        <span>假设条件（勾选表示接受）</span>
                        {analysis.assumptions.length > 0 && (
                          <button
                            type="button"
                            className="confirm-toggle-all"
                            onClick={() =>
                              setConfirmedAssumptions(allAssumptionsChecked ? [] : [...analysis.assumptions])
                            }
                          >
                            {allAssumptionsChecked ? '取消全选' : '全选'}
                          </button>
                        )}
                      </div>
                      {analysis.assumptions.length === 0 ? (
                        <div className="analysis-empty-muted">无额外假设条件</div>
                      ) : (
                        <div className="assumption-list">
                          {analysis.assumptions.map((item) => {
                            const checked = confirmedAssumptions.includes(item);
                            return (
                              <label key={item} className={`assumption-item ${checked ? 'is-checked' : ''}`}>
                                <Checkbox
                                  checked={checked}
                                  onChange={(e) => {
                                    setConfirmedAssumptions((prev) =>
                                      e.target.checked ? [...prev, item] : prev.filter((a) => a !== item),
                                    );
                                  }}
                                >
                                  <span>{item}</span>
                                </Checkbox>
                              </label>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    {analysis.questions.length > 0 && (
                      <div className="analysis-confirm-col">
                        <div className="confirm-col-head">
                          <span>待确认项（请填写实际情况）</span>
                        </div>
                        <div className="question-list">
                          {analysis.questions.map((item, idx) => (
                            <div key={item} className="question-item">
                              <div className="question-label">
                                <span className="q-badge">Q{idx + 1}</span>
                                <span>{item}</span>
                              </div>
                              <Input
                                placeholder="请填写实际情况（必填）…"
                                value={questionAnswers[item] ?? ''}
                                onChange={(e) => setQuestionAnswers((prev) => ({ ...prev, [item]: e.target.value }))}
                              />
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </section>
            </div>
          );
        })()}
      </Modal>

      <Modal
        title="选择要落地的候选方案"
        open={candidateOpen}
        onCancel={() => setCandidateOpen(false)}
        footer={null}
        width={920}
      >
        <Row gutter={[12, 12]}>
          {candidates.length === 0 && (
            <Col span={24}><Empty description="未生成候选方案，请检查需求分析结果后重试" /></Col>
          )}
          {candidates.map((candidate) => (
            <Col xs={24} md={8} key={candidate.id}>
              <Card
                size="small"
                title={candidate.title}
                extra={<Tag color="blue" title="基于需求字段完整度与规则打分（非模型校准置信度）">匹配度 {displayPercent(candidate.suitability ?? 0)}%</Tag>}
                style={{ height: '100%' }}
              >
                <p style={{ minHeight: 44, color: '#64748b' }}>{candidate.description}</p>
                <div style={{ marginBottom: 10 }}>
                  {(() => {
                    const metricLabels: Record<string, string> = {
                      throughput: '吞吐率',
                      wait_seconds: '平均等待(秒)',
                      energy: '能耗系数',
                      completion_rate: '完成率',
                      emptyRate: '空驶率',
                      congestion_count: '拥堵次数',
                      estimated_hourly_capacity: '预估小时产能(单)',
                    };
                    return Object.entries(candidate.expected_metrics ?? {}).map(([key, value]) => (
                      <Tag key={key}>{metricLabels[key] ?? key}: {typeof value === 'number' ? value.toFixed(1) : value}</Tag>
                    ));
                  })()}
                </div>
                <div style={{ fontSize: 12, color: '#475569', minHeight: 54 }}>
                  {(candidate.reasons ?? []).map((reason) => <div key={reason}>✓ {reason}</div>)}
                  {(candidate.cautions ?? []).map((caution) => <div key={caution}>△ {caution}</div>)}
                </div>
                <Button block type="primary" style={{ marginTop: 12 }} loading={activeOperation === `select-candidate:${candidate.id}`} onClick={() => void handleSelectCandidate(candidate)}>
                  采用此方案并进入编辑器
                </Button>
              </Card>
            </Col>
          ))}
        </Row>
      </Modal>

      {/* Industry example selection modal */}
      <Modal
        title="选择行业示例"
        open={showExampleModal}
        onCancel={() => setShowExampleModal(false)}
        footer={null}
        width={720}
      >
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 12, padding: '8px 0' }}>
          {INDUSTRY_EXAMPLES.map((example) => (
            <div
              key={example.key}
              onClick={() => handleSelectExample(example)}
              style={{
                padding: 16,
                borderRadius: 10,
                border: '1px solid #ece3d7',
                cursor: 'pointer',
                transition: 'all 0.2s',
                background: 'linear-gradient(145deg, #fffdf9, #f8f2ea)',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = '#b5835f';
                e.currentTarget.style.boxShadow = '0 8px 24px rgba(145, 96, 63, 0.14)';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = '#ece3d7';
                e.currentTarget.style.boxShadow = 'none';
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                <div
                  style={{
                    width: 32,
                    height: 32,
                    borderRadius: 8,
                    background:
                      example.cover === 'ecom' ? '#f5ede3' :
                      example.cover === 'coldchain' ? '#e6efee' :
                      example.cover === '3c' ? '#efe7e9' : '#e4f0ea',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 16,
                  }}
                >
                  {example.cover === 'ecom' ? '\u{1F4E6}' :
                   example.cover === 'coldchain' ? '\u{2744}\u{FE0F}' :
                   example.cover === '3c' ? '\u{1F4F1}' : '\u{1F48A}'}
                </div>
                <span style={{ fontSize: 15, fontWeight: 600, color: '#1f2937' }}>
                  {example.name}
                </span>
              </div>
              <div style={{ fontSize: 12, color: '#6b7280', marginBottom: 10, lineHeight: 1.6 }}>
                {example.description}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                <Tag color="blue" style={{ fontSize: 11 }}>AGV {example.counts.agvs.tote + example.counts.agvs.pallet}</Tag>
                <Tag color="green" style={{ fontSize: 11 }}>货架 {example.counts.shelves}</Tag>
                <Tag color="orange" style={{ fontSize: 11 }}>工位 {example.counts.stations.pick + example.counts.stations.pack + example.counts.stations.sort}</Tag>
                <Tag color="gold" style={{ fontSize: 11 }}>充电桩 {example.counts.chargers}</Tag>
                {example.counts.arms > 0 && <Tag color="purple" style={{ fontSize: 11 }}>机械臂 {example.counts.arms}</Tag>}
                {example.counts.conveyors > 0 && <Tag color="cyan" style={{ fontSize: 11 }}>传送带 {example.counts.conveyors}</Tag>}
              </div>
            </div>
          ))}
        </div>
        <div style={{ marginTop: 12, padding: 10, background: '#faf3ea', border: '1px solid #e7d8c5', borderRadius: 8, fontSize: 12, color: '#8d5e40' }}>
          选择行业示例后，系统会自动填入需求描述（含设备数量），点击「开始生成」即可创建带真实组件的场景。
        </div>
      </Modal>
    </div>
  );
}
