# SYSTEM_CAPABILITY_MATRIX — 第四轮能力矩阵

> 判定标准：业务链真正连通（页面存在 ≠ IMPLEMENTED）。

| 能力 | 状态 | 证据 |
|---|---|---|
| 项目生命周期 | VERIFIED | Golden Path 创建→场景→仿真→报告 |
| 文件上传 | VERIFIED | 流式+哈希+三重校验（test_api/test_requirement）|
| AI 需求分析 | VERIFIED | analyze 端点 + 规则/Agnes 双路径 + 结构化输出 |
| Requirement 版本 | VERIFIED | RequirementVersion（血缘/审批/确认/冲突）|
| 字段溯源 | VERIFIED | value/source/suggested_value/confirmed（requirement_detector）|
| 冲突检测 | VERIFIED | 双文件面积冲突 → CONFLICT（测试 107 条）|
| Blueprint 生成 | VERIFIED | Rule/AI 生成 → DRAFT |
| Blueprint 版本 | VERIFIED | WarehouseBlueprintVersion（VALID/INVALID/APPROVED/SUPERSEDED）|
| Blueprint 校验 | VERIFIED | 2D 几何 8 类错误码；0.5m 通道 → INVALID（测试 109 条）|
| Scene 编译 | VERIFIED | SceneCompiler 确定性（同 hash 同输出，测试 111 条）|
| Scene 保存 | VERIFIED | apply-scene 落库 Scenario + navigation_graph（不建第二套）|
| 物理尺度 | VERIFIED | Blueprint 1:1 米制 + editor_to_meter 元数据 |
| 路网生成 | VERIFIED | GraphCompiler：节点/边/方向/length/speedLimit/capacity/clearance/turnPenalty/zoneType |
| 单向路网 | VERIFIED | ONE_WAY 通道 → 单向边（测试 112 条）|
| 设备生成 | VERIFIED | Rack/Station/Workcell/Charger/AGV 组件落库 |
| Robot Workcell | PARTIAL | 生成/绑定已有；Dock 姿态运行时校验（DOCK_UNVERIFIED warning）|
| Dock | PARTIAL | preflight 校验项存在；完整姿态状态机未接入 runtime |
| 库存 | VERIFIED | 运行时 inventory + RackSlot 3D 联动（前轮）|
| 订单 | VERIFIED | DB 订单 + synthetic 落库 + 双口径 |
| TaskPlan | VERIFIED | 版本化/依赖/路由/时间窗/资源分配/校验/热切换 |
| 计划审阅 | VERIFIED | DRAFT 禁启（409）+ 审阅后启动 |
| 计划激活 | VERIFIED | PlanActivation 台账 + PLAN_ACTIVATED 事件 + 重映射 |
| rollback | VERIFIED | 版本切换 + 订单集哈希校验 + pending 重映射 |
| Simulation | VERIFIED | Preflight 11 项 + AGV/Robot/Cargo/Inventory 真实运行 |
| Event Ledger | VERIFIED | 幂等/sequence/causation/correlation + 分层 |
| Metrics | VERIFIED | MetricProjection 增量 + Replay 一致（Golden Path 断言）|
| Diagnosis | VERIFIED | 12 类规则消费真实 Metrics + 结构化输出 |
| Evolution | VERIFIED | NSGA-II + Headless + 8+ 候选 + Pareto + Strategy V2 + 激活 |
| Report | VERIFIED | KPI/趋势/设备/回放（真实 Run+Projection）|
| Digital Twin | VERIFIED | 3D 消费 SceneModel+runtime；entityId 部分（遗留）|
| 跨页面联动 | PARTIAL | 需求→方案→场景→仿真已通；流程导航/版本依赖图 UI 未做 |
| 系统健康 | VERIFIED | 14 项检查端点 |
| 浏览器 E2E | VERIFIED | Playwright（系统 Edge）Golden Path 真实点击 |

## 未实施
- 3D entityType/entityId 全覆盖（部分 userData 已有）
- 流程导航条/版本依赖图 UI
- 多分辨率视觉回归（仅 1920 一张）
