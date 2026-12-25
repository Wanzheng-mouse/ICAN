import { useEffect, useMemo, useState } from 'react';
import { App, Button, Card, Collapse, Empty, Input, Skeleton, Tabs } from 'antd';
import {
  ApiOutlined,
  ArrowRightOutlined,
  AuditOutlined,
  BookOutlined,
  BulbOutlined,
  CheckCircleFilled,
  CommentOutlined,
  CopyOutlined,
  CustomerServiceOutlined,
  ExperimentOutlined,
  FileTextOutlined,
  GithubOutlined,
  PlayCircleOutlined,
  QuestionCircleOutlined,
  ReadOutlined,
  RocketOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
  ToolOutlined,
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { SectionCard } from '@/components';
import { useLearningPath } from '@/api/modules';
import { useAppStore } from '@/stores/useAppStore';
import { useProjectStore } from '@/stores/useProjectStore';
import { apiUrl } from '@/utils/apiUrl';
import './index.css';

type HelpCategoryKey = 'quick' | 'manual' | 'template' | 'strategy' | 'api' | 'faq';
type GuideTabKey = 'workflow' | 'troubleshoot' | 'api' | 'glossary';

const helpCategories: Array<{
  key: HelpCategoryKey;
  icon: React.ReactNode;
  title: string;
  description: string;
  targetTab?: GuideTabKey;
}> = [
  { key: 'quick', icon: <PlayCircleOutlined />, title: '快速开始', description: '从一言造场到首轮数字孪生仿真的 5 步闭环', targetTab: 'workflow' },
  { key: 'manual', icon: <BookOutlined />, title: '使用手册', description: '项目、场景编辑器、仿真控制与报告导出说明', targetTab: 'workflow' },
  { key: 'template', icon: <ThunderboltOutlined />, title: '场景模板', description: '黄金样板仓、冷链双温区、3C 与医药合规模板', targetTab: 'glossary' },
  { key: 'strategy', icon: <BulbOutlined />, title: '优化策略', description: '智能编排调度、Pareto 方案进化与拥堵抑制', targetTab: 'glossary' },
  { key: 'api', icon: <FileTextOutlined />, title: 'API 文档', description: '核心 REST 接口约定、WebSocket 实时流与鉴权', targetTab: 'api' },
  { key: 'faq', icon: <CommentOutlined />, title: '故障排查与 FAQ', description: '高频操作疑问与运行异常快速定位方案', targetTab: 'troubleshoot' },
];

const categoryLabel: Record<HelpCategoryKey, string> = {
  quick: '快速开始',
  manual: '使用手册',
  template: '场景模板',
  strategy: '优化策略',
  api: 'API 文档',
  faq: '常见问题',
};

const hotKeywords = ['黄金样板仓', 'AGV 避碰', '智能编排', '方案进化', 'WebSocket', '密码重置'];

const quickStartSteps = [
  {
    index: '01',
    title: '首页「一言造场」创建项目',
    time: '约 2 分钟',
    desc: '输入行业、日均订单量、面积、AGV 数量与优化目标，系统解析需求并推荐候选仓型方案。',
    cta: '前往首页',
    path: '/',
  },
  {
    index: '02',
    title: '选择模板或微调场景布局',
    time: '约 3 分钟',
    desc: '从资源中心一键套用 7 套行业样板仓，或在场景编辑器内检查货架、输送带、月台与充电区位置。',
    cta: '浏览资源中心',
    path: '/resource',
  },
  {
    index: '03',
    title: '启动 3D 数字孪生仿真',
    time: '实时运行',
    desc: '查看 AGV、机械臂、入库/出库缓存与输送线联动，支持等轴测/顶视图切换与异常注入测试。',
    cta: '进入仿真空间',
    path: '/simulation',
  },
  {
    index: '04',
    title: '智能编排与方案进化调优',
    time: '按需迭代',
    desc: '在智能编排页调节调度参数、改派异常任务、强制低电充电，或运行 Pareto 进化实验生成最优策略版本。',
    cta: '打开智能编排',
    path: '/orchestration',
  },
  {
    index: '05',
    title: '导出运行报告与审计留痕',
    time: '一键输出',
    desc: '在运行报告页查看吞吐量、设备利用率与日志回放，所有编排和异常操作均可在审计日志追溯。',
    cta: '查看运行报告',
    path: '/report',
  },
];

const faqs: Array<{ category: HelpCategoryKey; q: string; a: string }> = [
  // 快速开始
  {
    category: 'quick',
    q: '如何从零创建第一个无人仓仿真方案？',
    a: '在首页「一言造场」输入订单规模、仓库面积、设备数量、作业流程与优化目标。完成智能分析后选择候选方案，系统会自动创建项目与场景，并可一键进入编辑器或直接启动仿真。',
  },
  {
    category: 'quick',
    q: '如何快速切换不同的黄金样板仓库？',
    a: '在仿真空间顶栏点击「黄金样板」，即可在「双端对称标准黄金样板仓」「重型托盘高位仓样板」「紧凑快选冷链 / 3C 样板仓」间切换，并按需调整 AGV 数量、速度倍率与入库比例。',
  },
  {
    category: 'quick',
    q: '忘记登录密码怎么办？',
    a: '在登录页点击「忘记密码」，进入本地免邮件重置流程后，输入注册邮箱并设置新密码即可立即重置（系统同时自动吊销旧会话令牌；生产环境会自动禁用免邮件通道并走邮件令牌校验）。',
  },
  // 使用手册
  {
    category: 'manual',
    q: '为什么编辑器与仿真空间显示的内容不同？',
    a: '仿真运行是基于创建时刻的场景快照启动的。在编辑器修改布局或参数后，请先点击保存，再前往仿真空间重新创建或启动新一轮运行以加载最新场景。',
  },
  {
    category: 'manual',
    q: '支持哪些异常注入场景？',
    a: '运行中支持道路封闭、低电量、订单激增和站点故障等异常注入。每次注入会实时写入仿真事件流、触发安全监控与异常恢复分支，并留下审计日志记录。',
  },
  {
    category: 'manual',
    q: '如何导出运行报告与查看历史日志？',
    a: '前往「运行报告」页面，确认顶部的项目、场景与仿真运行版本后即可查看 KPI 对比、设备利用率、日志回放并导出报告；完整操作审计可前往「审计日志」页查询。',
  },
  // 场景模板
  {
    category: 'template',
    q: '资源中心包含哪些行业样例模板？',
    a: '目前已内置 7 套独立图示模板：AGV 拥堵优化策略、3C 高峰订单模板、电商中型仓模板、医药合规报告模板、医药合规仓模板、冷链双温区模板和托盘高位库模板，覆盖电商、3C、医药、冷链与制造行业。',
  },
  {
    category: 'template',
    q: '怎样将模板应用到当前项目？',
    a: '在「资源中心」预览任意模板后点击「应用到项目」。若当前未选项目系统会提示创建或选择目标项目，随后生成新场景并自动打开编辑器供你继续定制。',
  },
  {
    category: 'template',
    q: '收货月台、发货月台和机械臂是如何联动的？',
    a: '黄金样板仓采用双端对称布局：左侧收货月台衔接输送线与入库缓存（琥珀色周转箱），右侧发货月台衔接出库缓存（鼠尾草绿纸箱），双端机械臂分别负责入库码垛与出库装卸。',
  },
  // 优化策略
  {
    category: 'strategy',
    q: '智能编排页的策略参数修改后是否立即生效？',
    a: '会。在「智能编排」修改任务分配策略、优先级规则、拥堵惩罚系数、重试次数、充电阈值或异常超时后，点击「保存并注入调度器」会同步写入当前仿真运行配置与调度器内存并记录审计日志。',
  },
  {
    category: 'strategy',
    q: '方案进化是如何形成可激活策略版本的？',
    a: '基于基线仿真运行，在「方案进化」页设定优化目标与约束并启动多目标搜索（如 NSGA-II）。收敛后从 Pareto 前沿挑选候选方案点击应用，生成新的策略版本；随后可在「智能编排」页一键激活该版本。',
  },
  {
    category: 'strategy',
    q: '如何在不中断仿真的情况下处理低电或异常任务？',
    a: '在「智能编排」页顶部点击「重排异常任务」可将阻塞任务重新放入待派发队列；在底部「任务队列」点击「改派」可指定其他 AGV 或调整优先级；在「设备调度」页签可对单台 AGV 一键强制充电。',
  },
  // API 文档
  {
    category: 'api',
    q: '实时仿真数据是如何从后端同步到 3D 场景的？',
    a: '控制指令（启动/暂停/重置/异常注入/改派）通过 REST API 提交；后端权威调度器负责推进仿真时钟，并通过 WebSocket `/api/v1/simulations/{id}/stream` 广播实时位姿、任务、货物、输送线与缓存状态。',
  },
  {
    category: 'api',
    q: '接口鉴权采用什么方式？',
    a: '除健康检查、登录、注册与重置密码接口外，所有业务接口均需在请求头携带 `Authorization: Bearer <token>`。勾选「记住登录」后令牌持久化在 `localStorage`，否则仅保留在 `sessionStorage`。',
  },
  {
    category: 'api',
    q: '如何在本地查看完整的 OpenAPI / Swagger 文档？',
    a: '启动后端服务后，直接访问 `http://127.0.0.1:8000/docs` 即可在线调试全部 REST 接口，或在 `/api/v1/health` 确认服务连通性。',
  },
  // 常见问题
  {
    category: 'faq',
    q: '打开智能编排页显示未绑定仿真或队列为空怎么办？',
    a: '页面会自动优先绑定当前项目的活跃仿真运行。如果项目尚未创建过仿真，请先前往「仿真空间」启动一轮运行；若有多个历史运行，可在智能编排顶栏下拉框中手动切换。',
  },
  {
    category: 'faq',
    q: '仿真中 AGV 偶尔停在原地等待是什么原因？',
    a: '系统启用了跨车道物理防碰撞与路权预约机制：当两台 AGV 进入安全距离且继续接近时，后车会短暂礼让避碰，避免穿模或冲突。若长期阻塞，可在智能编排中点击「重排异常任务」。',
  },
  {
    category: 'faq',
    q: '如何把页面上的故障现象快速反馈给开发团队？',
    a: '滚动到本页底部「技术支持与诊断信息」区域，点击「复制诊断信息」按钮，系统会自动复制当前项目 ID、仿真运行 ID、接口状态与页面路径，附在邮件或 Issue 中即可快速定位。',
  },
];

const troubleshootingItems = [
  {
    symptom: '进入仿真空间后提示“启动前检查不通过”或设备未加载',
    cause: '活动场景缺少导航障碍物/工作站配置，或后端运行实例尚未初始化。',
    fix: '确认已选择有效项目，在顶栏点击「黄金样板」重新生成标准场景后启动仿真。',
    actionLabel: '前往仿真空间',
    actionPath: '/simulation',
  },
  {
    symptom: '智能编排页面显示“未绑定仿真”或任务/智能体列表为空',
    cause: '直接从顶栏跳转时未选中项目运行实例，或当前项目尚无历史仿真。',
    fix: '在智能编排顶栏下拉框选择已有运行实例；若为空则先启动一次仿真。',
    actionLabel: '打开智能编排',
    actionPath: '/orchestration',
  },
  {
    symptom: '资源中心搜索不到想要的行业模板',
    cause: '筛选栏同时限制了行业、难度或更新时间条件。',
    fix: '清空筛选条件并切换至「全部」页签，再使用关键词检索。',
    actionLabel: '打开资源中心',
    actionPath: '/resource',
  },
  {
    symptom: '前端页面提示“服务不可用”或请求 5xx/超时',
    cause: '后端 FastAPI 服务未启动，或 Vite 代理端口与后端 `8000` 不一致。',
    fix: '检查本页底部「API 服务状态」，确认 `http://127.0.0.1:8000/api/v1/health` 返回 200。',
    actionLabel: '查看系统审计',
    actionPath: '/audit-logs',
  },
];

const apiReference = [
  { method: 'GET', path: '/api/v1/health', desc: '检查后端服务与数据库连通状态' },
  { method: 'POST', path: '/api/v1/auth/login', desc: '账号密码登录并签发 Bearer Token' },
  { method: 'POST', path: '/api/v1/auth/direct-reset-password', desc: '本地免邮件方式按注册邮箱重置密码（生产环境禁用）' },
  { method: 'GET', path: '/api/v1/projects', desc: '获取当前用户有权限访问的项目列表' },
  { method: 'GET', path: '/api/v1/resource/templates', desc: '获取全部已发布的行业场景/策略/报告模板' },
  { method: 'POST', path: '/api/v1/simulations', desc: '基于指定场景创建新的仿真运行实例' },
  { method: 'POST', path: '/api/v1/simulations/{id}/control', desc: '提交仿真控制动作（start / pause / resume / reset）' },
  { method: 'WS', path: '/api/v1/simulations/{id}/stream', desc: '订阅实时数字孪生 tick（设备、货物、输送线、缓存与指标）' },
  { method: 'PUT', path: '/api/v1/orchestration/strategy', desc: '保存并实时注入智能编排调度策略参数' },
  { method: 'POST', path: '/api/v1/orchestration/execute', desc: '执行编排指令（dispatch / replan / apply_strategy / charge）' },
];

const glossaryItems = [
  {
    icon: <SafetyCertificateOutlined />,
    term: '黄金样板仓',
    desc: '内置收货月台、发货月台、双端机械臂、输送线、货架与充电区的标准闭环仓型，保证结构合法性与业务连贯性。',
  },
  {
    icon: <ThunderboltOutlined />,
    term: 'A* 与路权预约',
    desc: '导航图将货架、工作站、机械臂和输送线视为硬障碍，结合跨车道物理防碰撞，减少AGV穿模与死锁。',
  },
  {
    icon: <ExperimentOutlined />,
    term: 'Pareto 方案进化',
    desc: '在吞吐、等待、拥堵与能耗等多目标间运行遗传搜索，生成非支配最优解集并支持一键应用为新策略版本。',
  },
  {
    icon: <ToolOutlined />,
    term: '多智能体协同',
    desc: '规划决策、路径规划、作业协同、能源管理、安全监控、评估优化、报告生成 7 类智能体分工联动。',
  },
  {
    icon: <PlayCircleOutlined />,
    term: '异常注入',
    desc: '主动模拟低电量、拥堵、故障与订单激增，用于验证调度策略韧性与异常恢复分支的触发效果。',
  },
  {
    icon: <ApiOutlined />,
    term: '数字孪生实时流',
    desc: '后端调度器作为唯一事实来源持续推进，前端只读订阅 WebSocket 快照渲染 3D 运动与库存变化。',
  },
];

export default function Help() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const { data: learningPath, isLoading } = useLearningPath();
  const activeProjectId = useProjectStore((state) => state.activeProjectId);
  const currentSimulationId = useAppStore((state) => state.currentSimulationId);

  const [query, setQuery] = useState('');
  const [activeCategory, setActiveCategory] = useState<HelpCategoryKey | 'all'>('all');
  const [guideTab, setGuideTab] = useState<GuideTabKey>('workflow');
  const [apiStatus, setApiStatus] = useState<'checking' | 'online' | 'offline'>('checking');

  useEffect(() => {
    let active = true;
    fetch(apiUrl('/health'))
      .then((res) => {
        if (active) setApiStatus(res.ok ? 'online' : 'offline');
      })
      .catch(() => {
        if (active) setApiStatus('offline');
      });
    return () => {
      active = false;
    };
  }, []);

  const normalizedQuery = query.trim().toLowerCase();

  const visibleCategories = useMemo(
    () =>
      helpCategories.filter(
        (category) => !normalizedQuery || `${category.title} ${category.description}`.toLowerCase().includes(normalizedQuery),
      ),
    [normalizedQuery],
  );

  const visibleFaqs = useMemo(
    () =>
      faqs.filter((faq) => {
        const categoryMatches = activeCategory === 'all' || faq.category === activeCategory;
        const queryMatches = !normalizedQuery || `${faq.q} ${faq.a} ${categoryLabel[faq.category]}`.toLowerCase().includes(normalizedQuery);
        return categoryMatches && queryMatches;
      }),
    [activeCategory, normalizedQuery],
  );

  const visibleTroubleshooting = useMemo(
    () =>
      troubleshootingItems.filter(
        (item) => !normalizedQuery || `${item.symptom} ${item.cause} ${item.fix}`.toLowerCase().includes(normalizedQuery),
      ),
    [normalizedQuery],
  );

  const visibleApiList = useMemo(
    () =>
      apiReference.filter(
        (item) => !normalizedQuery || `${item.method} ${item.path} ${item.desc}`.toLowerCase().includes(normalizedQuery),
      ),
    [normalizedQuery],
  );

  const normalizedLearningPath = (learningPath ?? []).map((step, index) => ({
    ...step,
    index: step.index ?? index + 1,
    duration: step.duration ?? '15 分钟',
    resourceCount: step.resourceCount ?? 1,
  }));

  const chooseCategory = (cat: (typeof helpCategories)[number]) => {
    setActiveCategory(cat.key);
    if (cat.targetTab) setGuideTab(cat.targetTab);
    document.getElementById('help-faq')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const copyText = async (text: string, tip: string) => {
    try {
      await navigator.clipboard.writeText(text);
      message.success(tip);
    } catch {
      message.warning('当前浏览器不支持自动复制，请手动选择复制');
    }
  };

  const copyDiagnostics = () => {
    const info = [
      `平台：一言造厂 · 无人仓生成与进化平台`,
      `当前页面：/help`,
      `API 状态：${apiStatus === 'online' ? '正常 (200)' : apiStatus === 'offline' ? '不可达' : '检测中'}`,
      `活动项目 ID：${activeProjectId ?? '未选择'}`,
      `活动仿真 ID：${currentSimulationId ?? '未绑定'}`,
      `记录时间：${new Date().toLocaleString()}`,
    ].join('\n');
    void copyText(info, '诊断信息已复制到剪贴板');
  };

  return (
    <div className="help-page">
      {/* Hero 顶部搜索与平台概览 */}
      <div className="help-hero">
        <div className="help-hero-grid">
          <div className="help-hero-text">
            <span className="help-eyebrow">PRODUCT KNOWLEDGE · 使用与排障指南</span>
            <h1 className="help-title">帮助中心</h1>
            <p className="help-subtitle">从一言造场快速上手，到智能编排、方案进化、API 协议与故障排查</p>
            <Input.Search
              aria-label="搜索帮助内容"
              placeholder="搜索功能、流程、接口或故障现象…"
              size="large"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onSearch={setQuery}
              allowClear
              className="help-search"
              enterButton="搜索"
            />
            <div className="help-hot-keywords">
              <span className="hot-label">热门检索：</span>
              {hotKeywords.map((kw) => (
                <button
                  key={kw}
                  type="button"
                  className={`hot-chip ${query === kw ? 'is-active' : ''}`}
                  onClick={() => setQuery(query === kw ? '' : kw)}
                >
                  {kw}
                </button>
              ))}
            </div>
          </div>

          <div className="help-hero-panel">
            <div className="hero-panel-head">
              <span>知识库概览</span>
              <span className={`hero-status-dot is-${apiStatus}`}>
                {apiStatus === 'online' ? 'API 已连接' : apiStatus === 'offline' ? 'API 离线' : '检测中…'}
              </span>
            </div>
            <div className="hero-panel-stats">
              <div>
                <b className="num-font">6</b>
                <span>文档分类</span>
              </div>
              <div>
                <b className="num-font">{faqs.length}</b>
                <span>常见问题</span>
              </div>
              <div>
                <b className="num-font">{apiReference.length}</b>
                <span>核心接口</span>
              </div>
            </div>
            <div className="hero-panel-links">
              <button type="button" onClick={() => navigate('/')}>一言造场 <ArrowRightOutlined /></button>
              <button type="button" onClick={() => navigate('/simulation')}>仿真空间 <ArrowRightOutlined /></button>
              <button type="button" onClick={() => navigate('/orchestration')}>智能编排 <ArrowRightOutlined /></button>
            </div>
          </div>
        </div>
      </div>

      {/* 文档分类 */}
      <SectionCard
        title={<span className="help-card-title"><ReadOutlined className="help-card-icon" /> 文档分类</span>}
        extra={normalizedQuery ? <span className="help-match-hint">关键词「{query}」匹配 {visibleFaqs.length} 条问答</span> : null}
      >
        {visibleCategories.length ? (
          <div className="help-grid">
            {visibleCategories.map((category) => {
              const count = faqs.filter((faq) => faq.category === category.key).length;
              return (
                <Card
                  key={category.key}
                  className={`help-cat-card ${activeCategory === category.key ? 'is-active' : ''}`}
                  hoverable
                  role="button"
                  tabIndex={0}
                  onClick={() => chooseCategory(category)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') chooseCategory(category);
                  }}
                >
                  <div className="help-cat-top">
                    <div className="help-cat-icon">{category.icon}</div>
                    <span className="help-pill">{count} 条主题</span>
                  </div>
                  <div className="help-cat-title">{category.title}</div>
                  <div className="help-cat-desc">{category.description}</div>
                  <div className="help-cat-foot">
                    查看相关内容 <ArrowRightOutlined />
                  </div>
                </Card>
              );
            })}
          </div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配的帮助分类" />
        )}
      </SectionCard>

      {/* 交互式操作指引工作台 */}
      <SectionCard
        title={<span className="help-card-title"><RocketOutlined className="help-card-icon" /> 实战指南与速查手册</span>}
      >
        <Tabs
          activeKey={guideTab}
          onChange={(k) => setGuideTab(k as GuideTabKey)}
          className="help-guide-tabs"
          items={[
            {
              key: 'workflow',
              label: '5 步快速上手',
              children: (
                <div className="help-workflow-grid">
                  {quickStartSteps.map((step) => (
                    <div key={step.index} className="help-workflow-card">
                      <div className="wf-head">
                        <span className="wf-index num-font">{step.index}</span>
                        <span className="help-pill">{step.time}</span>
                      </div>
                      <div className="wf-title">{step.title}</div>
                      <div className="wf-desc">{step.desc}</div>
                      <button type="button" className="wf-action" onClick={() => navigate(step.path)}>
                        {step.cta} <ArrowRightOutlined />
                      </button>
                    </div>
                  ))}
                </div>
              ),
            },
            {
              key: 'troubleshoot',
              label: `故障排查 (${visibleTroubleshooting.length})`,
              children: visibleTroubleshooting.length ? (
                <div className="help-trouble-list">
                  {visibleTroubleshooting.map((item) => (
                    <div key={item.symptom} className="help-trouble-row">
                      <div className="trouble-main">
                        <div className="trouble-symptom">{item.symptom}</div>
                        <div className="trouble-meta">
                          <span><b>常见原因：</b>{item.cause}</span>
                          <span><b>解决方式：</b>{item.fix}</span>
                        </div>
                      </div>
                      <Button size="small" onClick={() => navigate(item.actionPath)}>
                        {item.actionLabel}
                      </Button>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配的排查条目" />
              ),
            },
            {
              key: 'api',
              label: `API 速查 (${visibleApiList.length})`,
              children: (
                <div className="help-api-wrap">
                  <div className="help-api-note">
                    <span>本地开发 Swagger 文档：<code>http://127.0.0.1:8000/docs</code></span>
                    <Button
                      size="small"
                      icon={<CopyOutlined />}
                      onClick={() => void copyText('http://127.0.0.1:8000/docs', 'Swagger 地址已复制')}
                    >
                      复制地址
                    </Button>
                  </div>
                  {visibleApiList.length ? (
                    <div className="help-api-list">
                      {visibleApiList.map((item) => (
                        <div key={`${item.method}-${item.path}`} className="help-api-row">
                          <span className={`api-method method-${item.method.toLowerCase()}`}>{item.method}</span>
                          <code className="api-path">{item.path}</code>
                          <span className="api-desc">{item.desc}</span>
                          <Button
                            type="text"
                            size="small"
                            icon={<CopyOutlined />}
                            aria-label={`复制 ${item.path}`}
                            onClick={() => void copyText(item.path, `已复制 ${item.path}`)}
                          />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配的接口" />
                  )}
                </div>
              ),
            },
            {
              key: 'glossary',
              label: '核心概念词典',
              children: (
                <div className="help-glossary-grid">
                  {glossaryItems.map((g) => (
                    <div key={g.term} className="help-glossary-card">
                      <div className="glossary-icon">{g.icon}</div>
                      <div className="glossary-term">{g.term}</div>
                      <div className="glossary-desc">{g.desc}</div>
                    </div>
                  ))}
                </div>
              ),
            },
          ]}
        />
      </SectionCard>

      {/* 推荐学习路径 */}
      <SectionCard title={<span className="help-card-title"><PlayCircleOutlined className="help-card-icon" /> 推荐学习路径</span>}>
        <div className="help-learning" aria-busy={isLoading}>
          {isLoading ? (
            <Skeleton active paragraph={{ rows: 4 }} />
          ) : normalizedLearningPath.length > 0 ? (
            normalizedLearningPath.map((step) => (
              <div key={step.index} className="help-learning-step">
                <div className="help-learning-index num-font">{step.index}</div>
                <div className="help-learning-body">
                  <div className="help-learning-title">{step.title}</div>
                  <div className="help-learning-desc">{step.description}</div>
                  <div className="help-learning-meta">
                    <span className="help-pill help-pill--warm">{step.duration}</span>
                    <span className="help-pill">{step.resourceCount} 个配套资源</span>
                  </div>
                </div>
                <button
                  type="button"
                  className="help-learning-action"
                  onClick={() => navigate(`/resource?q=${encodeURIComponent(step.title)}`)}
                >
                  开始学习 <ArrowRightOutlined />
                </button>
              </div>
            ))
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="学习路径正在整理中" />
          )}
        </div>
      </SectionCard>

      {/* 常见问题 */}
      <section id="help-faq" aria-labelledby="help-faq-title">
        <SectionCard
          title={<span id="help-faq-title" className="help-card-title"><QuestionCircleOutlined className="help-card-icon" /> 常见问题</span>}
          extra={
            <div className="help-faq-filters">
              {(['all', 'quick', 'manual', 'template', 'strategy', 'api', 'faq'] as const).map((key) => (
                <button
                  key={key}
                  type="button"
                  className={`faq-filter-btn ${activeCategory === key ? 'is-active' : ''}`}
                  onClick={() => setActiveCategory(key)}
                >
                  {key === 'all' ? `全部 (${faqs.length})` : categoryLabel[key]}
                </button>
              ))}
            </div>
          }
        >
          {visibleFaqs.length ? (
            <Collapse
              ghost
              className="help-faq-collapse"
              items={visibleFaqs.map((faq) => ({
                key: faq.q,
                label: (
                  <div className="faq-q-row">
                    <span className="help-pill faq-cat-pill">{categoryLabel[faq.category]}</span>
                    <span className="faq-q-text">{faq.q}</span>
                  </div>
                ),
                children: <p className="faq-a">{faq.a}</p>,
              }))}
            />
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配的问题，请尝试其他关键词" />
          )}
        </SectionCard>
      </section>

      {/* 技术支持与诊断信息 */}
      <SectionCard
        title={<span className="help-card-title"><CustomerServiceOutlined className="help-card-icon" /> 技术支持与诊断信息</span>}
        extra={
          <Button size="small" icon={<CopyOutlined />} onClick={copyDiagnostics}>
            复制诊断信息
          </Button>
        }
      >
        <div className="help-diag-bar">
          <div className="diag-item">
            <span className="diag-label">API 服务</span>
            <span className={`diag-val is-${apiStatus}`}>
              <CheckCircleFilled /> {apiStatus === 'online' ? '正常在线' : apiStatus === 'offline' ? '暂不可达' : '检测中'}
            </span>
          </div>
          <div className="diag-item">
            <span className="diag-label">当前项目 ID</span>
            <code className="diag-code">{activeProjectId ?? '未选择'}</code>
          </div>
          <div className="diag-item">
            <span className="diag-label">当前仿真 ID</span>
            <code className="diag-code">{currentSimulationId ?? '未绑定'}</code>
          </div>
        </div>

        <div className="help-contact">
          <a className="help-contact-item" href="mailto:support@ican-platform.com">
            <CustomerServiceOutlined />
            <div>
              <div className="help-contact-title">邮件技术支持</div>
              <div className="help-contact-desc">发送邮件并粘贴诊断信息，快速定位运行问题</div>
            </div>
          </a>
          <a className="help-contact-item" href="https://github.com/Wanzheng-mouse/ICAN" target="_blank" rel="noreferrer">
            <GithubOutlined />
            <div>
              <div className="help-contact-title">GitHub Issues</div>
              <div className="help-contact-desc">查看已知问题、版本记录或提交功能建议</div>
            </div>
          </a>
          <button type="button" className="help-contact-item help-contact-btn" onClick={() => navigate('/audit-logs')}>
            <AuditOutlined />
            <div>
              <div className="help-contact-title">审计日志排查</div>
              <div className="help-contact-desc">核查登录、编排执行、异常注入与参数变更记录</div>
            </div>
          </button>
        </div>
      </SectionCard>
    </div>
  );
}
