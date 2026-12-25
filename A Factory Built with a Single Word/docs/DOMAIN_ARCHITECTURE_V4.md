# DOMAIN_ARCHITECTURE_V4 — 第四轮领域架构

## 唯一主链

```
Project
 → RequirementVersion（DRAFT→ACTIVE→APPROVED）
 → WarehouseBlueprintVersion（DRAFT→VALID/INVALID→APPROVED）
 → SceneModel（SceneCompiler 确定性编译 + SceneModelCache）
 → Scenario（编辑器持久化 + navigation_graph + blueprint 溯源）
 → GraphVersion（graph_hash，单向边）
 → TaskPlanVersion（依赖/路由/时间窗/资源分配/校验/order_set_hash/graph_hash）
 → SimulationRun（Preflight 通过后启动；plan_ref 固化）
 → Event Ledger（幂等/sequence/causation/correlation/layer）
 → MetricProjection（增量聚合 + Replay）
 → Diagnosis（12 类规则，真实 Metrics）
 → EvolutionExperiment（NSGA-II + Headless + Pareto）
 → StrategyVersion / TaskPlanVersion V2
 → PlanActivation（台账 + pending 重映射）
 → Verification SimulationRun
 → Report（KPI/趋势/设备/回放）
```

## 实体（models.py）

| 实体 | 表 | 职责 |
|---|---|---|
| RequirementVersion | requirement_versions | 需求版本（血缘/审批/确认/溯源）|
| RequirementConflict | requirement_conflicts | 字段冲突（用户裁决）|
| RequirementSourceRef | requirement_source_refs | 需求↔文件引用 |
| WarehouseBlueprintVersion | warehouse_blueprint_versions | 语义仓库方案（DRAFT→APPROVED）|
| SceneModelCache | scene_model_cache | 编译缓存（确定性）|
| DomainTransitionRule | domain_transition_rules | 状态转移规则表 |
| TransitionAuditLog | transition_audit_logs | 转移审计 |
| AIInvocation | ai_invocations | AI 调用审计（hash/latency/tokens/fallback）|
| BusinessEvent | business_events | 事件账本（+event_layer）|
| MetricProjection | metric_projections | 指标投影 |
| TaskPlan/TaskPlanVersion/PlanActivation | task_plans/…/plan_activations | 计划版本链 + 热切换台账 |

## 状态机（state_machine_guard.py）
- Order / SimulationRun / Evolution / TaskPlan：硬编码 + DB 规则表双通道
- 非法转移 → DOMAIN_TRANSITION_INVALID + TransitionAuditLog
- Dock：preflight 校验（位置/方向/footprint/可达/安全区）

## 关键约束
1. AI 只输出结构化 Blueprint（不生成 Three 代码）；坐标/碰撞/布局由 Compiler 生成
2. 字段优先级 USER_CONFIRMED > STRUCTURED_FILE > RULE > AI > DEFAULT；AI 不得覆盖用户确认值
3. 冲突不静默选择；缺失关键字段标 MISSING_REQUIRED（suggested_value 分离）
4. 测试统一临时 DB（conftest）；限流阈值测试环境放宽
