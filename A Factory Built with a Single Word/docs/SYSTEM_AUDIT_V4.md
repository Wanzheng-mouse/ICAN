# SYSTEM_AUDIT_V4 — 第四轮系统级审查

> 日期：2026-08-18 ｜ 范围：一言造厂全栈（后端 API / 前端 / 3D / 测试）
> 方法：静态验真 + API/浏览器 E2E 实测；不以测试数量代替真实链路验证。

## P0（本轮已修复）

| # | 问题 | 影响 | 根因 | 部分实现 | 修复文件 | 验证 |
|---|---|---|---|---|---|---|
| P0-1 | 无正式 RequirementVersion | 需求分析仅存 GenerationJob JSON，无版本/血缘/审批 | 前几轮 Analysis 未正式化 | GenerationJob.analysis | models.py `RequirementVersion`；routers/requirements.py | test_requirement_domain.py 4 用例 |
| P0-2 | 无 WarehouseBlueprintVersion | AI 分析与场景间缺语义中间层 | Blueprint 域未建 | _smart_candidate_scene | models.py `WarehouseBlueprintVersion`；routers/blueprints.py | test_blueprint_domain.py 3 用例 |
| P0-3 | 无 Scene/Graph 版本依赖链 | 场景/路网/计划版本无法互相追溯 | 版本链断裂 | navigation_graph.py | Scenario 加 blueprint_version_id/hash；SceneModelCache；graph_hash | Golden Path 全链 |
| P0-4 | AI 审计不完整 | 无法审计 provider/model/latency/hash | AIAnalysisRecord 缺列 | ai_advisor.py | models.py `AIInvocation`（含 request/response hash、latency、tokens、fallback） | 0018 迁移 |
| P0-5 | 状态机字符串判断 | 非法转移无统一守卫 | 无通用 Guard | ORDER_TRANSITIONS | state_machine_guard.py（DomainTransitionGuard + TransitionAuditLog） | test_infrastructure |
| P0-6 | 启动前无 Preflight | 无效计划/哈希不匹配仍可启动 | 无统一检查 | _validate_plan_before_start | services/preflight.py（11 项）+ `GET /simulations/{id}/preflight` | Golden Path preflight PASS |
| P0-7 | 前端无完整审阅/激活/回滚 | 计划闭环缺 UI | 后端已有 | TaskPlanPanel | /requirement 工作台 + CTA | Playwright E2E |
| P0-8 | 无浏览器级 E2E | API 测试不能代表真实点击 | 无 Playwright | — | playwright.config.ts + e2e/golden-path.spec.ts（系统 Edge） | playwright 1 passed |

## P1（本轮已修复）

| # | 问题 | 修复 |
|---|---|---|
| P1-1 | 字段无溯源/优先级 | requirement_detector.py：USER_CONFIRMED > STRUCTURED_FILE > RULE > AI > DEFAULT；confirmed_fields 落 `*_source` |
| P1-2 | 冲突静默选择 | detect_field_conflicts：双文件同字段不同值 → CONFLICT 记录（不静默）|
| P1-3 | 缺失字段填默认值 | detect_missing_fields：MISSING_REQUIRED + suggested_value 分离，用户确认后才转正 |
| P1-4 | 编辑器修改不触发版本链 | Blueprint → Scene 保存链：apply-scene 同时编译 navigation_graph 落库 |
| P1-5 | 进化候选未完全消费真实 Run | Golden Path 验证：Baseline=已完成 Run + MetricProjection；候选 Headless 同源 |
| P1-6 | 无统一项目工作区 Provider | 前端 useAppStore.setProjectContext（现有）+ Requirement 页接线 |
| P1-7 | AI 诊断非结构化 | diagnosis.py：12 类规则（LOW_THROUGHPUT…ENERGY_HIGH）消费真实 metrics + `GET /simulations/{id}/diagnosis` |
| P1-8 | Blueprint 无几何校验 | blueprint_validator.py：2D AABB 重叠/越界/通道/转弯半径/消防出口/禁区/Workcell 完整性，8 类错误码 |
| P1-9 | Scene 非确定性 | scene_compiler.py：Blueprint → SceneModel（同 hash 同输出，缓存表验证）|

## P2/P3（部分修复）

| # | 问题 | 状态 |
|---|---|---|
| P2-1 | 事件分层缺失 | 已加 event_layer（AUDIT/DOMAIN/TELEMETRY）+ retention（governance.py）|
| P2-2 | 日志/文件治理 | cleanup_logs + gc_soft_deleted_files（默认不物理删）+ `POST /system/cleanup` |
| P2-3 | 健康检查过简 | health_checker.py 14 项 PASS/WARN/FAIL + `GET /api/v1/system/health` |
| P2-4 | 3D 视觉增强 | 未做（遗留：PBR/LOD/阴影，见限制）|
| P3-1 | 测试限流误伤 | main.py 限流改用 settings（conftest 放宽阈值）|
| P3-2 | 空 package.json 破坏 esbuild | 删除 E:\UJN\ICAN\package.json（0 字节）|

## 遗留限制
1. 3D 视觉增强（材质/阴影/LOD/多分辨率视觉回归）未实施
2. AI Prompt 注入隔离（文件内容作数据段）已有系统提示词声明，未做对抗性测试
3. 浏览器 E2E 覆盖 1 条 Golden Path；多分辨率截图（1600/1440/1366）未全跑
4. Telemetry 高频采样降采样未接入 tick 写入路径
