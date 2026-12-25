# ICAN 无人仓仿真决策平台 — 开发方案

> **文档定位**：本项目(ICAN / DuMate「一言造厂」)唯一总纲，指导后续所有开发步骤。
> 所有阶段验收以本文档为准；字段/路径/依赖变更须同提交同步更新本文档。
>
> **版本**：1.0  
> **日期**：2026-09-08  
> **状态**：已冻结

---

## 目录

1. [产品定位](#1-产品定位)
2. [业务主链](#2-业务主链)
3. [核心模块与优先级](#3-核心模块与优先级)
4. [技术选型](#4-技术选型)
5. [全局常量与约定](#5-全局常量与约定)
6. [六阶段开发计划](#6-六阶段开发计划)
7. [MVP 完成标准](#7-mvp-完成标准)
8. [协作规则](#8-协作规则)
9. [总原则与首个技术里程碑](#9-总原则与首个技术里程碑)
10. [风险与排除项](#10-风险与排除项)
11. [验收标准映射](#11-验收标准映射)
12. [页面路由与原型对照](#12-页面路由与原型对照)

---

## 1. 产品定位

**一句话价值**：一句话/需求文件 → 无人仓场景 → AGV 仿真 → 异常推演 → 方案进化。

ICAN 是一个**无人仓生成与进化平台**，而非静态数据大屏。用户通过自然语言描述或上传需求文件，平台自动生成仓库场景，在 2D 编辑器中可视化布局，通过 SimPy 离散事件仿真引擎推演多 AGV 运行，诊断异常与瓶颈，基于 NSGA-II 多目标优化进化方案，最终导出可交付的 PDF 运行报告。

**核心差异化**：
- **闭环而非拼接**：从需求输入到报告导出是一条可运行、可复现、可交付的闭环。
- **确定性仿真**：固定 random_seed 可复验，同一场景同一参数产生相同结果序列。
- **进化而非静态**：仿真结果可诊断、可优化、可对比、可应用为新场景，形成"仿真→诊断→进化→再仿真"的正循环。

---

## 2. 业务主链

```
注册/登录 → 项目与成员 → 模板/场景 → 校验与版本保存 → 创建仿真
→ 实时状态流/历史快照 → 异常注入 → 方案进化 → 应用为新场景
→ 对比仿真 → 运行报告/PDF → 通知与审计
```

**链路说明**：

| 序号 | 环节 | 关键动作 | 数据流向 |
| --- | --- | --- | --- |
| 1 | 注册/登录 | 演示账号 admin/ican2026 一键登录 | 前端 → 后端 auth → token |
| 2 | 项目与成员 | 创建项目、邀请成员、设置角色 | 前端 → 后端 projects → projectId |
| 3 | 模板/场景 | 选模板建项目、自然语言/文件输入需求 | 前端 → 后端 scenarios → scenarioId |
| 4 | 校验与版本保存 | 场景校验、乐观锁保存、版本历史 | 前端 → 后端 validate/auto-layout |
| 5 | 创建仿真 | 校验通过后创建仿真运行 | 前端 → 后端 simulations → simulationId |
| 6 | 实时状态流 | WebSocket 每秒 tick 推送 AGV 状态 | 后端 WS → 前端 3D/2D 渲染 |
| 7 | 异常注入 | 道路封闭/低电量/订单激增/工位故障 | 前端 → 后端 anomaly → 事件记录 |
| 8 | 方案进化 | 诊断指标 → NSGA-II 优化 → 前后对比 | 后端 diagnosis/evolution → 前端 |
| 9 | 应用为新场景 | 进化参数写入新场景，跳回编辑器 | 后端 → 前端 editor |
| 10 | 对比仿真 | 基线 vs 优化方案指标对比 | 后端 reports → 前端 Report |
| 11 | 运行报告/PDF | 后端生成向量 PDF、浏览器下载 | 后端 → 前端 download |
| 12 | 通知与审计 | 仿真完成/进化完成/新场景通知推送 | 后端 WS → 前端通知中心 |

---

## 3. 核心模块与优先级

| 模块 | 能力 | 优先级 | 说明 |
| --- | --- | --- | --- |
| 首页/任务创建 | 需求输入、文件上传、模板选择、创建项目 | **P0** | 平台入口，一句话造厂向导 |
| 场景编辑器 | 2D 仓库布局、组件放置/属性编辑、保存/版本 | **P0** | 核心工作区，React-Konva 画布 |
| 仿真空间 | AGV 移动、控制、日志、异常注入、实时指标 | **P0** | SimPy 引擎 + WebSocket 实时流 + 3D 数字孪生 |
| 方案进化 | 问题诊断、优化动作、前后对比 | **P0** | NSGA-II 多目标优化，形成进化闭环 |
| 任务编排/智能体 | 工作流、任务队列、策略、智能体状态 | **P1** | @xyflow/react 流程编排 |
| 运行报告/数据洞察 | 历史指标、趋势、异常统计、PDF | **P1** | ECharts 可视化 + 后端 PDF 生成 |
| 资源中心 | 场景/策略模板浏览套用 | **P2** | 可静态实现，模板库 |

---

## 4. 技术选型

> **铁律**：以下为唯一技术选型，禁止引入清单外的框架。

| 层 | 技术 | 版本/说明 |
| --- | --- | --- |
| Monorepo | npm workspaces | 根包名 `ican-platform`，含 `apps/*`、`packages/*` |
| 前端框架 | Vite 5 + React 18 + TypeScript 5.6 | 明确放弃 Next.js SSR（MVP 演示无需 SSR，可离线单机演示） |
| UI 组件库 | Ant Design 5 | 含 antd-style、@ant-design/icons |
| 前端画布 | React-Konva/Konva | 2D 场景编辑器 |
| 3D 渲染 | Three.js 0.160 + gsap | 仿真空间 3D 数字孪生 |
| 图表/流程 | ECharts 5 + echarts-for-react、@xyflow/react | 数据图表与流程编排 |
| 状态/请求 | Zustand 5（含 persist）、TanStack Query 5、Axios | 全局状态与数据请求 |
| 实时通信 | 原生 WebSocket | 心跳 ping/pong（15秒）、自动重连（3秒起步指数退避） |
| 前端测试 | Vitest + jsdom、Playwright | 单元测试 + 浏览器 E2E |
| 前端工程 | ESLint + Prettier | TS strict 配置 |
| 后端框架 | FastAPI + Pydantic v2 + uvicorn | 端口 8000 |
| 数据库 | SQLAlchemy 2.0 + SQLite | `ican.db`，Alembic 迁移 |
| 仿真引擎 | SimPy | 离散事件仿真，每 tick = 1 秒 |
| 后端测试 | pytest + httpx | API 冒烟与业务测试 |
| 后端工程 | ruff | Python lint |
| 部署 | Docker Compose、nginx、GitHub Actions CI | 一键启动 + CI 流水线 |
| 安全 | pre-commit、.gitleaks.toml | 防密钥泄露 |

---

## 5. 全局常量与约定

### 5.1 API 约定

- API 前缀：`/api/v1`（模板接口例外：`/api/templates`）
- 统一错误信封：`{ detail, code, request_id, errors? }`
  - 401 = 未认证（自动登出）
  - 403 = 无权限
  - 404 = 资源不存在
  - 409 = 版本冲突（乐观锁）
  - 422 = 校验失败
- OpenAPI 文档：`/docs`

### 5.2 WebSocket 约定

| 端点 | 用途 |
| --- | --- |
| `/api/v1/simulations/{simulation_id}/stream` | 仿真实时流（tick/event/completed） |
| `/api/v1/notifications/stream` | 通知推送流 |

- 鉴权：URL 参数 `?token=`
- 心跳：ping/pong 15 秒
- 重连：3 秒起步指数退避，断线冻结动画保留最近快照

### 5.3 场景协议

- `schema_version: "1.0"`
- 坐标系：仓库边界可设宽高（如 100×60 米），按缩放换算坐标并限界
- 组件类型：货架、机械臂、工位、AGV、出入口、充电桩、路径点
- 扩展属性：货架容量、AGV 初始电量等

### 5.4 端口

| 服务 | 端口 |
| --- | --- |
| 后端 FastAPI | 8000 |
| 前端 Vite dev | 5173 |
| Docker 平台 | 8080（nginx） |

### 5.5 环境变量

| 变量 | 说明 |
| --- | --- |
| `VITE_BACKEND_URL` | 前端连接的后端地址 |
| `VITE_WS_URL` | WebSocket 地址 |
| `VITE_USE_MOCK` | 全局 Mock 开关（按模块切换） |
| `VITE_USE_SIMULATION_MOCK` | 仿真 Mock 开关 |
| `ICAN_DATABASE_URL` | 数据库连接串 |
| `ICAN_CORS_ORIGINS` | CORS 白名单 |
| `ICAN_EXPOSE_RESET_TOKEN` | 重置 token 回显开关（生产关闭） |
| `ICAN_SEED_*` | 种子数据配置（演示账号等） |

### 5.6 演示账号

- `admin / ican2026`（生产环境必须改用环境变量）

---

## 6. 六阶段开发计划

> 每阶段一周，按 1→6 顺序执行。每阶段必须满足验收条件后才进入下一阶段。

### 第 1 周：前端入口闭环 + 后端 API 边界冻结

**目标**：建立前端地基（路由/鉴权/布局/状态/请求层）、认证与账户模块、首页生成向导、全局搜索与通知中心、场景编辑器 2D Mock 版；后端冻结项目/模板/场景真实 API 边界。

**前端任务**：
1. 全量路由（懒加载 + `RequireAuth` 登录守卫）
2. 主布局 `MainLayout` + 仿真控制台布局 `ConsoleLayout`
3. Zustand 全局上下文（token、用户、项目—场景—仿真—进化上下文，持久化到 localStorage）
4. Axios 请求层 + React Query 配置 + WebSocket 客户端
5. 认证与账户模块（登录/注册/找回密码/账户中心/6类权限体系）
6. 首页 7 步需求向导 + 模板卡 + 创建项目→场景流程
7. 全局搜索 + 通知中心
8. 场景编辑器 2D Mock 版（画布/组件放置/属性面板/撤销重做/校验入口/只读模式）

**后端任务**：
1. FastAPI 应用骨架（`/health`、CORS、统一异常信封）
2. 数据层（SQLAlchemy engine、SessionLocal、UUID 主键）
3. 第一批模型（User、AuthToken、Project、ProjectMembership、Scenario、ScenarioVersion、Template）
4. Alembic 基线迁移 + 启动自动升级
5. 种子数据（演示用户、模板、示例项目与场景）
6. 路由：auth、templates、projects、scenarios
7. 鉴权（token 校验）+ 项目级权限检查
8. 场景乐观锁（`expected_version`，409 冲突）

**验收条件**：
- 未登录访问 `/projects` 重定向到 `/login`，登录后回跳
- 刷新后全局上下文不丢失
- `tsc --noEmit`、`npm run lint`、`npm run build` 通过
- 前端测试覆盖：RequireAuth 跳转、store 持久化、apiUrl 前缀
- 后端 `python -m pytest tests -q` 全绿
- 启动自动建表 + 种子；重复启动幂等
- 场景保存乐观锁 409 可复现
- 首页向导 → 建项目 → 建场景 → 上下文写入 → 跳转编辑器成功

---

### 第 2 周：项目→场景真实联动闭环

**目标**：把第 1 周 Mock 版前端切换到真实后端，完成前端 DTO 与后端 Pydantic 逐字段对齐收尾。

**前端任务**：
1. 契约对齐：逐字段核对 `backend.ts` 与后端 Pydantic 响应模型
2. 首页创建项目 → `POST /api/v1/projects`；创建场景 → `POST /api/v1/scenarios`
3. 模板卡消费真实 `/api/templates`（失败回退 Mock）
4. 编辑器加载场景走 `GET`，保存走 `PUT`（带 `expected_version`）
5. 认证切换真实接口
6. 失败处理：ID 缺失/不存在/无权限/网络失败各有空态或错误态
7. 前端收尾测试（角色权限矩阵 + 关键闭环）

**后端任务**：
1. 确保第一批 API 接口稳定可用
2. 场景校验接口 `POST /scenarios/{id}/validate`
3. 自动布局接口 `POST /scenarios/{id}/auto-layout`
4. 版本历史接口 `GET /scenarios/{id}/versions`

**验收条件**：
- 全链路手工路径：登录 → 建项目 → 建场景 → 跳编辑器 → 刷新后仍加载同一场景
- 失败路径：场景不存在、无权限、后端宕机分别呈现对应错误态
- 前端 vitest 全绿；后端 pytest 全绿；`tsc`/`lint` 0 错误
- 产出 `docs/stage-1-summary.md`

---

### 第 3 周：场景编辑真实读写

**目标**：场景编辑器从 Mock 升级为真实后端联动：真实保存（乐观锁 409 冲突）、版本历史、真实校验与自动布局接口，补全编辑器全部交互能力。

**前端任务**：
1. 编辑器能力补全：搜索添加组件、分类添加、自定义组件
2. 六方向对齐、限界、按缩放换算坐标
3. 快捷键：Ctrl/Cmd+S 保存、Z 撤销、Y 重做、Delete 删除、Esc
4. 真实校验调用 + 问题组件高亮
5. 真实自动布局（本地确认后才持久化）
6. 乐观锁保存（409 冲突 → 查看版本历史/放弃本地加载最新）
7. 版本管理抽屉（载入历史版本生成新版本）
8. 只读模式 + 未保存提示

**后端任务**：
1. 补强校验规则（通道/边界/重复放置）
2. 自动布局算法（曼哈顿网格布局）
3. 版本历史查询优化

**验收条件**：
- 7 步联调验收：创建 → 编辑 → 校验定位 → 保存版本递增 → 刷新一致 → 双窗口 409 冲突 → 版本历史 → 只读禁用
- 前端测试全绿；`tsc`、ESLint 0 错 0 警
- 后端 pytest 全绿

---

### 第 4 周：仿真运行闭环

**目标**：实现确定性 SimPy 仿真引擎（默认 10 AGV / 20 订单），覆盖任务分配、曼哈顿路径、道路封闭绕行、路径预约拥堵、低电量充电、订单完成与异常注入；WebSocket 实时流 + 仿真控制台 + 3D 数字孪生。

**前端任务**：
1. WebSocket 实时层：`useSimulationStream` hook（心跳/重连/事件去重）
2. 断线策略：冻结 3D 动画 + 保留最近快照 + 重连恢复
3. 仿真入口：编辑器"进入仿真" → `POST /api/v1/simulations` → 跳转（三 ID URL）
4. 仿真控制台 8 个子页面（总览/仿真空间/任务/设备/订单/智能体/告警/数据看板）
5. 控制条：开始/暂停/恢复/停止 + 异常注入面板
6. 指标面板：完成率/时长/拥堵/能耗实时刷新
7. 3D 数字孪生 `SimView3D`（Three.js + gsap）

**后端任务**：
1. SimPy 仿真引擎 `WarehouseSimulationEngine`
2. 运行时持久化（SimulationRun、SimulationSnapshot、SimulationEventRecord、SimulationTaskRecord）
3. 状态机：created → running → paused/stopped → completed
4. REST 接口：创建/控制/异常注入/事件查询/智能体状态
5. WebSocket `/api/v1/simulations/{id}/stream`（初始快照 + 每秒 tick + event + completed）
6. 指标计算：完成率、平均时长、拥堵次数、能耗、AGV 利用率

**验收条件**：
- 10 AGV/20 订单可完成；充电事件与完成事件产生
- 异常注入前置条件（仅 running 态）
- 同一 seed 两次运行产生相同结果序列
- 8 步人工验收：URL 含真实 simulationId → running 与 WS 更新 → 子页 URL 参数不丢 → 暂停/续跑 → 注入 4 类异常 → 停后端触发重连 → 断线续跑状态不丢 → 停止重置
- 前端测试达标；后端 pytest 全绿

---

### 第 5 周：进化/报告真实化

**目标**：把进化/报告从演示页改为真实后端闭环：仿真页创建进化任务 → 诊断 + NSGA-II 优化 → 前后对比指标 → 应用为新场景 → 真实 PDF 报告导出，并接入权限与审计。

**前端任务**：
1. 进化页 `/evolution`：用真实 simulationId 创建进化任务
2. 读取后端诊断、基线/优化指标前后对比
3. 版本趋势（真实版本列表 + 真实指标计算）
4. "应用为新场景"（接口幂等，不重复创建进化场景）
5. 报告页：KPI/趋势/回放 → 下载真实 PDF
6. 权限：只读角色可看不可触发进化/导出

**后端任务**：
1. 诊断引擎 `DiagnosisRuleEngine`（12 类诊断规则）
2. 进化优化 `evolution_optim.py`（NSGA-II + 随机搜索）
3. 进化生命周期 `evolution_manager.py`（实验创建/Candidate 执行/Pareto 前沿/推荐/应用-验证-回滚）
4. 报告路由 `routers/reports.py`（PDF/KPIs/trend/device-usages/anomalies 等）
5. 权限与审计（进化/报告接口做项目成员权限校验，PDF 导出写审计日志）

**验收条件**：
- 7 步验收：登录 → 建项目/建场景 → 保存并创建仿真 → 启动等待实时指标 → 进化引擎 → 下载 PDF → 应用为新场景 → 只读成员复核
- PDF 文件真实生成且含仿真指标与图表
- "应用为新场景"幂等
- 后端测试含进化系统用例

---

### 第 6 周：集成稳定性、降级、交付

**目标**：面向可交付的稳定性与安全：凭据环境变量化、推送式通知 WebSocket、审计日志、断线恢复、Docker 一键启动、CI 全流程。

**前端任务**：
1. 剩余模块真实化（搜索、通知、个人资料、密码、偏好全部真实 API）
2. 资源中心、编排接真实或明确保留 Mock 的清单
3. 前端状态全覆盖：缺上下文、401/403/404、加载失败、断线、空数据
4. Playwright E2E（Golden Path 端到端）

**后端任务**：
1. 安全加固：移除硬编码凭据，演示账号走 `ICAN_SEED_*` 环境变量
2. 推送式通知：`NotificationBroadcaster` + `/api/v1/notifications/stream` WebSocket
3. 审计日志：仿真控制、异常注入、进化创建、PDF 导出、成员变更均写审计
4. 通知持久化表 `Notification`
5. 运行持久化收尾：暂停/停止/完成状态持久化，重启后断线重连不从 0 秒重来
6. Docker Compose + nginx + GitHub Actions CI
7. 健康检查与治理：SystemHealthChecker（14 项）、数据治理 cleanup

**验收条件**：
- 无硬编码凭据残留（gitleaks + 全仓扫描）
- 通知：仿真完成/进化完成/新场景三类通知在真实运行中出现并持久化
- 审计：管理员可检索，非管理员 403
- `docker compose up --build` 或 `start.ps1` 一键可用
- CI 全绿（前端四件套 + 后端 pytest + 镜像构建）
- 8 步完整业务验收全通过

---

## 7. MVP 完成标准

MVP 必须满足以下全部条件：

| 序号 | 标准 | 验证方式 |
| --- | --- | --- |
| 1 | 模板建项目 | 首页选模板 → 创建项目成功 |
| 2 | 自然语言 + 文件上传创建场景 | 首页向导输入一句话需求/上传文件 → 生成场景 |
| 3 | 场景可存可载 | 编辑器保存 → 刷新 → 加载同一场景 |
| 4 | 多 AGV 仿真含任务分配/路径/电量 | 10 AGV / 20 订单仿真运行完成 |
| 5 | 至少一种冲突处理 | 路径预约防同目标冲突 + 道路封闭绕行 |
| 6 | 至少两类异常 | road_closed + low_battery（共 4 类：road_closed/low_battery/order_surge/station_down） |
| 7 | ≥ 两轮方案对比 | 进化实验：基线 vs 优化方案指标对比 |
| 8 | PDF 导出 | 后端生成向量 PDF，浏览器下载 |
| 9 | Docker 或一键脚本稳定启动 | `docker compose up --build` 或 `start.ps1` |
| 10 | 断网可演示 | 一台演示机，断网状态下可完成全业务主链 |

---

## 8. 协作规则

### 8.1 分工

| 角色 | 负责范围 |
| --- | --- |
| 负责人 A（前端） | `apps/web` 全部前端开发 |
| 负责人 B（后端） | `services/api` 后端开发 + 仿真引擎 |
| 双方共管 | `packages/contracts` 共享类型契约（需评审） |

### 8.2 Git 规范

- **分支**：功能分支从 main 切出，命名 `feat/xxx`、`fix/xxx`、`chore/xxx`、`refactor/xxx`
- **提交前缀**：`feat:` / `fix:` / `docs:` / `test:` / `refactor:` / `chore:` / `security:`
- **一个提交只做一件事**：不混合多个功能或修复
- **改后端字段/路径/依赖时**：须在同一提交同步更新 README、API 契约与测试

### 8.3 开发铁律（每一步都必须遵守）

1. 每一阶段必须交付「页面可访问、数据可追溯、失败可恢复、测试可验证」的闭环；禁止只加页面/DTO/Mock 而不接路由、业务 ID、真实调用。
2. Mock → 真实 API 切换必须**按模块**进行，不能一次关全局。
3. 改后端字段/路径/依赖/启动配置时，须在同一提交同步更新 README、API 契约与测试。
4. 前端 `apps/web` 与后端 `services/api` 业务实现互不越界；共享类型契约统一放 `packages/contracts`。
5. 提交信息使用规范前缀，一个提交只做一件事。

---

## 9. 总原则与首个技术里程碑

### 9.1 总原则

每一阶段必须满足四项闭环要求：

- **页面可访问**：路由可达、布局正确、交互可用
- **数据可追溯**：每个业务动作有 ID 关联，数据来源清晰（真实 API / Mock）
- **失败可恢复**：乐观锁冲突有处理、断线有重连、错误有空态
- **测试可验证**：有可执行的自动化测试或手工验收路径

### 9.2 首个技术里程碑

固定场景 → 后端建 10 AGV / 20 订单 → 路径规划 → 每秒推状态 → 前端画布显示移动 → 完成率/时长/拥堵展示

**里程碑拆解**：

1. 后端创建固定场景（确定性 seed）
2. SimPy 引擎初始化 10 AGV、20 订单
3. 曼哈顿路径规划 + 路径预约防冲突
4. 每秒 tick 推送 AGV 坐标/状态/指标
5. WebSocket 推送到前端
6. 前端 3D/2D 画布渲染 AGV 移动
7. 指标面板展示完成率/运行时长/拥堵次数

**通过条件**：同一 seed 两次运行产生相同结果序列；10 AGV/20 订单可 100% 完成。

---

## 10. 风险与排除项

### 10.1 风险识别

| 风险 | 影响 | 缓解措施 |
| --- | --- | --- |
| 仿真引擎性能不足 | 大规模场景 tick 延迟 | MVP 限制 10 AGV/20 订单；优化路径算法 |
| WebSocket 断线丢数据 | 前端状态不一致 | 心跳 + 指数退避重连 + 断线冻结 + 服务端恢复 |
| 乐观锁冲突频繁 | 用户体验差 | 双窗口并发场景较少；冲突时提供版本历史选项 |
| 契约不一致 | 前后端联调困难 | 步骤 3 冻结契约；字段变更同提交更新 |
| SQLite 并发限制 | 多用户写入冲突 | MVP 单实例适用；标注为已知边界 |
| AI 语义分析不稳定 | 需求理解偏差 | AI 只辅助分析与建议，结构化校验/编译必须确定性（规则引擎） |

### 10.2 排除项（明确不做）

| 排除项 | 理由 |
| --- | --- |
| 刚体物理级仿真 | MVP 不需要精确物理碰撞，曼哈顿路径 + 预约防冲突足够 |
| 厂商级避碰认证 | 不做 AGV 厂商级安全认证 |
| 多实例状态共享 | MVP 单实例适用，不做分布式状态同步 |
| Next.js SSR | MVP 演示无需 SSR，Vite SPA 可离线单机演示 |
| 前端伪造 PDF 下载 | PDF 必须后端生成，不做前端伪造 |
| 生产级通知系统 | 不做企业级推送通道，WebSocket 推送足够 MVP |

---

## 11. 验收标准映射

| 阶段 | 验收条件 | 可执行的测试/手工路径 |
| --- | --- | --- |
| 第 1 周 | 路由守卫 + 上下文持久化 + 前端骨架可构建 | vitest: RequireAuth/store/apiUrl 测试 |
| 第 1 周 | 后端 API 可用 + 种子幂等 | pytest: 认证/项目 CRUD/场景乐观锁 |
| 第 2 周 | 全链路真实联动 + 失败路径有错误态 | 手工: 登录→建项目→建场景→编辑器→刷新恢复 |
| 第 3 周 | 场景编辑 7 步联调 + 双窗口 409 | 手工: 创建→编辑→校验→保存→刷新→冲突→版本→只读 |
| 第 4 周 | 仿真 8 步验收 + seed 确定性 | 手工 + pytest: 10AGV/20订单完成/seed复验 |
| 第 5 周 | 进化 7 步验收 + PDF 真实生成 | 手工: 仿真→进化→对比→PDF→应用为新场景 |
| 第 6 周 | 8 步完整业务验收 + Docker 一键 + CI 全绿 | 手工: docker compose up → 8 步业务路径 |

---

## 12. 页面路由与原型对照

| 序号 | 原型图 | 路由 | 模块 | 优先级 |
| --- | --- | --- | --- | --- |
| 1 | 首页生成向导 | `/` | 首页/任务创建 | P0 |
| 2 | 项目中心 | `/projects`、`/projects/:projectId` | 首页/任务创建 | P0 |
| 3 | 场景编辑器 | `/editor` | 场景编辑器 | P0 |
| 4 | 仿真空间 | `/simulation`、`/simulation/live` | 仿真空间 | P0 |
| 5 | 方案进化 | `/evolution` | 方案进化 | P0 |
| 6 | 运行报告 | `/report` | 运行报告/数据洞察 | P1 |
| 7 | 账户中心 | `/account/profile`、`/account/settings`、`/account/preferences` | 首页/任务创建 | P0 |

**完整路由清单**：

```
/login                  → 登录
/register               → 注册
/forgot-password        → 找回密码
/                       → 首页生成向导
/projects               → 项目中心
/projects/:projectId    → 项目详情
/search                 → 全局搜索
/notifications          → 通知中心
/account/*              → 账户中心（资料/设置/偏好）
/editor                 → 场景编辑器
/simulation/*           → 仿真空间（8 个子页面）
/evolution              → 方案进化
/report                 → 运行报告
/resource               → 资源中心
/orchestration          → 任务编排
/audit-logs             → 审计日志
*                       → NotFound
```

---

## 附录 A · 验证命令

```powershell
# 前端（monorepo 根）
npm run lint
npm run typecheck
npx vitest run --testTimeout=15000
npm run build

# 后端（services/api）
python -m pytest tests -q
```

## 附录 B · 端到端业务验收路径（最终）

1. 注册新账号并登录
2. 创建项目，邀请第二个账号加入并设为「只读」成员
3. 应用模板创建场景 → 编辑 → 校验 → 保存（版本递增）
4. 进入仿真：创建真实运行 → 启动 → 观察 WS 实时指标 → 注入 4 类异常
5. 停掉后端进程 → 前端断线重连 → 恢复后运行状态不丢（续跑）
6. 进入报告页：查看 KPI/趋势/回放 → 下载真实 PDF
7. 创建进化实验 → 查看诊断与前后指标 → 「应用为新场景」→ 跳回编辑器确认（幂等）
8. 管理员查看审计日志；只读账号复核（可看不可改/触发）

## 附录 C · 测试基线目标

| 项 | 数量 | 命令 |
| --- | --- | --- |
| 后端 pytest | ~90 passed | `python -m pytest tests -q` |
| 前端 vitest | 127 passed / 17 文件 | `npx vitest run --testTimeout=15000` |
| TypeScript | 0 错误 | `npx tsc --noEmit` |
| Lint | 0 错误 | `npm run lint` |
| 构建 | 成功 | `npm run build` |
| E2E | 1 passed (~11s) | Playwright golden-path |

---

> **本文件是全项目唯一总纲。后续步骤的所有验收以本文档为准。**
