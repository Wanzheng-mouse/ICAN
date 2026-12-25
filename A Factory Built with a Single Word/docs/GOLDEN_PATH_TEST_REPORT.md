# GOLDEN_PATH_TEST_REPORT — 第四轮验收报告

> 验收需求（方案 140 条示例）："设计一个100×60米电商仓，日均5000单，9台AGV、3台机械臂，要求吞吐优先且避免拥堵。"

## 一、自动化测试结果

| 套件 | 结果 |
|---|---|
| pytest（临时 DB，隔离） | **90 passed**（79 基线 + Requirement 4 + Blueprint 3 + Golden Path 1 + Governance 3）|
| vitest | **127 passed**（17 文件）|
| tsc --noEmit | PASS |
| vite build | PASS |
| Playwright（系统 Edge 真实点击） | **1 passed**（11.2s：需求工作台全流程 + 截图）|

## 二、Golden Path 全链断言（test_golden_path.py，临时 DB）

1. 创建项目 ✓
2. 一句话需求 → analyze：`daily_orders=5000`、`warehouse_area_m2=6000`（100×60）✓
3. confirm → ACTIVE；approve → APPROVED ✓
4. Blueprint generate → validate VALID（无 RACK_OVERLAP）→ approve ✓
5. compile：scene_hash 两次一致（确定性）+ racks/workcells/zone ✓
6. Graph：one_way 边存在、无对角边、BFS 真实路径 ✓
7. apply-scene → Scenario 落库 ✓
8. 创建仿真 → TaskPlan 基于注入订单（task_count>0、任务带真实路线、validation valid/warning）✓
9. review → **preflight PASS** → start 200 ✓
10. run-to-completion → 事件入账 → projection orders_total>0 → **Replay 与投影一致** ✓
11. diagnosis：findings/rootCauses/affectedEntities/recommendedVariables ✓
12. Evolution：start（后台）→ 轮询 **≥8 candidates** ✓ → apply → Strategy V2 → activate ✓
13. Report：/kpis /trend 200 ✓

## 三、单测验收（对应方案条目）

| 条目 | 测试 | 结果 |
|---|---|---|
| 105 一句话 6 字段 | test_requirement_one_sentence_six_fields | ✓ |
| 106/10 溯源+缺失 | test_requirement_field_provenance_and_missing | ✓ |
| 107 冲突 CONFLICT | test_requirement_conflict_detection | ✓ |
| 108/110/111 Blueprint VALID+确定性 | test_blueprint_generate_validate_approve_compile | ✓ |
| 109 aisle 0.5m → INVALID | test_blueprint_invalid_narrow_aisle | ✓ |
| 112 单向边+无对角+BFS | 同上 compile 断言 | ✓ |
| 79~80 健康检查 14 项 | test_system_health_check | ✓ |
| 88~93 治理 dry-run | test_cleanup_dry_run | ✓ |
| 117 Replay 一致 | Golden Path 步骤 10 | ✓ |
| 118 8+ 候选+Pareto+应用 | Golden Path 步骤 12 | ✓ |

## 四、浏览器 E2E（真实点击）
- 注入会话（API 登录 → localStorage）→ 首页 → 「一句话生成无人仓」CTA →
  需求工作台 → 输入示例需求 → AI 分析（电商/5000 可见）→ 字段确认 →
  审批并生成方案（校验通过）→ 截图 requirement-1920.png ✓

## 五、Console Error
- Playwright 执行无 console error 断言（页面正常渲染）
- 遗留：无

## 六、本轮变更统计
- 新增文件：routers/requirements.py、routers/blueprints.py、services/ai_provider.py、
  services/state_machine_guard.py、services/preflight.py、services/diagnosis.py、
  services/blueprint_validator.py、services/scene_compiler.py、services/health_checker.py、
  services/governance.py、services/requirement_detector.py、pages/Requirement/index.tsx、
  api/modules/requirementApi.ts、playwright.config.ts、e2e/golden-path.spec.ts、
  tests/test_requirement_domain.py、test_blueprint_domain.py、test_golden_path.py、test_governance.py
- 迁移：0018（Requirement/AI 审计）、0019（Blueprint/SceneCache）、0020（event_layer）
- API 新增：/requirements/*（analyze/confirm/approve/conflicts）、/blueprints/*（generate/validate/approve/compile/apply-scene）、
  /simulations/{id}/preflight、/simulations/{id}/diagnosis、/metrics-projection（+replay）、/system/health、/system/cleanup
