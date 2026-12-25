import { useEffect, useMemo, useState } from 'react';
import {
  App,
  Button,
  Empty,
  Form,
  Input,
  List,
  Modal,
  Select,
  Skeleton,
  Tabs,
  Tag,
  Tooltip,
} from 'antd';
import {
  CalendarOutlined,
  DownloadOutlined,
  EyeOutlined,
  FolderOpenOutlined,
  PlusOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import type { FeaturedCase, SceneTemplate } from '@ican/contracts';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  applyTemplate,
  createProject,
  getActiveScene,
  getTemplateById,
  useCreateResourceTemplate,
  useFeaturedCases,
  useHotResources,
  useLearningPath,
  useResourceCategories,
  useResourceTemplates,
  useTrackTemplateEvent,
} from '@/api/modules';
import { HeroIllustration, SectionCard } from '@/components';
import { useAppStore } from '@/stores/useAppStore';
import { useProjectStore } from '@/stores/useProjectStore';
import { request as apiRequest } from '@/api/client';
import { createSimulation } from '@/api/modules';
import './index.css';

type GoldenTemplateMeta = {
  template_id: 'symmetric_dual_end_v1' | 'pallet_highbay_v1' | 'compact_cold_3c_v1';
  name: string;
  industry: string;
  description: string;
  defaults: {
    rack_rows: number;
    rack_cols: number;
    inbound_arms: number;
    outbound_arms: number;
    agv_count: number;
    charger_count: number;
    agv_speed_factor: number;
    inbound_ratio: number;
  };
};

const FALLBACK_GOLDEN_TEMPLATES: GoldenTemplateMeta[] = [
  {
    template_id: 'symmetric_dual_end_v1',
    name: '双端对称标准黄金样板仓',
    industry: '通用 / 电商',
    description: '收发双端均配备独立机械臂与零间隙传送带，2×6 标准货架 + 料箱/托盘混编车队 + 纯正交路网。',
    defaults: { rack_rows: 2, rack_cols: 6, inbound_arms: 2, outbound_arms: 2, agv_count: 9, charger_count: 2, agv_speed_factor: 1.0, inbound_ratio: 0.4 },
  },
  {
    template_id: 'pallet_highbay_v1',
    name: '重型托盘高位仓样板',
    industry: '制造 / 建材 / 大件',
    description: '3×5 高密度托盘货架 + 重载托盘叉车 AMR 车队 + 双端码垛/拆垛大臂 + 扩容充电区。',
    defaults: { rack_rows: 3, rack_cols: 5, inbound_arms: 2, outbound_arms: 2, agv_count: 10, charger_count: 3, agv_speed_factor: 0.92, inbound_ratio: 0.45 },
  },
  {
    template_id: 'compact_cold_3c_v1',
    name: '紧凑快选冷链 / 3C 样板仓',
    industry: '冷链 / 3C / 医药',
    description: '紧凑闭环 2×5 货架 + 高速料箱 AMR + 双端协作机械臂，适合高频小件快进快出。',
    defaults: { rack_rows: 2, rack_cols: 5, inbound_arms: 2, outbound_arms: 2, agv_count: 8, charger_count: 2, agv_speed_factor: 1.18, inbound_ratio: 0.35 },
  },
];

type Difficulty = 'all' | 'easy' | 'medium' | 'hard';
type SortMode = 'recommended' | 'popular' | 'updated' | 'title';

function illustrationVariant(
  text: string,
): 'ecom' | 'coldchain' | '3c' | 'medical' | 'medical_report' | 'warehouse' | 'pallet_highbay_v1' | 'agv' | 'arm' {
  const normalized = text.toLowerCase();
  if (normalized.includes('冷') || normalized.includes('cold')) return 'coldchain';
  if ((normalized.includes('医') || normalized.includes('药')) && (normalized.includes('报告') || normalized.includes('report'))) {
    return 'medical_report';
  }
  if (normalized.includes('医') || normalized.includes('药')) return 'medical';
  if (normalized.includes('3c') || normalized.includes('电子')) return '3c';
  if (normalized.includes('托盘') || normalized.includes('高位')) return 'pallet_highbay_v1';
  if (normalized.includes('电商') || normalized.includes('零售')) return 'ecom';
  if (normalized.includes('agv') || normalized.includes('amr') || normalized.includes('设备')) return 'agv';
  if (normalized.includes('机械臂') || normalized.includes('策略')) return 'arm';
  return 'warehouse';
}

function formatCount(value: number | string | undefined) {
  if (value === undefined || value === null || value === '') return '0';
  return typeof value === 'number' ? new Intl.NumberFormat('zh-CN', { notation: 'compact' }).format(value) : value;
}

function categoryLabel(category: string) {
  return {
    scene: '场景模板',
    strategy: '策略模板',
    report: '报告模板',
    device: '设备配置',
    case: '行业案例',
    doc: '文档',
  }[category] ?? category;
}

export default function Resource() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const activeProjectId = useProjectStore((state) => state.activeProjectId);
  const setActiveProject = useProjectStore((state) => state.setActiveProject);
  const setProjectContext = useAppStore((state) => state.setProjectContext);
  const [activeCategory, setActiveCategory] = useState('all');
  const [searchValue, setSearchValue] = useState(searchParams.get('q') ?? '');
  const [industry, setIndustry] = useState('all');
  const [difficulty, setDifficulty] = useState<Difficulty>('all');
  const [updated, setUpdated] = useState('all');
  const [sort, setSort] = useState<SortMode>('recommended');
  const [previewTpl, setPreviewTpl] = useState<SceneTemplate | null>(null);
  const [goldenTemplates, setGoldenTemplates] = useState<GoldenTemplateMeta[]>(FALLBACK_GOLDEN_TEMPLATES);
  const [previewGolden, setPreviewGolden] = useState<GoldenTemplateMeta | null>(null);
  const [applyingGoldenId, setApplyingGoldenId] = useState<string | null>(null);
  const [createModalOpen, setCreateModalOpen] = useState(false);

  useEffect(() => {
    let active = true;
    apiRequest<{ templates?: GoldenTemplateMeta[] }>({
      method: 'GET',
      url: '/api/v1/scenarios/templates/golden',
    })
      .then((res) => {
        if (active && Array.isArray(res?.templates) && res.templates.length > 0) {
          setGoldenTemplates(res.templates);
        }
      })
      .catch(() => {
        // fallback list already rendered
      });
    return () => {
      active = false;
    };
  }, []);

  const applyGoldenTemplate = async (tpl: GoldenTemplateMeta) => {
    setApplyingGoldenId(tpl.template_id);
    try {
      let projectId = activeProjectId;
      if (!projectId) {
        const project = await createProject({
          name: tpl.name,
          requirement: `从资源中心应用黄金样板：${tpl.name}`,
        });
        projectId = project.id;
        setActiveProject(project);
      }
      const scenario = await apiRequest<{ id: string; name: string }>({
        method: 'POST',
        url: `/api/v1/projects/${encodeURIComponent(projectId)}/scenarios/from-template?template_id=${encodeURIComponent(tpl.template_id)}`,
      });
      const run = await createSimulation({
        project_id: projectId,
        scenario_id: scenario.id,
        order_count: 30,
        random_seed: Date.now() % 2_147_483_647,
      });
      setProjectContext({ projectId, scenarioId: scenario.id, simulationId: run.id });
      setPreviewGolden(null);
      message.success(`已创建「${scenario.name}」并启动双端对称仿真`);
      navigate(
        `/simulation?projectId=${encodeURIComponent(projectId)}&scenarioId=${encodeURIComponent(scenario.id)}&simulationId=${encodeURIComponent(run.id)}`,
      );
    } catch (error) {
      message.error(error instanceof Error ? error.message : '应用黄金样板失败');
    } finally {
      setApplyingGoldenId(null);
    }
  };
  const [applyingTemplateId, setApplyingTemplateId] = useState<string | null>(null);
  const [form] = Form.useForm();

  const categoriesQuery = useResourceCategories();
  const templatesQuery = useResourceTemplates();
  const casesQuery = useFeaturedCases();
  const hotQuery = useHotResources();
  const pathQuery = useLearningPath();
  const createTemplate = useCreateResourceTemplate();
  const trackEvent = useTrackTemplateEvent();

  const categories = categoriesQuery.data ?? [];
  const templates = templatesQuery.data ?? [];
  const cases = casesQuery.data ?? [];
  const hot = hotQuery.data ?? [];
  const learning = pathQuery.data ?? [];

  const industries = useMemo(() =>
    Array.from(new Set(templates.map((template) => template.industry).filter(Boolean))).sort(),
  [templates]);

  const filteredTemplates = useMemo(() => {
    const keyword = searchValue.trim().toLowerCase();
    const now = Date.now();
    return templates
      .filter((template) => {
        if (activeCategory !== 'all' && template.category !== activeCategory) return false;
        if (industry !== 'all' && template.industry !== industry) return false;
        if (difficulty !== 'all' && template.difficulty !== difficulty) return false;
        if (keyword && !`${template.title} ${template.description} ${template.industry}`.toLowerCase().includes(keyword)) return false;
        if (updated !== 'all') {
          const timestamp = Date.parse(template.updatedAt);
          const days = updated === '30d' ? 30 : updated === '180d' ? 180 : 365;
          if (!Number.isFinite(timestamp) || now - timestamp > days * 86400000) return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (sort === 'popular') return (b.downloads + b.views) - (a.downloads + a.views);
        if (sort === 'updated') return Date.parse(b.updatedAt) - Date.parse(a.updatedAt);
        if (sort === 'title') return a.title.localeCompare(b.title, 'zh-CN');
        return (b.downloads * 2 + b.views) - (a.downloads * 2 + a.views);
      });
  }, [activeCategory, difficulty, industry, searchValue, sort, templates, updated]);

  const filteredCases = useMemo(() => {
    const keyword = searchValue.trim().toLowerCase();
    if (!keyword) return cases;
    return cases.filter((item) => `${item.title} ${item.description}`.toLowerCase().includes(keyword));
  }, [cases, searchValue]);

  const preview = (template: SceneTemplate) => {
    setPreviewTpl(template);
    trackEvent.mutate({ templateId: template.id, eventType: 'preview', projectId: activeProjectId });
  };

  const livePreviewTpl = useMemo(() => {
    if (!previewTpl) return null;
    return templates.find((t) => t.id === previewTpl.id) ?? previewTpl;
  }, [previewTpl, templates]);

  const applyToProject = async (template: SceneTemplate) => {
    setApplyingTemplateId(template.id);
    try {
      const detail = await getTemplateById(template.id);
      if (!detail?.data.components.length) {
        throw new Error('该资源不包含可落地的场景组件，请下载查看或选择场景模板');
      }
      let projectId = activeProjectId;
      if (!projectId) {
        const project = await createProject({
          name: template.title,
          requirement: `从资源中心应用模板：${template.title}`,
        });
        projectId = project.id;
        setActiveProject(project);
      }
      const scene = await applyTemplate(template.id, {
        project_id: projectId,
        name: `${template.title}场景`,
      });
      await trackEvent.mutateAsync({ templateId: template.id, eventType: 'apply', projectId });
      setProjectContext({ projectId, scenarioId: scene.id });
      message.success(`已在当前项目创建“${scene.name}”`);
      navigate(`/editor?projectId=${encodeURIComponent(projectId)}&scenarioId=${encodeURIComponent(scene.id)}`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : '模板应用失败');
    } finally {
      setApplyingTemplateId(null);
    }
  };

  const downloadTemplate = async (template: SceneTemplate) => {
    try {
      const detail = await getTemplateById(template.id);
      if (!detail) throw new Error('模板详情不存在');
      const blob = new Blob([JSON.stringify(detail, null, 2)], { type: 'application/json;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `${template.title}.json`;
      anchor.click();
      URL.revokeObjectURL(url);
      await trackEvent.mutateAsync({ templateId: template.id, eventType: 'download', projectId: activeProjectId });
      message.success('模板文件已导出');
    } catch (error) {
      message.error(error instanceof Error ? error.message : '模板下载失败');
    }
  };

  const createFromActiveScene = async () => {
    if (!activeProjectId) {
      message.warning('请先选择项目，再将项目的活动场景保存为模板');
      return;
    }
    try {
      const values = await form.validateFields();
      const scene = await getActiveScene(activeProjectId);
      if (!scene) {
        message.warning('当前项目没有活动场景，请先在编辑器中保存场景');
        return;
      }
      await createTemplate.mutateAsync({
        title: values.title,
        description: values.description ?? '',
        category: values.category,
        cover: values.cover,
        industry: values.industry,
        difficulty: values.difficulty,
        scenario: scene.data,
      });
      setCreateModalOpen(false);
      form.resetFields();
      message.success('已将当前活动场景保存为资源模板');
    } catch (error) {
      if (error instanceof Error) message.error(error.message);
    }
  };

  return (
    <div className="resource-page">
      <div className="page-header">
        <div className="page-header-left">
          <span className="page-eyebrow">KNOWLEDGE & TEMPLATE HUB</span>
          <h1 className="page-header-title">资源中心</h1>
          <p className="page-header-description">按行业、设备和业务目标选择真正可落地的场景模板与案例</p>
          <div className="resource-summary">
            <Tag color="blue">{templates.length} 个模板</Tag>
            <Tag color="green">{cases.length} 个精选案例</Tag>
            <Tag color="orange">{learning.length} 个学习步骤</Tag>
          </div>
        </div>
        <div className="page-header-actions">
          <Input
            aria-label="搜索资源"
            placeholder="搜索模板、案例或行业…"
            prefix={<SearchOutlined />}
            className="resource-search"
            allowClear
            value={searchValue}
            onChange={(event) => setSearchValue(event.target.value)}
          />
          <Tooltip title={activeProjectId ? '将当前项目的活动场景保存为模板' : '请先选择项目'}>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateModalOpen(true)} disabled={!activeProjectId}>
              从当前场景创建模板
            </Button>
          </Tooltip>
        </div>
      </div>

      <div className="resource-grid">
        <main className="resource-main">
          <SectionCard
            title="黄金样板库（双端对称 · 纯正交路网）"
            extra={<Tag color="gold">{goldenTemplates.length} 套可执行蓝图</Tag>}
          >
            <div className="tpl-grid">
              {goldenTemplates.map((tpl) => (
                <article key={tpl.template_id} className="tpl-card">
                  <HeroIllustration variant={tpl.template_id} height={148} />
                  <div className="tpl-card-body">
                    <div className="tpl-card-tags">
                      <Tag color="gold">黄金样板</Tag>
                      <Tag>{tpl.industry}</Tag>
                    </div>
                    <h3 className="tpl-card-title">{tpl.name}</h3>
                    <p className="tpl-card-desc">{tpl.description}</p>
                    <div className="tpl-card-meta">
                      <span>货架 {tpl.defaults.rack_rows}×{tpl.defaults.rack_cols}</span>
                      <span>机械臂 {tpl.defaults.inbound_arms}+{tpl.defaults.outbound_arms}</span>
                      <span>AGV {tpl.defaults.agv_count} 台</span>
                      <span>{tpl.defaults.agv_speed_factor}x</span>
                    </div>
                    <div className="tpl-card-actions">
                      <Button size="small" icon={<EyeOutlined />} onClick={() => setPreviewGolden(tpl)}>
                        查看示意图
                      </Button>
                      <Button
                        size="small"
                        type="primary"
                        loading={applyingGoldenId === tpl.template_id}
                        onClick={() => void applyGoldenTemplate(tpl)}
                      >
                        启动仿真
                      </Button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </SectionCard>

          <Modal
            open={Boolean(previewGolden)}
            title={previewGolden ? `${previewGolden.name} — 蓝图示意图` : ''}
            onCancel={() => setPreviewGolden(null)}
            footer={previewGolden ? [
              <Button key="close" onClick={() => setPreviewGolden(null)}>关闭</Button>,
              <Button
                key="apply"
                type="primary"
                loading={applyingGoldenId === previewGolden.template_id}
                onClick={() => void applyGoldenTemplate(previewGolden)}
              >
                应用并启动仿真
              </Button>,
            ] : null}
            width={720}
          >
            {previewGolden && (
              <div className="resource-preview">
                <div style={{ borderRadius: 12, overflow: 'hidden', border: '1px solid var(--card-border)' }}>
                  <HeroIllustration variant={previewGolden.template_id} height={320} />
                </div>
                <p style={{ marginTop: 12 }}>{previewGolden.description}</p>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
                  <Tag>货架矩阵：{previewGolden.defaults.rack_rows} 行 × {previewGolden.defaults.rack_cols} 列</Tag>
                  <Tag>入库机械臂：{previewGolden.defaults.inbound_arms} 台（LOAD_AGV）</Tag>
                  <Tag>出库机械臂：{previewGolden.defaults.outbound_arms} 台（UNLOAD_AGV）</Tag>
                  <Tag>AGV 车队：{previewGolden.defaults.agv_count} 台</Tag>
                  <Tag>速度倍率：{previewGolden.defaults.agv_speed_factor}x</Tag>
                  <Tag>充电桩：{previewGolden.defaults.charger_count} 台</Tag>
                  <Tag>入库比例：{Math.round(previewGolden.defaults.inbound_ratio * 100)}%</Tag>
                </div>
              </div>
            )}
          </Modal>

          <SectionCard className="resource-tabs-card">
            <Tabs activeKey={activeCategory} onChange={setActiveCategory}
              items={categories.map((category) => ({
                key: category.key,
                label: `${category.label} (${category.key === 'all' ? templates.length : templates.filter((item) => item.category === category.key).length})`,
              }))} />
            <div className="resource-filters">
              <Select value={industry} onChange={setIndustry} aria-label="行业筛选"
                options={[{ value: 'all', label: '全部行业' }, ...industries.map((value) => ({ value, label: value }))]} />
              <Select value={difficulty} onChange={setDifficulty} aria-label="难度筛选" options={[
                { value: 'all', label: '全部难度' }, { value: 'easy', label: '入门' },
                { value: 'medium', label: '进阶' }, { value: 'hard', label: '复杂' },
              ]} />
              <Select value={updated} onChange={setUpdated} aria-label="更新时间筛选" options={[
                { value: 'all', label: '全部时间' }, { value: '30d', label: '最近 30 天' },
                { value: '180d', label: '最近半年' }, { value: '365d', label: '最近一年' },
              ]} />
              <Select value={sort} onChange={setSort} aria-label="资源排序" options={[
                { value: 'recommended', label: '综合推荐' }, { value: 'popular', label: '热度优先' },
                { value: 'updated', label: '最近更新' }, { value: 'title', label: '名称排序' },
              ]} />
            </div>

            {templatesQuery.isLoading ? <Skeleton active paragraph={{ rows: 8 }} /> : filteredTemplates.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有符合当前筛选条件的模板" />
            ) : (
              <div className="tpl-grid">
                {filteredTemplates.map((template) => (
                  <article key={template.id} className="tpl-card">
                    <div className="tpl-card-cover">
                      <HeroIllustration
                        variant={illustrationVariant(`${template.title} ${template.industry} ${template.category}`)}
                        height={0}
                      />
                    </div>
                    <div className="tpl-card-body">
                      <div className="tpl-card-tags">
                        <Tag className={`tpl-tag tpl-tag--${template.category}`}>{categoryLabel(template.category)}</Tag>
                        <Tag className="tpl-tag tpl-tag--neutral">{template.industry}</Tag>
                      </div>
                      <h3 className="tpl-card-title">{template.title}</h3>
                      <p className="tpl-card-desc">{template.description}</p>
                      <div className="tpl-card-footer">
                        <div className="tpl-card-meta">
                          <span><CalendarOutlined /> {template.updatedAt}</span>
                          <span><DownloadOutlined /> {formatCount(template.downloads)}</span>
                          <span><EyeOutlined /> {formatCount(template.views)}</span>
                        </div>
                        <div className="tpl-card-actions">
                          <Button size="small" icon={<EyeOutlined />} onClick={() => preview(template)}>预览</Button>
                          <Button size="small" type="primary" loading={applyingTemplateId === template.id}
                            onClick={() => void applyToProject(template)}>应用到项目</Button>
                          <Button size="small" type="text" icon={<DownloadOutlined />}
                            onClick={() => void downloadTemplate(template)} aria-label={`下载${template.title}`} />
                        </div>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </SectionCard>

          <SectionCard title="精选行业案例" extra={<Tag>{filteredCases.length} 个案例</Tag>}>
            {casesQuery.isLoading ? <Skeleton active /> : filteredCases.length ? (
              <div className="case-grid">
                {filteredCases.map((item: FeaturedCase) => (
                  <article key={item.title} className="case-card">
                    <div className="tpl-card-cover">
                      <HeroIllustration variant={illustrationVariant(`${item.title} ${item.cover}`)} height={0} />
                    </div>
                    <div className="case-body">
                      <h3 className="case-title">{item.title}</h3>
                      <p className="case-desc">{item.description}</p>
                      <div className="case-stats">
                        {item.efficiency && <div className="case-stat"><span>效率提升</span><b>{item.efficiency}</b></div>}
                        {item.manpower && <div className="case-stat"><span>人力减少</span><b>{item.manpower}</b></div>}
                        {item.roi && <div className="case-stat"><span>ROI 周期</span><b>{item.roi}</b></div>}
                        {item.energy && <div className="case-stat"><span>能耗变化</span><b>{item.energy}</b></div>}
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配的案例" />}
          </SectionCard>
        </main>

        <aside className="resource-side">
          <SectionCard title="推荐学习路径">
            <List dataSource={learning} loading={pathQuery.isLoading} renderItem={(step, index) => (
              <List.Item className="resource-learning-item" onClick={() => navigate(`/resource?q=${encodeURIComponent(step.title)}`)}>
                <span className="resource-rank">{step.index ?? index + 1}</span>
                <List.Item.Meta title={step.title} description={step.description} />
              </List.Item>
            )} />
          </SectionCard>
          <SectionCard title="热门资源">
            <List dataSource={hot} loading={hotQuery.isLoading} locale={{ emptyText: '暂无热度数据' }} renderItem={(item, index) => {
              const matched = templates.find((t) => (item.id && t.id === item.id) || t.title === item.name);
              return (
                <List.Item
                  className={matched ? 'resource-learning-item' : undefined}
                  onClick={() => matched && preview(matched)}
                >
                  <span className={`resource-rank ${index < 3 ? 'is-hot' : ''}`}>{item.rank || index + 1}</span>
                  <List.Item.Meta title={item.name}
                    description={<span><DownloadOutlined /> {item.downloads} · <EyeOutlined /> {item.views}</span>} />
                </List.Item>
              );
            }} />
          </SectionCard>
        </aside>
      </div>

      <Modal title="模板预览" open={livePreviewTpl !== null} onCancel={() => setPreviewTpl(null)}
        footer={[
          <Button key="close" onClick={() => setPreviewTpl(null)}>关闭</Button>,
          <Button key="apply" type="primary" icon={<FolderOpenOutlined />} loading={Boolean(livePreviewTpl && applyingTemplateId === livePreviewTpl.id)}
            onClick={() => livePreviewTpl && void applyToProject(livePreviewTpl)}>应用到项目</Button>,
        ]}>
        {livePreviewTpl && (
          <div className="resource-preview">
            <div className="tpl-card-cover tpl-card-cover--preview">
              <HeroIllustration variant={illustrationVariant(`${livePreviewTpl.title} ${livePreviewTpl.industry} ${livePreviewTpl.category}`)} height={0} />
            </div>
            <div className="tpl-card-tags"><Tag className={`tpl-tag tpl-tag--${livePreviewTpl.category}`}>{categoryLabel(livePreviewTpl.category)}</Tag><Tag className="tpl-tag tpl-tag--neutral">{livePreviewTpl.industry}</Tag></div>
            <h3>{livePreviewTpl.title}</h3>
            <p>{livePreviewTpl.description}</p>
            <div className="tpl-card-meta"><span><CalendarOutlined /> {livePreviewTpl.updatedAt}</span><span><DownloadOutlined /> {formatCount(livePreviewTpl.downloads)}</span><span><EyeOutlined /> {formatCount(livePreviewTpl.views)}</span></div>
          </div>
        )}
      </Modal>

      <Modal title="从当前活动场景创建模板" open={createModalOpen} onCancel={() => setCreateModalOpen(false)}
        onOk={() => void createFromActiveScene()} confirmLoading={createTemplate.isPending} okText="保存模板">
        <Form form={form} layout="vertical" initialValues={{ category: 'scene', difficulty: 'medium', cover: 'warehouse', industry: '通用仓储' }}>
          <Form.Item name="title" label="模板名称" rules={[{ required: true, message: '请输入模板名称' }]}><Input maxLength={120} /></Form.Item>
          <Form.Item name="category" label="模板类型"><Select options={[
            { value: 'scene', label: '场景模板' }, { value: 'strategy', label: '策略模板' },
            { value: 'device', label: '设备配置' },
          ]} /></Form.Item>
          <Form.Item name="industry" label="适用行业" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="difficulty" label="实施复杂度"><Select options={[
            { value: 'easy', label: '入门' }, { value: 'medium', label: '进阶' }, { value: 'hard', label: '复杂' },
          ]} /></Form.Item>
          <Form.Item name="cover" label="封面类型"><Select options={[
            { value: 'warehouse', label: '通用仓储' }, { value: 'ecom', label: '电商履约' },
            { value: 'coldchain', label: '冷链仓储' }, { value: 'medical', label: '医药仓储' },
          ]} /></Form.Item>
          <Form.Item name="description" label="模板说明"><Input.TextArea rows={3} maxLength={500} showCount /></Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
